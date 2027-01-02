"""DNA v0.1 experimental typed language frontend and LLVM IR emitter."""
import re
import math
import json
import struct
from .bindings import registry, Bound, tag
from dataclasses import dataclass
from .ownership import Owner,Borrow,RESOURCE_TYPES,RESOURCE_INITIALIZERS

class CompileError(Exception):
    pass

@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    col: int

TOKEN = re.compile(r'(?P<space>\s+)|(?P<comment>//[^\n]*)|(?P<string>"(?:[^"\\\r\n]|\\["\\nrt])*")|(?P<int>[0-9]+)|(?P<id>[A-Za-z_][A-Za-z0-9_]*)|(?P<punct>->|==|!=|<=|>=|&&|\|\||[{}();,:+*/%<>=!\-])')
KEYWORDS = set("fn let var if else while return true false Int Bool String Void print assert".split())

def lex(source):
    result=[]; p=0; line=col=1
    while p<len(source):
        m=TOKEN.match(source,p)
        if not m:
            raise CompileError(f"{line}:{col}: unexpected character {source[p]!r}")
        k=m.lastgroup; v=m.group()
        if k not in ('space','comment'):
            result.append(Token(v if k=='punct' or k=='id' and v in KEYWORDS else k,v,line,col))
        if '\n' in v:
            line+=v.count('\n'); col=len(v.rsplit('\n',1)[1])+1
        else: col+=len(v)
        p=m.end()
    result.append(Token('eof','',line,col)); return result

@dataclass(frozen=True)
class NativeImport:
    name: str
    token: Token
    alias: Token


def module_identifier(t,alias=False):
    reserved={'pub','import','as','mut','python','go','rust','Int64','Float32','Float64','UInt64',*ENCODED}
    if alias: reserved.update({'main','get','set','len','rank','dim','stride','at','uint','int64','f32','f64','dtype','layout','device','read_byte','write_byte','write_text',*RESOURCE_INITIALIZERS})
    if (not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', t.value)
            or t.value in reserved or re.fullmatch(r'(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])',t.value)):
        error(t,'invalid or reserved module name '+t.value)


class Program(list):
    def __init__(self, imports):
        super().__init__()
        self.imports = imports
        self.native = {}
        self.exports = set()
        self.script = False


class Parser:
    def __init__(self, source, project=None):
        self.project=project
        from .indent import looks_indented, lex_indented
        self.indented=looks_indented(source)
        self.ts=lex_indented(source) if self.indented else lex(source); self.i=0
    @property
    def t(self): return self.ts[self.i]
    def fail(self,m): raise CompileError(f"{self.t.line}:{self.t.col}: {m}")
    def take(self,k):
        if self.t.kind!=k: self.fail(f"expected {k}, got {self.t.value or 'end of file'}")
        t=self.t; self.i+=1; return t
    def match(self,k):
        if self.t.kind==k: return self.take(k)
        return None
    def typ(self, allow_void=False):
        if self.t.value in ENCODED:return self.take('id').value
        if self.t.value in ('Float64','Int64','UInt64','Float32'):
            return {'Int64':'Int','Float64':'Float64','UInt64':'UInt64','Float32':'Float32'}[self.take('id').value]
        if self.t.kind not in (('Int','Bool','String','Void') if allow_void else ('Int','Bool','String')):
            self.fail("expected type")
        return self.take(self.t.kind).value
    def parse(self):
        self.imports = {}
        self.modules = None
        funcs = Program(self.imports)
        self.native = funcs.native
        seen = set()
        while self.indented and self.t.value == "import" and self.ts[self.i+1].kind!="=":
            self.take("id")
            first = self.take("id")
            parts = [first]
            while self.match("."):
                parts.append(self.take("id"))
            module = ".".join(part.value for part in parts)
            foreign = first.value in ("python","go","rust")
            if foreign:
                if self.modules is None:
                    try: self.modules=registry(self.project)
                    except (KeyError,ValueError,TypeError,AttributeError,OSError) as exc:
                        self.fail(f"invalid dna.bindings.json: {exc}")
                if module not in self.modules: error(first, f"unknown adapter {module}")
            else:
                for part in parts: module_identifier(part)
            if self.t.value != "as": self.fail("expected as")
            self.take("id")
            alias = self.take("id")
            if alias.value in self.imports or alias.value in self.native: error(alias,"duplicate module alias")
            if not foreign: module_identifier(alias,alias=True)
            if module in seen: error(first,"duplicate import "+module)
            seen.add(module)
            if foreign: self.imports[alias.value]=module
            else: self.native[alias.value]=NativeImport(module,first,alias)
            self.take(";")
        if self.indented and self.t.kind not in ('fn','pub','eof'):
            funcs.script=True
            name = Token('id', 'main', self.t.line, self.t.col)
            body = []
            while self.t.kind != 'eof':
                if self.t.kind not in ('print','let','id'):
                    self.fail('expected a script statement')
                body.append(self.stmt())
            zero = Token('int', '0', self.t.line, self.t.col)
            body.append(('return', self.t, ('lit', zero)))
            funcs.append((name, [], 'Int', body))
            return funcs
        while self.t.kind!='eof':
            public=self.match('pub')
            self.take('fn'); name=self.take('id'); self.take('('); args=[]
            if public:
                if name.value=='main':error(name,'main cannot be exported')
                funcs.exports.add(name.value)
            if self.t.kind!=')':
                while True:
                    a=self.take('id'); self.take(':'); args.append((a,self.typ()))
                    if not self.match(','): break
            self.take(')')
            if name.value=='main' and not args and self.t.kind=='{' and not self.indented:
                body=self.block()
                if not body or body[-1][0]!='return':
                    body.append(('return',name,('lit',Token('int','0',name.line,name.col))))
                funcs.append((name,args,'Int',body))
            else:
                self.take('->'); ty=self.typ(True)
                funcs.append((name,args,ty,self.block()))
        return funcs
    def block(self):
        self.take('{'); st=[]
        while self.t.kind!='}':
            if self.t.kind=='eof': self.fail('unterminated block')
            st.append(self.stmt())
        self.take('}'); return st
    def stmt(self):
        t=self.t
        if t.kind in ('let','var'):
            self.take(t.kind)
            mutable = t.kind=='let' and self.t.value=='mut' and self.ts[self.i+1].kind=='id'
            if mutable: self.take('id')
            name=self.take('id'); ty=self.typ() if self.match(':') else None
            self.take('='); e=self.expr(); self.take(';'); return ('var' if mutable else t.kind,name,ty,e)
        if t.kind=='return':
            self.take('return'); e=None if self.t.kind==';' else self.expr()
            self.take(';'); return ('return',t,e)
        if t.kind in ('if','while'):
            self.take(t.kind); cond=self.expr(); body=self.block()
            other=self.block() if t.kind=='if' and self.match('else') else []
            return (t.kind,t,cond,body,other)
        if t.value=='println' and self.ts[self.i+1].kind=='!':
            self.take('id'); self.take('!'); self.take('(')
            fmt=self.take('string')
            if self.match(','):
                if not fmt.value.endswith('{}"'): self.fail('expected a trailing {} for one value')
                prefix=Token('string',fmt.value[:-3]+'"',fmt.line,fmt.col)
                e=self.expr()
                result=('print',t,e, prefix)
            else:
                result=('print',t,('lit',fmt))
            self.take(')'); self.take(';')
            return result
        if t.kind in ('print','assert'):
            self.take(t.kind); self.take('('); e=self.expr()
            if t.kind=='print' and e[0]=='lit' and e[1].kind=='string' and self.match('{'):
                label=e[1]
                text=label.value[:-1]
                if len(text)>1 and not text.endswith(' '): text+=' '
                prefix=Token('string',text+'"',label.line,label.col)
                name=self.take('id')
                self.take('}'); self.take(')'); self.take(';')
                return ('print',t,('name',name),prefix)
            self.take(')'); self.take(';')
            return (t.kind,t,e)
        if self.indented and t.kind=='id' and self.ts[self.i+1].kind==':':
            name=self.take('id'); self.take(':'); ty=self.typ(); self.take('='); e=self.expr(); self.take(';'); return ('var',name,ty,e)
        if t.kind=='id' and self.ts[self.i+1].kind=='=':
            name=self.take('id'); self.take('='); e=self.expr(); self.take(';'); return ('autoassign' if self.indented else 'assign',name,e)
        e=self.expr(); self.take(';'); return ('expr',t,e)
    PREC={'||':1,'&&':2,'==':3,'!=':3,'<':4,'<=':4,'>':4,'>=':4,'+':5,'-':5,'*':6,'/':6,'%':6}
    def expr(self,minimum=1):
        t=self.t
        if t.kind in ('-','!','not'):
            self.take(t.kind); left=('unary',t,self.expr(3 if t.kind=='not' else 7))
        elif t.kind=='(':
            self.take('('); left=self.expr(); self.take(')')
        elif t.kind in ('int','float','string','true','false'):
            self.take(t.kind); left=('lit',t)
        elif t.kind=='id':
            self.take('id')
            signature = None
            native = None
            if self.t.kind=="." and t.value in self.native:
                native=t
                self.take(".")
                t=self.take("id")
                if self.t.kind!="(":self.fail("expected native function call")
            elif self.match("."):
                if t.value not in self.imports: error(t,"unknown module alias")
                module = self.imports[t.value]
                t = self.take("id")
                signature = self.modules[module].get(t.value)
                if not signature: error(t, f"unknown adapter function {module}.{t.value}")
                if self.t.kind != "(": self.fail("expected foreign call")
            if self.match('('):
                args=[]
                if self.t.kind!=')':
                    while True:
                        if isinstance(signature,Bound) and signature.keywords:
                            offset=len(args)-len(signature.inputs)+len(signature.keywords)
                            if 0<=offset<len(signature.keywords):
                                key=signature.keywords[offset]
                                if self.t.value!=key: self.fail(f"expected keyword {key}=")
                                self.take("id")
                                self.take("=")
                        args.append(self.expr())
                        if not self.match(','): break
                self.take(')')
                if native: left=('qualified',t,args,native)
                else: left=('foreign',t,args,signature) if signature else ('call',t,args)
            else: left=('name',t)
        else: self.fail("expected expression")
        while self.PREC.get(self.t.kind,0)>=minimum:
            op=self.take(self.t.kind); right=self.expr(self.PREC[op.kind]+1); left=('binary',op,left,right)
        return left

ENCODED=('Bytes','Map','Json','List')
IRTYPE={**dict.fromkeys(ENCODED,'ptr'),'UInt64':'i64','Float32':'float','Float64':'double','Int':'i64','Bool':'i1','String':'ptr','Void':'void'}
def error(t,m): raise CompileError(f"{t.line}:{t.col}: {m}")

class Module:
    def __init__(self, funcs):
        self.imports = getattr(funcs,"imports",{})
        if getattr(funcs,"native",{}): raise CompileError("native modules require the LLVM project frontend")
        self.aliases=getattr(funcs,"aliases",{})
        self.graph=getattr(funcs,"graph",None)
        self.namespace=""
        self.origins=getattr(funcs,"origins",{})
        self.uses_rpc=False
        self.funcs=funcs; self.sigs={}; self.globals=[]; self.strings={}; self.uses_heap=False; self.uses_io=False
        for name,args,ret,_ in funcs:
            if name.value in self.imports: error(name,"function shadows module alias")
            if name.value in (RESOURCE_INITIALIZERS - {'reshape','slice','broadcast'}) | {'get','set','len','read_byte','write_byte','write_text'}: error(name,'reserved builtin')
            if name.value in self.sigs: error(name,"duplicate function")
            if len({a.value for a,_ in args})!=len(args): error(name,"duplicate parameter")
            self.sigs[name.value]=([ty for _,ty in args],ret)
        if self.sigs.get('main')!=([],'Int'):
            raise CompileError("program requires fn main() -> Int")
    def string(self,s):
        b=s.encode('utf-8')+b'\0'
        if b not in self.strings:
            name=f'@.str{len(self.strings)}{self.namespace}'
            self.globals.append(f'{name} = private unnamed_addr constant [{len(b)} x i8] c"'+''.join(f'\\{x:02X}' for x in b)+'"')
            self.strings[b]=name
        return self.strings[b]
    def fragments(self,cache):
        from .modules import located
        from copy import copy
        groups={u.path:[] for u in self.graph.units.values()}
        for f in self.funcs:groups[self.origins[f[0].value]].append(f)
        functions=[]
        for name in self.graph.order:
            path=self.graph.units[name].path
            funcs=groups[path]
            def generate():
                unit=copy(self)
                unit.strings={}
                unit.globals=[]
                unit.uses_heap=unit.uses_io=unit.uses_rpc=False
                unit.namespace="_"+name.encode("ascii").hex()
                with located(path):
                    bodies=[Function(unit,*f).emit() for f in funcs]
                return [bodies,unit.globals,unit.uses_heap,unit.uses_io,unit.uses_rpc]
            fragment=cache.get(name,funcs,self.imports,generate) if cache else generate()
            bodies,strings,heap,io,rpc=fragment
            functions.extend(bodies)
            self.globals.extend(strings)
            self.uses_heap |= heap
            self.uses_io |= io
            self.uses_rpc |= rpc
        return functions

    def emit(self, entry='main', cache=None):
        if self.sigs.get(entry) != ([], 'Int'):
            raise CompileError(f"entry point {entry} must take no arguments and return Int")
        fs=self.fragments(cache) if self.graph else [Function(self,*f).emit() for f in self.funcs]
        header=['; DNA v0.4 LLVM IR','declare i32 @printf(ptr, ...)','declare void @llvm.trap() cold noreturn nounwind', 'declare void @llvm.memset.p0.i64(ptr, i8, i64, i1)',
            'declare {i64, i1} @llvm.sadd.with.overflow.i64(i64, i64)',
            'declare {i64, i1} @llvm.ssub.with.overflow.i64(i64, i64)',
            'declare {i64, i1} @llvm.smul.with.overflow.i64(i64, i64)']
        header += ['declare {i64, i1} @llvm.u'+op+'.with.overflow.i64(i64, i64)' for op in ('add','sub','mul')]
        if self.imports:
            header += ["; adapters " + " ".join(sorted(set(self.imports.values()))),
                       "@dna_error = global i32 0", "@dna_live = global i64 0",
                       "declare i32 @dna_call(i8,i64,i64,i64,ptr,i64,ptr)"]
        finish=[]
        result="%r"
        if self.origins and not self.imports:
            header.append("@dna_error = internal global i32 0")
            finish=["  %status = load i32, ptr @dna_error",
                    "  %failed = icmp ne i32 %status, 0",
                    "  %result = select i1 %failed, i64 71, i64 %r"]
            result="%result"
        if self.uses_rpc:
            header.extend(["declare i32 @dna_end(i32)", "declare i32 @dna_rpc(i64,i32,i64,ptr,i32,ptr)",
                           "declare void @dna_drop(i64,i64)"])
            finish=["  %status = load i32, ptr @dna_error",
                    "  %done = call i32 @dna_end(i32 %status)",
                    "  store i32 %done, ptr @dna_error"]
        if self.uses_heap: header += ['declare ptr @calloc(i64, i64)', 'declare void @free(ptr)']
        if self.uses_io: header += ['declare i32 @getchar()', 'declare i32 @putchar(i32)']
        return '\n'.join(header+self.globals+fs+['define i32 @main() {','entry:',f'  %r = call i64 @tl_{entry}()',*finish,f'  %exit = trunc i64 {result} to i32','  ret i32 %exit','}'])+'\n'

def is_resource(e,sigs):
    return ((e[0]=="call" and e[1].value in RESOURCE_INITIALIZERS and e[1].value not in sigs)
            or (e[0]=="foreign" and (e[3].output in ("Tensor","Ints","Floats") or e[3].output.startswith("@"))))

class Function:
    def __init__(self, mod,name,args,ret,body):
        self.aliases=mod.aliases.get(name.value,mod.imports)
        self.mod=mod; self.name=name; self.args=args; self.ret=ret; self.body=body
        self.lines=[]; self.alloc=[]; self.scopes=[{}]; self.count=0; self.ended=False
        self.label='entry'
    def fresh(self,p='v'):
        self.count+=1; return f'{p}{self.count}'
    def ins(self,s): self.lines.append('  '+s)
    def val(self,s):
        r='%'+self.fresh(); self.ins(f'{r} = {s}'); return r
    def br(self,l): self.ins(f'br label %{l}'); self.ended=True
    def branch(self,v,a,b):
        self.ins(f'br i1 {v}, label %{a}, label %{b}'); self.ended=True
    def start(self,l): self.lines.append(l+':'); self.label=l; self.ended=False
    def count_live(self,delta):
        if self.mod.imports:
            old=self.val("load i64, ptr @dna_live")
            new=self.val(f"add i64 {old}, {delta}")
            self.ins(f"store i64 {new}, ptr @dna_live")

    def guard(self,cond,code=7):
        bad=self.fresh('trap'); good=self.fresh('ok'); self.branch(cond,bad,good)
        self.start(bad)
        self.cleanup_return()
        if self.mod.imports or self.mod.origins:
            self.ins(f"store i32 {code}, ptr @dna_error")
            result = "void" if self.ret=="Void" else f"{IRTYPE[self.ret]} zeroinitializer"
            self.ins(f"ret {result}")
        else:
            self.ins('call void @llvm.trap()')
            self.ins('unreachable')
        self.start(good)
    def var(self,t,ty,mut,v):
        if t.value in self.aliases: error(t,"local shadows module alias")
        if t.value in self.scopes[-1]: error(t,'duplicate local variable')
        ptr='%'+self.fresh('slot')
        self.alloc.append(f'  {ptr} = alloca {IRTYPE[ty]}')
        self.ins(f'store {IRTYPE[ty]} {v}, ptr {ptr}')
        self.scopes[-1][t.value]=(ty,mut,ptr)
    def find(self,t):
        for scope in reversed(self.scopes):
            if t.value in scope: return scope[t.value]
        return None
    def lookup(self,t):
        found=self.find(t)
        if found is not None: return found
        error(t,f'unknown variable {t.value}')
    def buffer_decl(self,t,mut,e):
        if t.value in self.aliases: error(t,"local shadows module alias")
        if t.value in self.scopes[-1]: error(t,'duplicate local variable')
        args=e[2]
        if len(args)!=1 or args[0][0]!='lit' or args[0][1].kind!='int': error(e[1],'buffer size must be an integer literal')
        n=int(args[0][1].value)
        if not 1<=n<=4096: error(e[1],'buffer size must be 1..4096')
        ptr='%'+self.fresh('array')
        self.alloc.append(f'  {ptr} = alloca [{n} x i64], align 8')
        self.ins(f'call void @llvm.memset.p0.i64(ptr {ptr}, i8 0, i64 {n*8}, i1 false)')
        self.scopes[-1][t.value]=('Buffer',mut,(ptr,n))
    def resource_decl(self,t,mut,e):
        if t.value in self.aliases: error(t,"local shadows module alias")
        if t.value in self.scopes[-1]: error(t,'duplicate local variable')
        if e[0]=="foreign" and isinstance(e[3],Bound):
            sig=e[3]
            _,value=self.dynamic(e,True)
            if sig.output in ("Ints","Floats"):
                ptr,n=value
                self.mod.uses_heap=True
                element="Int" if sig.output=="Ints" else "Float64"
                shape=tuple(map(str,sig.result_shape))
                self.scopes[-1][t.value]=("Heap",mut,Owner(ptr,n,element=element,shape=shape))
                if shape:
                    self.count_live(1)
                    self.guard(self.val(f"icmp ne i64 {n}, {math.prod(sig.result_shape)}"))
                    return
            else:
                self.scopes[-1][t.value]=("Handle",False,(sig.output,sig.language,value))
            self.count_live(1)
            return
        if e[0]=="foreign":
            self.mod.uses_heap=True
            ptr=self.val("call ptr @calloc(i64 3, i64 8)")
            self.guard(self.val(f"icmp eq ptr {ptr}, null"))
            self.count_live(1)
            # Register before evaluating arguments, without exposing a partial result.
            scope=self.scopes[-1]
            key="<pending tensor>"
            scope[key]=("Tensor",False,Owner(ptr,"3"))
            self.foreign(e,ptr)
            scope[t.value]=scope.pop(key)
            return
        op=e[1].value; args=e[2]
        if op in ('reshape','slice','broadcast'):
            self.transform(t,mut,op,args)
            return
        if op=='buffer': self.buffer_decl(t,mut,e); return
        if op=='heap':
            element='Int'
            if len(args)==2 and args[1][0]=='name' and args[1][1].value in ('Int64','Float64'):
                if args[1][1].value=='Float64': element='Float64'
            elif len(args)!=1: error(e[1],'heap requires one length and optional Int64 or Float64')
            ty,n=self.expr(args[0]); self.expect(e[1],ty,'Int')
            invalid=self.val(f'icmp uge i64 {n}, 1000001')
            empty=self.val(f'icmp eq i64 {n}, 0')
            self.guard(self.val(f'or i1 {invalid}, {empty}'))
            self.mod.uses_heap=True
            ptr=self.val(f'call ptr @calloc(i64 {n}, i64 8)')
            self.guard(self.val(f'icmp eq ptr {ptr}, null'))
            self.count_live(1)
            self.scopes[-1][t.value]=('Heap',mut,Owner(ptr,n,element=element)); return
        if len(args)!=1 or args[0][0]!='name': error(e[1],f'{op} requires a heap owner name')
        src=args[0][1]; ty,src_mut,owner=self.lookup(src)
        if ty!='Heap': error(src,f'{op} requires a heap owner, not {ty}')
        if not owner.alive: error(src,'use after move')
        if op=='move':
            if src.value not in self.scopes[-1] or self.scopes[-1][src.value][2] is not owner:
                error(src,'move requires an owner declared in the same lexical block')
            if owner.shared or owner.exclusive: error(src,'cannot move a borrowed owner')
            owner.alive=False
            self.scopes[-1][t.value]=('Heap',mut,Owner(owner.ptr,owner.length,element=owner.element,shape=owner.shape)); return
        exclusive=op=='borrow_mut'
        if owner.exclusive or (exclusive and owner.shared): error(src,'conflicting borrow')
        if exclusive and not src_mut: error(src,'mutable borrow requires a mutable owner')
        if exclusive: owner.exclusive=True
        else: owner.shared+=1
        self.scopes[-1][t.value]=('Borrow',exclusive,Borrow(owner,exclusive))
    def tensor_owner(self,t,args):
        if not args or args[0][0]!='name': error(t,'expected local dense array')
        ty,_,owner=self.lookup(args[0][1])
        if ty=='Borrow': owner=owner.owner
        elif ty!='Heap': error(t,'expected heap array')
        elif owner.exclusive: error(t,'owner access conflicts with mutable borrow')
        if not owner.alive: error(t,'use after move')
        return owner
    def dimensions(self,t,args):
        dims=[]
        for arg in args:
            ty,v=self.expr(arg)
            self.expect(t,ty,'Int')
            dims.append(v)
        return tuple(dims)
    def transform(self,t,mut,op,args):
        src=self.tensor_owner(t,args)
        if not 2<=len(args)<=9: error(t,'expected 1..8 dimensions')
        shape=self.dimensions(t,args[1:])
        old=src.shape or (src.length,)
        if op=='slice':
            if len(shape)!=2: error(t,'slice requires flat start and stop')
            start,stop=shape
            self.guard(self.val(f'icmp uge i64 {start}, {stop}'))
            self.guard(self.val(f'icmp ugt i64 {stop}, {src.length}'))
            n=self.val(f'sub i64 {stop}, {start}')
            shape=(n,)
        else:
            n='1'
            for d in shape:
                self.guard(self.val(f'icmp sle i64 {d}, 0'))
                n=self.checked('mul',n,d)
                self.guard(self.val(f'icmp ugt i64 {n}, 1000000'))
            if op=='reshape': self.guard(self.val(f'icmp ne i64 {n}, {src.length}'))
            else:
                if len(old)>len(shape): error(t,'broadcast cannot reduce rank')
                for a,b in zip(reversed(old),reversed(shape)):
                    different=self.val(f'icmp ne i64 {a}, {b}')
                    many=self.val(f'icmp ne i64 {a}, 1')
                    self.guard(self.val(f'and i1 {different}, {many}'))
        ptr=self.val(f'call ptr @calloc(i64 {n}, i64 8)')
        self.guard(self.val(f'icmp eq ptr {ptr}, null'))
        self.count_live(1)
        self.scopes[-1][t.value]=('Heap',mut,Owner(ptr,n,element=src.element,shape=shape))
        loop,end=self.fresh('copy'),self.fresh('done')
        before=self.label
        nxt='%'+self.fresh()
        self.br(loop)
        self.start(loop)
        i=self.val(f'phi i64 [0, %{before}], [{nxt}, %{loop}]')
        index=i
        if op=='slice': index=self.val(f'add i64 {i}, {start}')
        elif op=='broadcast':
            index,stride,q='0','1',i
            for a,b in zip(reversed(old),reversed(shape)):
                digit=self.val(f'urem i64 {q}, {b}')
                digit=self.val(f'urem i64 {digit}, {a}')
                term=self.val(f'mul i64 {digit}, {stride}')
                index=self.val(f'add i64 {index}, {term}')
                stride=self.val(f'mul i64 {stride}, {a}')
                q=self.val(f'udiv i64 {q}, {b}')
        address=self.val(f'getelementptr i64, ptr {src.ptr}, i64 {index}')
        value=self.val(f'load i64, ptr {address}')
        dest=self.val(f'getelementptr i64, ptr {ptr}, i64 {i}')
        self.ins(f'store i64 {value}, ptr {dest}')
        self.ins(f'{nxt} = add i64 {i}, 1')
        self.branch(self.val(f'icmp ult i64 {nxt}, {n}'),loop,end)
        self.start(end)
    def tensor_query(self,t,args):
        src=self.tensor_owner(t,args)
        shape=src.shape or (src.length,)
        if t.value=='at':
            if len(args)!=len(shape)+1:error(t,'wrong tensor rank')
            flat='0'
            for d,i in zip(shape,self.dimensions(t,args[1:])):
                self.guard(self.val(f'icmp uge i64 {i}, {d}'))
                base=self.val(f'mul i64 {flat}, {d}')
                flat=self.val(f'add i64 {base}, {i}')
            addr=self.val(f'getelementptr i64, ptr {src.ptr}, i64 {flat}')
            return src.element,self.val(f'load {IRTYPE[src.element]}, ptr {addr}')
        if t.value in ('dim','stride'):
            if len(args)!=2 or args[1][0]!='lit' or args[1][1].kind!='int': error(t,'axis must be an integer literal')
            axis=int(args[1][1].value)
            if axis>=len(shape): error(t,'axis outside tensor rank')
            if t.value=='dim':return 'Int',shape[axis]
            stride='1'
            for d in shape[axis+1:]: stride=self.val(f'mul i64 {stride}, {d}')
            return 'Int',stride
        if len(args)!=1:error(t,'expected one tensor')
        if t.value=='rank': return 'Int',str(len(shape))
        return 'String',self.mod.string({'dtype':'Int64' if src.element=='Int' else src.element,'device':'cpu','layout':'C'}[t.value])
    def cleanup_scope(self,scope):
        # Emitting cleanup is path-specific; do not mutate compiler state at return.
        for ty,_,resource in reversed(list(scope.values())):
            if ty=="Handle":
                _,lang,value=resource
                self.ins(f"call void @dna_drop(i64 {lang}, i64 {value})")
                self.count_live(-1)
            if ty in ('Heap','Tensor') and resource.alive:
                self.count_live(-1)
                self.ins(f'call void @free(ptr {resource.ptr})')
    def cleanup_return(self):
        for scope in reversed(self.scopes): self.cleanup_scope(scope)
    def release_borrows(self,scope):
        for ty,_,resource in reversed(list(scope.values())):
            if ty=='Borrow':
                if resource.exclusive: resource.owner.exclusive=False
                else: resource.owner.shared-=1
    def buffer_call(self,t,args):
        op=t.value; expected={'get':2,'set':3,'len':1}[op]
        if len(args)!=expected or args[0][0]!='name': error(t,f'{op} requires a local buffer name and {expected-1} other arguments')
        ty,mut,loc=self.lookup(args[0][1])
        if ty=='Buffer':
            ptr,n=loc
        elif ty in ('Heap','Tensor'):
            if not loc.alive: error(args[0][1],'use after move')
            if loc.exclusive or (op=='set' and loc.shared): error(args[0][1],'owner access conflicts with active borrow')
            ptr,n=loc.ptr,loc.length
        elif ty=='Borrow':
            if not loc.owner.alive: error(args[0][1],'borrowed owner is no longer live')
            ptr,n=loc.owner.ptr,loc.owner.length
        else: error(t,'expected Buffer, Heap or Borrow')
        if op=='len': return 'Int',str(n)
        if op=='set' and not mut: error(t,'cannot mutate immutable buffer or shared borrow')
        it,idx=self.expr(args[1]); self.expect(t,it,'Int')
        self.guard(self.val(f'icmp uge i64 {idx}, {n}'))
        if ty=='Buffer': address=self.val(f'getelementptr [{n} x i64], ptr {ptr}, i64 0, i64 {idx}')
        else: address=self.val(f'getelementptr i64, ptr {ptr}, i64 {idx}')
        element='Int' if ty=='Buffer' else (loc.owner if ty=='Borrow' else loc).element
        if op=='get': return element,self.val(f'load {IRTYPE[element]}, ptr {address}')
        vt,v=self.expr(args[2]); self.expect(t,vt,element)
        self.ins(f'store {IRTYPE[element]} {v}, ptr {address}')
        return 'Void',None
    def expect(self,t,actual,wanted):
        if actual!=wanted: error(t,f'expected {wanted}, got {actual}')
    def checked(self,op,a,b,sign="s"):
        pair=self.val(f'call {{i64, i1}} @llvm.{sign}{op}.with.overflow.i64(i64 {a}, i64 {b})')
        v=self.val(f'extractvalue {{i64, i1}} {pair}, 0')
        o=self.val(f'extractvalue {{i64, i1}} {pair}, 1'); self.guard(o); return v
    def dynamic(self,e,binding=False):
        self.mod.uses_rpc=True
        _,t,args,sig=e
        if len(args)!=len(sig.inputs): error(t,"incorrect number of arguments")
        if sig.output in ("Ints","Floats") and not binding:
            error(t,"array result must initialize a local binding")
        if sig.output.startswith("@") and not binding:
            error(t,"opaque object must initialize a local binding")
        buf="%"+self.fresh("args")
        out="%"+self.fresh("out")
        self.alloc.extend([f"  {buf} = alloca [{max(1,len(args)*3)} x i64]",f"  {out} = alloca [2 x i64]"])
        for i,(arg,want) in enumerate(zip(args,sig.inputs)):
            length="0"
            if want.startswith("@"):
                if arg[0]!="name": error(t,"expected local object")
                kind,_,loc=self.lookup(arg[1])
                if kind!="Handle" or loc[0]!=want: error(t,f"expected {want}")
                value=loc[2]
            elif want in ("Ints","Floats"):
                if arg[0]!="name": error(t,"expected array name")
                kind,_,owner=self.lookup(arg[1])
                if kind=="Borrow":owner=owner.owner
                elif kind not in ("Heap","Tensor"):error(t,"expected array")
                elif owner.exclusive:error(t,"array has exclusive borrow")
                if not owner.alive:error(t,"use after move")
                self.expect(t,owner.element,"Int" if want=="Ints" else "Float64")
                value=self.val(f"ptrtoint ptr {owner.ptr} to i64")
                length=owner.length
                if sig.shapes and sig.shapes[i]:
                    expected=sig.shapes[i]
                    self.guard(self.val(f"icmp ne i64 {length}, {math.prod(expected)}"))
                    if owner.shape:
                        if len(owner.shape)!=len(expected): error(t,'wrong tensor rank')
                        for extent,dim in zip(owner.shape,expected):
                            self.guard(self.val(f"icmp ne i64 {extent}, {dim}"))
            else:
                ty,value=self.expr(arg)
                if want in ENCODED and ty=="String" and arg[0]=="lit":
                    literal=json.loads(arg[1].value)
                    try:
                        if want=="Bytes":
                            if not re.fullmatch(r"(?:[a-fA-F0-9]{2})*",literal):raise ValueError()
                        else:
                            parsed=json.loads(literal)
                            json.dumps(parsed,allow_nan=False)
                            if want=="Map" and not isinstance(parsed,dict):raise ValueError()
                            if want=="List" and not isinstance(parsed,list):raise ValueError()
                    except ValueError:error(arg[1],f"invalid {want} literal")
                    ty=want
                self.expect(t,ty,want)
                if ty=="String" or ty in ENCODED:value=self.val(f"ptrtoint ptr {value} to i64")
                if ty=="Bool":value=self.val(f"zext i1 {value} to i64")
                if ty=="Float64":value=self.val(f"bitcast double {value} to i64")
            for j,word in enumerate((tag(want),value,length)):
                ptr=self.val(f"getelementptr i64, ptr {buf}, i64 {3*i+j}")
                self.ins(f"store i64 {word}, ptr {ptr}")
        result=tag(sig.output)
        status=self.val(f"call i32 @dna_rpc(i64 {sig.language}, i32 {sig.opcode}, i64 {len(args)}, ptr {buf}, i32 {result}, ptr {out})")
        self.guard(self.val(f"icmp ne i32 {status}, 0"),status)
        if result==0:return "Void",None
        v=self.val(f"load i64, ptr {out}")
        if result in (6,7):
            ptr=self.val(f"inttoptr i64 {v} to ptr")
            addr=self.val(f"getelementptr i64, ptr {out}, i64 1")
            return sig.output,(ptr,self.val(f"load i64, ptr {addr}"))
        if result==4 or result>=8:return sig.output,self.val(f"inttoptr i64 {v} to ptr")
        if result==2:v=self.val(f"bitcast i64 {v} to double")
        if result==3:v=self.val(f"trunc i64 {v} to i1")
        return sig.output,v

    def foreign(self,e,out=None):
        if isinstance(e[3],Bound):return self.dynamic(e)
        _,t,args,sig=e
        if len(args)!=len(sig.inputs): error(t,"incorrect number of arguments")
        if sig.output=="Tensor" and out is None: error(t,"tensor must initialize a local binding")
        words=["0"]*3
        data,n="null","0"
        for i,(arg,wanted) in enumerate(zip(args,sig.inputs)):
            if wanted=="Array":
                if arg[0]!="name": error(t,"expected owned Int64 array or tensor")
                ty,_,owner=self.lookup(arg[1])
                if ty not in ("Heap","Tensor","Borrow"): error(t,"expected Int64 array or tensor")
                if ty=="Borrow": owner=owner.owner
                elif owner.exclusive: error(t,"owner access conflicts with active borrow")
                if not owner.alive: error(t,"use after move")
                if owner.element!="Int": error(t,"expected Int64 array or tensor")
                data,n=owner.ptr,owner.length
                continue
            ty,v=self.expr(arg)
            self.expect(t,ty,wanted)
            if ty=="String": data=v
            elif ty=="Bool": words[i]=self.val(f"zext i1 {v} to i64")
            else: words[i]=v
        if out is None:
            out="%"+self.fresh("result")
            self.alloc.append(f"  {out} = alloca i64")
        inputs=", ".join(f"i64 {v}" for v in words)
        status=self.val(f"call i32 @dna_call(i8 {sig.opcode}, {inputs}, ptr {data}, i64 {n}, ptr {out})")
        self.guard(self.val(f"icmp ne i32 {status}, 0"),status)
        if sig.output=="Tensor": return
        value=self.val(f"load i64, ptr {out}")
        if sig.output=="Bool": value=self.val(f"trunc i64 {value} to i1")
        return sig.output,value

    def finite32(self,v):
        bits=self.val(f'bitcast float {v} to i32')
        exp=self.val(f'and i32 {bits}, 2139095040')
        self.guard(self.val(f'icmp eq i32 {exp}, 2139095040'))
        return v
    def expr(self,e):
        k,t,*args=e
        if k=="foreign": return self.foreign(e)
        if k=="lit" and t.kind=="float":
            value=float(t.value)
            if not math.isfinite(value): error(t,"nonfinite Float64")
            return "Float64","0x"+struct.pack(">d",value).hex()
        if k=='lit':
            if t.kind=='int':
                if int(t.value)>2**63-1: error(t,'integer literal out of range')
                return 'Int',t.value
            if t.kind=='string':
                import json
                try: value=json.loads(t.value)
                except ValueError: error(t,'invalid string literal')
                return 'String',self.mod.string(value)
            return 'Bool','1' if t.kind=='true' else '0'
        if k=='name':
            ty,_,ptr=self.lookup(t)
            if ty in RESOURCE_TYPES: error(t,'owned buffers and borrows cannot be copied, returned, or passed as values')
            return ty,self.val(f'load {IRTYPE[ty]}, ptr {ptr}')
        if k=='call':
            if t.value in ('uint','int64','f32','f64') and t.value not in self.mod.sigs:
                if len(args[0])!=1: error(t,'conversion requires one value')
                src=args[0][0]
                if t.value=='uint' and src[0]=='lit' and src[1].kind=='int':
                    if int(src[1].value)>=2**64: error(t,'UInt64 literal out of range')
                    return 'UInt64',src[1].value
                ty,v=self.expr(src)
                if t.value in ('uint','int64'):
                    self.expect(t,ty,'Int' if t.value=='uint' else 'UInt64')
                    self.guard(self.val(f'icmp slt i64 {v}, 0'))
                    return ('UInt64' if t.value=='uint' else 'Int'),v
                if t.value=='f64':
                    self.expect(t,ty,'Float32')
                    return 'Float64',self.val(f'fpext float {v} to double')
                self.expect(t,ty,'Float64')
                return 'Float32',self.finite32(self.val(f'fptrunc double {v} to float'))
            if t.value in ('read_byte','write_byte','write_text'):
                self.mod.uses_io=True
                vals=args[0]
                if t.value=='read_byte':
                    if vals: error(t,'read_byte expects no arguments')
                    v=self.val('call i32 @getchar()'); return 'Int',self.val(f'sext i32 {v} to i64')
                if len(vals)!=1: error(t,'output expects one argument')
                ty,v=self.expr(vals[0])
                if t.value=='write_byte':
                    self.expect(t,ty,'Int'); self.guard(self.val(f'icmp uge i64 {v}, 256'))
                    q=self.val(f'trunc i64 {v} to i32'); result=self.val(f'call i32 @putchar(i32 {q})')
                else:
                    self.expect(t,ty,'String'); fmt=self.mod.string('%s')
                    result=self.val(f'call i32 (ptr, ...) @printf(ptr {fmt}, ptr {v})')
                self.guard(self.val(f'icmp slt i32 {result}, 0')); return 'Void',None
            if t.value in RESOURCE_INITIALIZERS and t.value not in self.mod.sigs: error(t,f'{t.value} must initialize a local binding')
            if t.value in ('rank','dim','stride','at','layout','device','dtype') and t.value not in self.mod.sigs:
                return self.tensor_query(t,args[0])
            if t.value in ('get','set','len'): return self.buffer_call(t,args[0])
            if t.value not in self.mod.sigs: error(t, f'unknown function {t.value}')
            types,ret=self.mod.sigs[t.value]
            if len(args[0])!=len(types): error(t,'incorrect number of arguments')
            vals=[]
            for e,wanted in zip(args[0],types):
                ty,v=self.expr(e); self.expect(t,ty,wanted); vals.append(f'{IRTYPE[ty]} {v}')
            call=f'call {IRTYPE[ret]} @tl_{t.value}('+', '.join(vals)+')'
            if ret=='Void':
                self.ins(call)
                result=None
            else: result=self.val(call)
            if self.mod.imports or self.mod.origins:
                status=self.val("load i32, ptr @dna_error")
                self.guard(self.val(f"icmp ne i32 {status}, 0"),status)
            return ret,result
        if k=='unary':
            if t.kind=='-' and args[0][0]=='lit' and args[0][1].kind=='int' and int(args[0][1].value)==2**63:
                return 'Int',str(-2**63)
            ty,v=self.expr(args[0])
            if t.kind in ('!','not'):
                self.expect(t,ty,'Bool'); return ty,self.val(f'xor i1 {v}, true')
            if ty in ("Float64","Float32"): return ty,self.val(f"fneg {IRTYPE[ty]} {v}")
            self.expect(t,ty,'Int'); return ty,self.checked('sub','0',v)
        a,b=args; op=t.kind
        ta,va=self.expr(a)
        if op in ('&&','||'):
            self.expect(t,ta,'Bool'); prev=self.label; rhs=self.fresh('rhs'); end=self.fresh('logic')
            if op=='&&': self.branch(va,rhs,end); skip='0'
            else: self.branch(va,end,rhs); skip='1'
            self.start(rhs); tb,vb=self.expr(b); self.expect(t,tb,'Bool'); right=self.label
            self.br(end); self.start(end)
            return 'Bool',self.val(f'phi i1 [{skip}, %{prev}], [{vb}, %{right}]')
        tb,vb=self.expr(b)
        if ta=="UInt64":
            self.expect(t,tb,ta)
            pred={"==":"eq","!=":"ne","<":"ult","<=":"ule",">":"ugt",">=":"uge"}
            if op in pred: return "Bool",self.val(f"icmp {pred[op]} i64 {va}, {vb}")
            if op in ('/','%'):
                self.guard(self.val(f'icmp eq i64 {vb}, 0'))
                return ta,self.val(f'{"udiv" if op=="/" else "urem"} i64 {va}, {vb}')
            return ta,self.checked({'+':'add','-':'sub','*':'mul'}[op],va,vb,'u')
        if ta in ("Float64","Float32"):
            self.expect(t,tb,ta)
            pred={"==":"oeq","!=":"one","<":"olt","<=":"ole",">":"ogt",">=":"oge"}
            if op in pred: return "Bool",self.val(f"fcmp {pred[op]} {IRTYPE[ta]} {va}, {vb}")
            ins={"+":"fadd","-":"fsub","*":"fmul","/":"fdiv"}.get(op)
            if not ins: error(t,"unsupported Float64 operation")
            value=self.val(f"{ins} {IRTYPE[ta]} {va}, {vb}")
            if ta=="Float32": return ta,self.finite32(value)
            bits=self.val(f"bitcast double {value} to i64")
            exponent=self.val(f"and i64 {bits}, 9218868437227405312")
            self.guard(self.val(f"icmp eq i64 {exponent}, 9218868437227405312"))
            return ta,value
        if op in ('==','!='):
            self.expect(t,tb,ta)
            if ta not in ('Int','Bool'): error(t,'equality requires Int or Bool')
            return 'Bool',self.val(f'icmp {"eq" if op=="==" else "ne"} {IRTYPE[ta]} {va}, {vb}')
        self.expect(t,ta,'Int'); self.expect(t,tb,'Int')
        if op in ('+','-','*'): return 'Int',self.checked({'+':'add','-':'sub','*':'mul'}[op],va,vb)
        if op in ('/','%'):
            z=self.val(f'icmp eq i64 {vb}, 0')
            mn=self.val(f'icmp eq i64 {va}, -9223372036854775808')
            neg=self.val(f'icmp eq i64 {vb}, -1')
            both=self.val(f'and i1 {mn}, {neg}'); self.guard(self.val(f'or i1 {z}, {both}'))
            return 'Int',self.val(f'{"sdiv" if op=="/" else "srem"} i64 {va}, {vb}')
        pred={"<":"slt","<=":"sle",">":"sgt",">=":"sge"}[op]; return 'Bool',self.val(f'icmp {pred} i64 {va}, {vb}')
    def block(self,body,nested=True):
        if nested: self.scopes.append({})
        for st in body:
            if self.ended: error(st[1],'unreachable statement')
            self.stmt(st)
        if nested:
            scope=self.scopes[-1]
            if not self.ended: self.cleanup_scope(scope)
            self.release_borrows(scope); self.scopes.pop()
    def stmt(self,s):
        k,t,*a=s
        if k in ('let','var'):
            if is_resource(a[1],self.mod.sigs):
                if a[0] is not None: error(t,'resource uses inferred type')
                self.resource_decl(t,k=='var',a[1]); return
            ty,v=self.expr(a[1]); declared=a[0] or ty
            if ty=='Void': error(t,'cannot bind Void')
            self.expect(t,ty,declared); self.var(t,ty,k=='var',v)
        elif k in ('assign','autoassign'):
            found=self.find(t)
            if k=='autoassign' and found is None:
                if is_resource(a[0],self.mod.sigs): self.resource_decl(t,True,a[0]); return
                ty,v=self.expr(a[0])
                if ty=='Void': error(t,'cannot bind Void')
                self.var(t,ty,True,v); return
            ty,mut,ptr=self.lookup(t)
            if ty in RESOURCE_TYPES: error(t,'owned buffer cannot be reassigned or borrow rebound')
            if not mut: error(t,'cannot assign to immutable let')
            actual,v=self.expr(a[0]); self.expect(t,actual,ty); self.ins(f'store {IRTYPE[ty]} {v}, ptr {ptr}')
        elif k=='return':
            ty,v=self.expr(a[0]) if a[0] else ('Void',None)
            self.expect(t,ty,self.ret); self.cleanup_return(); self.ins('ret void' if ty=='Void' else f'ret {IRTYPE[ty]} {v}'); self.ended=True
        elif k=='assert':
            ty,v=self.expr(a[0]); self.expect(t,ty,'Bool'); self.guard(self.val(f'xor i1 {v}, true'))
        elif k=='print':
            if len(a)>1:
                writer=Token('id','write_text',t.line,t.col)
                self.expr(('call',writer,[('lit',a[1])]))
            ty,v=self.expr(a[0])
            if ty=='Float32': ty,v='Float64',self.val(f'fpext float {v} to double')
            if ty=='UInt64': fmt=self.mod.string('%llu\n'); self.ins(f'call i32 (ptr, ...) @printf(ptr {fmt}, i64 {v})')
            elif ty=='Int': fmt=self.mod.string('%lld\n'); self.ins(f'call i32 (ptr, ...) @printf(ptr {fmt}, i64 {v})')
            elif ty=='Float64': fmt=self.mod.string('%.17g\n'); self.ins(f'call i32 (ptr, ...) @printf(ptr {fmt}, double {v})')
            elif ty=='String' or ty in ENCODED: fmt=self.mod.string('%s\n'); self.ins(f'call i32 (ptr, ...) @printf(ptr {fmt}, ptr {v})')
            elif ty=='Bool':
                fmt=self.mod.string('%s\n'); yes=self.mod.string('true'); no=self.mod.string('false')
                chosen=self.val(f'select i1 {v}, ptr {yes}, ptr {no}')
                self.ins(f'call i32 (ptr, ...) @printf(ptr {fmt}, ptr {chosen})')
            else: error(t,'cannot print Void')
        elif k=='expr': self.expr(a[0])
        elif k=='if':
            ty,v=self.expr(a[0]); self.expect(t,ty,'Bool')
            yes,no,end=[self.fresh(n) for n in ('then','else','join')]
            self.branch(v,yes,no); self.start(yes); self.block(a[1]); yes_end=self.ended
            if not yes_end: self.br(end)
            self.start(no); self.block(a[2]); no_end=self.ended
            if not no_end: self.br(end)
            if not (yes_end and no_end): self.start(end)
        elif k=='while':
            cond,body,end=[self.fresh(n) for n in ('cond','loop','exit')]
            self.br(cond); self.start(cond); ty,v=self.expr(a[0]); self.expect(t,ty,'Bool')
            self.branch(v,body,end); self.start(body); self.block(a[1])
            if not self.ended: self.br(cond)
            self.start(end)
    def emit(self):
        self.start('entry')
        for idx,(t,ty) in enumerate(self.args): self.var(t,ty,False,f'%arg{idx}')
        self.block(self.body,False)
        if not self.ended:
            if self.ret!='Void': error(self.name,'missing return on some path')
            self.cleanup_return(); self.ins('ret void')
        params=', '.join(f'{IRTYPE[ty]} %arg{i}' for i,(_,ty) in enumerate(self.args))
        return f'define {IRTYPE[self.ret]} @tl_{self.name.value}({params}) {{\n'+'\n'.join(self.lines[:1]+self.alloc+self.lines[1:])+'\n}'

def program_for(source,project=None,entry=None):
    program=Parser(source,project).parse()
    if not program.native:return program,None
    from .modules import Graph,bind
    graph=Graph(source,project,entry,initial=program)
    return bind(graph),graph


def compile_source(source,project=None,entry=None):
    return Module(program_for(source,project,entry)[0]).emit()
