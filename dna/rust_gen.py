"""Cargo-backed isolated worker generation. Signatures are explicit."""

import hashlib
import json
import os
import re
import shutil
import subprocess

from .bindings import tag
from .projects import executable

WORKER = r"""#![allow(dead_code,unused_variables,unused_mut)]
use std::{io::{self,Read,Write},collections::HashMap,any::Any};
type Objects=HashMap<i64,Box<dyn Any>>;
const LIMIT:usize=8000016;
fn take<'a>(p:&mut &'a [u8],tag:u8)->Result<&'a str,String>{
 if p.len()<5||p[0]!=tag{return Err("invalid field".into())}
 let n=u32::from_le_bytes(p[1..5].try_into().unwrap()) as usize;
 if p.len()<5+n{return Err("invalid length".into())}
 let s=std::str::from_utf8(&p[5..5+n]).map_err(|e|e.to_string())?;
 *p=&p[5+n..];Ok(s)
}
fn parse<T:std::str::FromStr>(s:&str)->Result<T,String>{s.parse().map_err(|_|"invalid value".into())}
fn hex(s:&str)->Result<Vec<u8>,String>{
 if !s.is_ascii()||s.len()%2!=0{return Err("expected hex".into())}
 (0..s.len()).step_by(2).map(|i|u8::from_str_radix(&s[i..i+2],16).map_err(|e|e.to_string())).collect()
}
fn dispatch(op:u16,mut p:&[u8],objects:&mut Objects,next:&mut i64)->Result<(u8,String),String>{
 match op{
 0=>{let id=parse::<i64>(take(&mut p,5)?)?;if !p.is_empty()||objects.remove(&id).is_none(){return Err("unknown handle".into())}Ok((0,String::new()))},
 CASES
 _=>Err("unknown binding".into())
 }}
fn main(){
 let mut objects=Objects::new();let mut next=0;
 let mut input=io::stdin().lock();let mut output=io::stdout().lock();
 loop{
 let mut h=[0;4];if input.read_exact(&mut h).is_err(){break}
 let n=u32::from_le_bytes(h) as usize;if !(7..=LIMIT).contains(&n){break}
 let mut p=vec![0;n];if input.read_exact(&mut p).is_err()||p[0]!=2{break}
 let op=u16::from_le_bytes([p[5],p[6]]);
 let result=std::panic::catch_unwind(std::panic::AssertUnwindSafe(||dispatch(op,&p[7..],&mut objects,&mut next)));
 let (code,tag,s)=match result{
 Ok(Ok((tag,v))) if v.len()<=LIMIT-7=>(0,tag,v),
 Ok(Err(e)) if e.len()<=4096=>(6,0,e),
 _=>(6,0,"panic or oversized response".into())};
 let mut reply=p[..5].to_vec();reply.extend([code,tag]);reply.extend(s.as_bytes());
 if output.write_all(&(reply.len() as u32).to_le_bytes()).and_then(|_|output.write_all(&reply)).and_then(|_|output.flush()).is_err(){break}
 }}
"""
ASYNC = r"""
struct Signal(std::thread::Thread);
impl std::task::Wake for Signal {
    fn wake(self:std::sync::Arc<Self>){ self.0.unpark(); }
}
// Cooperative futures only. The process timeout also covers blocking polls.
fn bounded<F:std::future::Future>(future:F,ms:u64)->Result<F::Output,String>{
    use std::task::{Context,Poll,Waker};
    let waker=Waker::from(std::sync::Arc::new(Signal(std::thread::current())));
    let mut cx=Context::from_waker(&waker);
    let mut future=std::pin::pin!(future);
    let until=std::time::Instant::now()+std::time::Duration::from_millis(ms);
    loop {
        let result=future.as_mut().poll(&mut cx);
        let left=until.saturating_duration_since(std::time::Instant::now());
        if left.is_zero(){return Err("async deadline exceeded".into())}
        if let Poll::Ready(v)=result{return Ok(v)}
        std::thread::park_timeout(left);
    }
}
"""
TYPES = {
    1: "i64",
    2: "f64",
    3: "bool",
    4: "String",
    6: "Vec<i64>",
    7: "Vec<f64>",
    8: "Vec<u8>",
    9: "HashMap<String,serde_json::Value>",
    10: "serde_json::Value",
    11: "Vec<serde_json::Value>",
}
BASIC = {
    "i64",
    "f64",
    "String",
    "bool",
    "usize",
    "u64",
    "i32",
    "u32",
    "u8",
    "Vec<i64>",
    "Vec<f64>",
    "Vec<String>",
    "serde_json::Value",
}


def handle_type(ty, m, prefix):
    name = ty[1:].split(":")[0]
    target = m.get("types", {}).get(name, name)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*", target):
        raise ValueError("invalid Rust handle type")
    return prefix + "::" + target.replace(".", "::")


def wrapper(sig, m, c):
    prefix = m["package"][5:].replace("-", "_")
    lines = [f"{sig.opcode}=>{{"]
    args = []
    for i, ty in enumerate(sig.inputs):
        code = tag(ty)
        read = f"take(&mut p,{code})?"
        if code == 5:
            method = "get_mut" if i == 0 and c.get("mutable") else "get"
            down = "downcast_mut" if method == "get_mut" else "downcast_ref"
            value = f'objects.{method}(&parse::<i64>({read})?).and_then(|o|o.{down}::<{handle_type(ty, m, prefix)}>()).ok_or("invalid handle")?'
        elif code == 4:
            value = read + (".to_owned()" if i in c.get("owned", []) else "")
        elif code == 8:
            value = f"hex({read})?"
        elif code >= 6:
            value = f"serde_json::from_str::<{TYPES[code]}>({read}).map_err(|e|e.to_string())?"
        else:
            value = f"parse::<{TYPES[code]}>({read})?"
        lines.append(f"let a{i}={value};")
        args.append(("&" if i in c.get("borrow", []) else "") + f"a{i}")
    lines.append('if !p.is_empty(){return Err("trailing bytes".into())}')
    kind = c.get("kind", "function")
    target = c["target"].replace(".", "::")
    call = (
        args.pop(0) + "." if kind in ("method", "attribute") else prefix + "::"
    ) + target
    if "generic" in c:
        if c["generic"] not in BASIC:
            raise ValueError("unsupported Rust generic")
        call += "::<" + c["generic"] + ">"
    if kind == "struct":
        fields = c["fields"]
        if len(fields) != len(args) or any(
            not re.fullmatch(r"[a-zA-Z][a-zA-Z_0-9]*", k) for k in fields
        ):
            raise ValueError("invalid struct fields")
        call += "{" + ",".join(k + ":" + v for k, v in zip(fields, args)) + "}"
    elif kind not in ("attribute", "constant"):
        call += "(" + ",".join(args) + ")"
    if "async_ms" in c:
        ms = c["async_ms"]
        if type(ms) is not int or not 1 <= ms <= 60000:
            raise ValueError("invalid async deadline")
        call = f"bounded({call},{ms})?"
    if c.get("error"):
        call += ".map_err(|e|e.to_string())?"
    if c.get("optional"):
        call += '.ok_or("None")?'
    code = tag(sig.output)
    if code == 5:
        lines.append(f"let value:{handle_type(sig.output, m, prefix)}={call};")
        lines.append(
            'if objects.len()>=65536{return Err("handle limit".into())} *next+=1;objects.insert(*next,Box::new(value));'
        )
        encoded = "next.to_string()"
    elif code == 4:
        lines.append(f"let value:String=({call}).into();")
        encoded = "value"
    elif code in (6, 7):
        lines.append(f"let value:{TYPES[code]}={call};")
        encoded = "serde_json::to_string(&value).map_err(|e|e.to_string())?"
    elif code >= 9:
        lines.append(f"let value={call};")
        encoded = "serde_json::to_string(&value).map_err(|e|e.to_string())?"
    else:
        lines.append(f"let value:{TYPES.get(code, '()')}={call};")
        encoded = {
            0: "String::new()",
            8: 'value.iter().map(|x|format!("{:02x}",x)).collect()',
        }.get(code, "value.to_string()")
    lines.append(f"Ok(({code},{encoded}))}},")
    return "\n".join(lines)


def local_crate(root, relative):
    # A Windows cwd can contain 8.3 components such as RUNNER~1.
    # Compare physical paths on both sides, including junction targets.
    project = root.resolve(strict=True)
    directory = (project / relative).resolve()
    if (
        not directory.is_relative_to(project)
        or not (directory / "Cargo.toml").is_file()
    ):
        raise ValueError(f"expected local crate inside project: {relative}")
    return directory


def local_digest(directory):
    h = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        name = path.relative_to(directory)
        if set(name.parts) & {"target", ".git", ".dna"}:
            continue
        if path.is_symlink():
            raise ValueError("local crate symlinks are unsupported")
        if path.is_file():
            h.update(name.as_posix().encode() + b"\0")
            data = path.read_bytes()
            if path.suffix in (".rs", ".toml"):
                data = data.replace(b"\r\n", b"\n")
            h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


def generate(root, deps, selected, offline, locked):
    import tomllib

    offline = offline or os.environ.get("CARGO_NET_OFFLINE") == "true"
    from .packages import digest, write

    root = root.resolve(strict=True)
    base = root / ".dna"
    work = base / "rust"
    (work / "src").mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        CARGO_HOME=str(base / "cargo"),
        CARGO_TARGET_DIR=str(work / "target"),
        CARGO_NET_OFFLINE=str(offline).lower(),
        RUSTUP_AUTO_INSTALL="0",
    )
    manifest = [
        "[package]",
        'name="dna_worker"',
        'version="0.1.0"',
        'edition="2021"',
        "[workspace]",
        "[dependencies]",
    ]
    cases = []
    features = {}
    for sig, name, m, c in selected:
        name = m["package"][5:]
        requested = m.get("features", [])
        if not isinstance(requested, list) or any(
            not re.fullmatch(r"[a-zA-Z0-9_+./-]+", f) for f in requested
        ):
            raise ValueError("invalid cargo features")
        features[name] = sorted(set(features.get(name, [])) | set(requested))
        cases.append(wrapper(sig, m, c))
    local = {}
    needs_json = any(
        tag(t) in (6, 7, 9, 10, 11)
        for sig, *_ in selected
        for t in (*sig.inputs, sig.output)
    )
    required = {"serde_json": "1.0.157"} if needs_json else {}
    for name, v in sorted({**required, **deps}.items()):
        if v.startswith("path:"):
            directory = local_crate(root, v[5:])
            local[name] = local_digest(directory)
            spec = "path=" + json.dumps(
                os.path.relpath(directory, work).replace(os.sep, "/")
            )
        else:
            spec = "version=" + json.dumps("*" if v == "*" else "=" + v)
        manifest.append(
            f"{name}={{"
            + spec
            + ",features="
            + json.dumps(features.get(name, []))
            + "}"
        )
    if locked and (locked["local"] != local or locked["features"] != features):
        raise ValueError("Rust features or local dependency changed, use pkg update")
    write(work / "Cargo.toml", "\n".join(manifest) + "\n")
    src = work / "src/main.rs"
    source = WORKER.replace("CASES", "\n".join(cases))
    if any("async_ms" in c for *_, c in selected):
        source += ASYNC
    write(src, source)
    if shutil.which("rustfmt"):
        subprocess.run(
            ["rustfmt", "--edition", "2021", src], cwd=work, env=env, check=True
        )
    lock = work / "Cargo.lock"
    if locked:
        write(lock, locked["lock"])
    else:
        subprocess.run(["cargo", "generate-lockfile"], cwd=work, env=env, check=True)
    flags = ["--locked"] + (["--offline"] if offline else [])
    meta = subprocess.check_output(
        ["cargo", "metadata", "--format-version", "1", *flags], cwd=work, env=env
    )
    write(work / "metadata.json", meta.decode())
    for item in tomllib.loads(lock.read_text())["package"]:
        if "checksum" in item:
            filename = f"{item['name']}-{item['version']}.crate"
            archives = list((base / "cargo/registry/cache").glob("*/" + filename))
            if not archives or any(
                digest(path) != item["checksum"] for path in archives
            ):
                raise ValueError(f"crate checksum mismatch: {filename}")
    subprocess.run(
        ["cargo", "build", "--locked", "--offline", "--release"],
        env=env,
        cwd=work,
        check=True,
    )
    shutil.copyfile(
        work
        / "target/release"
        / ("dna_worker.exe" if os.name == "nt" else "dna_worker"),
        executable(base, "rust"),
    )
    executable(base, "rust").chmod(0o755)
    return {"lock": lock.read_text(), "features": features, "local": local}
