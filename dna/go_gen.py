"""Generate a typed, module-local Go worker and API inspector."""

import os
import re
import subprocess

from .bindings import tag
from .projects import executable

DISCOVER = r"""package main
import("encoding/json";"go/types";"os";"golang.org/x/tools/go/packages")
func main(){
 ps,err:=packages.Load(&packages.Config{Mode:packages.NeedName|packages.NeedTypes|packages.NeedImports},os.Args[1])
 if err!=nil||len(ps)!=1||packages.PrintErrors(ps)>0{os.Exit(1)}
 api:=map[string]string{}
 scope:=ps[0].Types.Scope()
 for _,k:=range scope.Names(){
 o:=scope.Lookup(k)
 if o.Exported(){
 api[k]=types.ObjectString(o,nil)
 if _,ok:=o.(*types.TypeName);ok{
 methods:=types.NewMethodSet(types.NewPointer(o.Type()))
 for i:=0;i<methods.Len();i++{m:=methods.At(i).Obj();if m.Exported(){api[k+"."+m.Name()]=types.ObjectString(m,nil)}}
 }
 }}
 json.NewEncoder(os.Stdout).Encode(api)
}
"""
WORKER = r"""package main
import("encoding/binary";"encoding/json";"encoding/hex";"errors";"fmt";"io";"os";"strconv";"math"
IMPORTS
)
var le=binary.LittleEndian
const limit=8000016
var objects=map[int64]any{}
var serial int64
type reader struct{data []byte}
func(r *reader)take(tag byte)string{
 if len(r.data)<5||r.data[0]!=tag{panic("bad argument")}
 n:=int(le.Uint32(r.data[1:]))
 if n>len(r.data)-5{panic("invalid length")}
 s:=string(r.data[5:5+n]); r.data=r.data[5+n:];return s
}
func must[T any](v T,err error)T{if err!=nil{panic(err)};return v}
func decode[T any](s string)T{var v T;if json.Unmarshal([]byte(s),&v)!=nil{panic("bad JSON")};return v}
func handle(v any)int64{if len(objects)>=65536{panic("handle limit")};serial++;objects[serial]=v;return serial}
func finite(v float64)float64{if math.IsNaN(v)||math.IsInf(v,0){panic("nonfinite float")};return v}
func dispatch(op uint16,r reader)(byte,string,error){
 switch op{
 case 0:
 id:=must(strconv.ParseInt(r.take(5),10,64))
 if _,ok:=objects[id];!ok||len(r.data)!=0{panic("invalid drop")}
 delete(objects,id);return 0,"",nil
 CASES
 }
 return 0,"",errors.New("unknown binding")
}
func invoke(p []byte)(reply []byte){
 defer func(){if v:=recover();v!=nil{reply=[]byte{6,0};fmt.Fprintln(os.Stderr,"Go adapter:",v)}}()
 t,s,err:=dispatch(le.Uint16(p[5:]),reader{p[7:]})
 if err!=nil{panic(err)}
 if len(s)>limit-7{panic("oversize reply")}
 return append([]byte{0,t},s...)
}
func main(){
 for{
 var n uint32
 if binary.Read(os.Stdin,le,&n)!=nil||n<7||n>limit{return}
 p:=make([]byte,n)
 if _,err:=io.ReadFull(os.Stdin,p);err!=nil||p[0]!=2{return}
 reply:=append(p[:5:5],invoke(p)...)
 if binary.Write(os.Stdout,le,uint32(len(reply)))!=nil{return}
 if _,err:=os.Stdout.Write(reply);err!=nil{return}
 }}
var _=hex.EncodeToString
"""
NATIVE = {
    1: "int64",
    2: "float64",
    3: "bool",
    4: "string",
    6: "[]int64",
    7: "[]float64",
    8: "[]byte",
    9: "map[string]any",
    10: "any",
    11: "[]any",
}
BASIC = {
    "[]int64",
    "[]float64",
    "map[string]any",
    "string",
    "bool",
    "int",
    "int64",
    "float64",
    "byte",
    "any",
}


def go_type(ty, m, prefix):
    if tag(ty) != 5:
        return NATIVE[tag(ty)]
    name = ty[1:].split(":")[0]
    source = m.get("types", {}).get(name, name)
    if not re.fullmatch(r"\*?[A-Z][A-Za-z0-9_]*", source):
        raise ValueError("invalid Go handle type")
    return ("*" if source.startswith("*") else "") + prefix + "." + source.lstrip("*")


def wrapper(sig, m, c, prefix):
    lines = [f"case {sig.opcode}:"]
    args = []
    for i, ty in enumerate(sig.inputs):
        kind = tag(ty)
        read = f"r.take({kind})"
        value = {
            1: f"must(strconv.ParseInt({read},10,64))",
            2: f"finite(must(strconv.ParseFloat({read},64)))",
            3: f"must(strconv.ParseBool({read}))",
            4: read,
            5: f"objects[must(strconv.ParseInt({read},10,64))].({go_type(ty, m, prefix)})",
            8: f"must(hex.DecodeString({read}))",
        }.get(kind, f"decode[{go_type(ty, m, prefix)}]({read})")
        lines.append(f"a{i}:={value}")
        args.append(f"a{i}")
    lines.append('if len(r.data)!=0{panic("trailing bytes")}')
    kind = c.get("kind", "function")
    target = c["target"]
    if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", target):
        raise ValueError("Go target must be exported")
    base = args.pop(0) if kind in ("method", "attribute") else prefix
    call = base + "." + target
    if "generic" in c:
        if c["generic"] not in BASIC:
            raise ValueError("unsupported Go generic")
        call += "[" + c["generic"] + "]"
    if c.get("variadic"):
        if not args or tag(sig.inputs[-1]) not in (6, 7, 8, 11):
            raise ValueError("variadic requires a final slice")
        args[-1] += "..."
    if "context_ms" in c:
        ms = c["context_ms"]
        if type(ms) is not int or not 1 <= ms <= 60000:
            raise ValueError("invalid context deadline")
        lines += [
            f"ctx,cancel:=dnactx.WithTimeout(dnactx.Background(),{ms}*dnatime.Millisecond)",
            "defer cancel()",
        ]
        args.insert(0, "ctx")
    if kind == "struct":
        fields = c["fields"]
        if len(fields) != len(args) or any(
            not re.fullmatch("[A-Z][A-Za-z0-9_]*", f) for f in fields
        ):
            raise ValueError("invalid Go struct fields")
        call += "{" + ",".join(k + ":" + v for k, v in zip(fields, args)) + "}"
    elif kind not in ("attribute", "constant"):
        call += "(" + ",".join(args) + ")"
    result = tag(sig.output)
    if c.get("error"):
        if not result:
            return "\n".join(
                lines + [f"if err:={call};err!=nil{{panic(err)}}", 'return 0,"",nil']
            )
        call = "must(" + call + ")"
    if not result:
        lines.extend([call, 'return 0,"",nil'])
    else:
        if result in (6, 7):
            lines.append(f"var array {NATIVE[result]} = {call}")
            call = "array"
        if result == 5:
            lines.append(f"var object {go_type(sig.output, m, prefix)} = {call}")
            call = "handle(object)"
        if result == 2:
            call = f"finite({call})"
        encoded = {
            1: "strconv.FormatInt(v,10)",
            2: "strconv.FormatFloat(v,'g',-1,64)",
            3: "strconv.FormatBool(v)",
            4: "v",
            5: "strconv.FormatInt(v,10)",
            8: "hex.EncodeToString(v)",
        }.get(result, "string(must(json.Marshal(v)))")
        lines.extend(["v:=" + call, f"return {result},{encoded},nil"])
    return "\n".join(lines)


def environment(root, offline):
    return dict(
        os.environ,
        GOWORK="off",
        GOTOOLCHAIN="local",
        GOFLAGS="",
        CGO_ENABLED="0",
        GOMODCACHE=str(root / ".dna/gomodcache"),
        GOCACHE=str(root / ".dna/gocache"),
        GOPROXY="off"
        if offline
        else os.getenv("DNA_GOPROXY", "https://proxy.golang.org"),
    )


def inspect_go(root, path):
    subprocess.run(
        [executable(root / ".dna", "inspect-go"), path],
        cwd=root / ".dna/go",
        env=environment(root, True),
        check=True,
    )


def generate(root, deps, selected, offline, locked):
    from .packages import write

    base = root / ".dna"
    work = base / "go"
    (work / "inspect").mkdir(parents=True, exist_ok=True)
    env = environment(root, offline)

    def go(*args):
        subprocess.run(["go", *args], cwd=work, env=env, check=True)

    paths = {}
    cases = []
    for sig, name, m, c in selected:
        path = m["path"]
        dep = m["package"][3:]
        if (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]*", path)
            or ".." in path
            or (dep != "std" and path != dep and not path.startswith(dep + "/"))
            or (dep == "std" and "." in path)
        ):
            raise ValueError("Go path must belong to declared module")
        prefix = paths.setdefault(path, "pkg" + str(len(paths)))
        cases.append(wrapper(sig, m, c, prefix))
    imports = "\n".join(f'{v} "{k}"' for k, v in paths.items())
    if any("context_ms" in c for *_, c in selected):
        imports += '\ndnactx "context"\ndnatime "time"'
    write(
        work / "main.go",
        WORKER.replace("IMPORTS", imports).replace("CASES", "\n".join(cases)),
    )
    write(work / "inspect/main.go", DISCOVER)
    gofmt = ["gofmt", "-w", "main.go", "inspect/main.go"]
    subprocess.run(gofmt, cwd=work, check=True)
    mod = work / "go.mod"
    sums = work / "go.sum"
    write(mod, locked["mod"] if locked else "module dna.local/generated\n\ngo 1.23.0\n")
    write(sums, locked["sum"] if locked else "")
    if not locked:
        args = [
            k + "@" + ("latest" if v == "*" else "v" + v.removeprefix("v"))
            for k, v in sorted(deps.items())
            if k != "std"
        ]
        go("get", "golang.org/x/tools/go/packages@v0.42.0", *args)
    go("mod", "download", "all")
    go("mod", "verify")
    env["GOPROXY"] = "off"
    for target, folder in [("go", "."), ("inspect-go", "./inspect")]:
        go(
            "build",
            "-mod=readonly",
            "-trimpath",
            "-o",
            str(executable(base, target)),
            folder,
        )
    info = {"mod": mod.read_text(), "sum": sums.read_text()}
    if locked and info != locked:
        raise ValueError("Go dependency checksums changed")
    return info
