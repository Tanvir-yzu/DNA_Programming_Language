"""Native LLVM backend. Prefer clang; Linux x86-64 fallback uses LLVM C API."""
import ctypes as C
import ctypes.util
import os
import re
from pathlib import Path
import platform
import shutil
import sys
import subprocess
import tempfile

class BackendError(Exception):
    pass

# Use the wide console API only for an actual Windows console. Pipes and
# files keep the original UTF-8 bytes, even when CMD uses an OEM code page.
_WINDOWS_TEXT = r'''
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
int dna_text(const char *format, const char *text) {
    int newline = format[2] == '\n';
    HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    DWORD mode, written;
    if (!GetConsoleMode(out, &mode)) return newline ? puts(text) : fputs(text, stdout);
    int size = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text, -1, NULL, 0);
    if (!size) return -1;
    WCHAR *wide = malloc((size_t)size * sizeof(WCHAR));
    if (!wide) return -1;
    int ok = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text, -1, wide, size)
        && fflush(stdout) == 0
        && (size == 1 || (WriteConsoleW(out, wide, size - 1, &written, NULL)
                          && written == (DWORD)(size - 1)));
    free(wide);
    if (!ok) return -1;
    return newline ? putchar('\n') : 0;
}
'''

def _llvm_library():
    for name in ('LLVM-19','LLVM-18','LLVM-17','LLVM'):
        lib=ctypes.util.find_library(name)
        if lib: return C.CDLL(lib)
    raise BackendError('Install Clang (LLVM 17+) and a native linker.')

def linux_object(ir, output, optimization):
    if platform.system()!='Linux' or platform.machine() not in ('x86_64','AMD64'):
        raise BackendError('Clang is required on this platform.')
    lib=_llvm_library(); ptr=C.c_void_p; char=C.c_char_p; i=C.c_int
    def fn(name, ret, *arg):
        f=getattr(lib,name); f.restype=ret; f.argtypes=list(arg); return f
    for name in ('TargetInfo','Target','TargetMC','AsmPrinter'):
        fn('LLVMInitializeX86'+name,None)()
    dispose=fn('LLVMDisposeMessage',None,ptr)
    ctx=fn('LLVMContextCreate',ptr)(); mod=ptr(); tm=None; triple=None
    def details(p):
        if not p.value: return 'unknown LLVM error'
        s=C.string_at(p.value).decode(errors='replace'); dispose(p.value); return s
    try:
        data=ir.encode()
        buf=fn('LLVMCreateMemoryBufferWithMemoryRangeCopy',ptr,char,C.c_size_t,char)(data,len(data),b'dna')
        err=ptr()
        if fn('LLVMParseIRInContext',i,ptr,ptr,C.POINTER(ptr),C.POINTER(ptr))(ctx,buf,C.byref(mod),C.byref(err)):
            raise BackendError(details(err))
        err=ptr()
        if fn('LLVMVerifyModule',i,ptr,i,C.POINTER(ptr))(mod,2,C.byref(err)):
            raise BackendError(details(err))
        if err.value: dispose(err.value)
        triple=fn('LLVMGetDefaultTargetTriple',ptr)(); triple_b=C.string_at(triple)
        target=ptr(); err=ptr()
        if fn('LLVMGetTargetFromTriple',i,char,C.POINTER(ptr),C.POINTER(ptr))(triple_b,C.byref(target),C.byref(err)):
            raise BackendError(details(err))
        tm=fn('LLVMCreateTargetMachine',ptr,ptr,char,char,char,i,i,i)(target,triple_b,b'generic',b'',optimization,2,0)
        if not tm: raise BackendError('LLVM target machine creation failed')
        fn('LLVMSetTarget',None,ptr,char)(mod,triple_b)
        layout=fn('LLVMCreateTargetDataLayout',ptr,ptr)(tm)
        try:
            dl=fn('LLVMCopyStringRepOfTargetData',ptr,ptr)(layout)
            try: fn('LLVMSetDataLayout',None,ptr,char)(mod,C.string_at(dl))
            finally: dispose(dl)
        finally: fn('LLVMDisposeTargetData',None,ptr)(layout)
        # Run LLVM's standard optimization pipeline before code generation.
        options=fn('LLVMCreatePassBuilderOptions',ptr)()
        try:
            pipeline=f'default<O{optimization}>'.encode()
            result=fn('LLVMRunPasses',ptr,ptr,char,ptr,ptr)(mod,pipeline,tm,options)
            if result:
                msg=fn('LLVMGetErrorMessage',ptr,ptr)(result)
                try: raise BackendError(C.string_at(msg).decode(errors='replace'))
                finally: fn('LLVMDisposeErrorMessage',None,ptr)(msg)
        finally: fn('LLVMDisposePassBuilderOptions',None,ptr)(options)
        err=ptr()
        if fn('LLVMTargetMachineEmitToFile',i,ptr,ptr,char,i,C.POINTER(ptr))(tm,mod,os.fsencode(output),1,C.byref(err)):
            raise BackendError(details(err))
    finally:
        if tm: fn('LLVMDisposeTargetMachine',None,ptr)(tm)
        if triple: dispose(triple)
        if mod.value: fn('LLVMDisposeModule',None,ptr)(mod)
        fn('LLVMContextDispose',None,ptr)(ctx)

def link_adapters(cmd, temp, output, optimization, project, modules):
    from .packages import check, paths
    from .adapter_sources import RUST
    root = Path(project or ".").resolve()
    try:
        from .bindings import read
        catalog=read(root)
        check(root,[catalog[m]["package"] if m in catalog else m.replace(".",":") for m in modules])
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise BackendError(f"adapter setup: {exc}") from exc
    _, python, go = paths(root)
    rustc = shutil.which("rustc")
    if not rustc:
        raise BackendError("polyglot builds require rustc and a native linker")
    env = dict(os.environ, RUSTUP_AUTO_INSTALL="0", DNA_PY=str(python), DNA_GO=str(go),
               DNA_WORKER=str(root/".dna"/"worker.py"))
    bridge = temp / "bridge.rs"
    if any(m in catalog for m in modules):
        from .rpc_source import RPC
        suffix=".exe" if os.name=="nt" else ""
        import json
        receipt=json.loads((root/".dna/installed.json").read_text())
        calls=json.loads((root/".dna/calls.json").read_text())
        env["DNA_PROTOCOL"]=str(receipt.get("protocol",2))
        env["DNA_MAPPED_OPS"]=",".join(k for k,v in calls.items() if v.get("mapped"))
        env.update(DNA_RECEIPT=str(root/".dna/installed.json"),DNA_V2_PY=str(root/".dna/dynamic.py"),
                   DNA_V2_GO=str(root/".dna"/("go-worker"+suffix)),
                   DNA_V2_RS=str(root/".dna"/("rust-worker"+suffix)))
        RUST+=RPC
    bridge.write_text(RUST, encoding="utf8")
    link = [rustc, "--edition=2021", str(bridge), "-C", f"opt-level={optimization}", "-o", str(output)]
    if os.name=="nt": link.extend(["-l", "legacy_stdio_definitions"])
    flags = [arg for arg in cmd[1:-2] if arg.startswith("-")]
    if os.getenv("DNA_ASAN") == "1":
        flags.append("-fsanitize=address")
        if os.name == "nt":
            resource = subprocess.check_output([cmd[0], "-print-resource-dir"], text=True).strip()
            lib = Path(resource) / "lib/windows"
            link.extend(["-L", str(lib), "-l", "clang_rt.asan_dynamic-x86_64",
                         "-C", "link-arg=/wholearchive:clang_rt.asan_dynamic_runtime_thunk-x86_64.lib"])
        elif sys.platform == "linux":
            link.extend(["-C", "link-arg=-lasan"])
        else:
            raise BackendError("DNA_ASAN requires Windows x64 or Linux")
    for source in cmd[1:-2]:
        if source.startswith("-"): continue
        obj = Path(source).with_suffix(".o")
        subprocess.run([cmd[0], *flags, "-c", source, "-o", str(obj)], check=True)
        link.extend(["-C", f"link-arg={obj}"])
    subprocess.run(link, check=True, env=env, cwd=temp)


def build(ir, output, optimization=2, project=None):
    output=Path(output).resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='dna-') as directory:
        temp=Path(directory); src=temp/'program.ll'
        clang=shutil.which('clang')
        adapters = re.search(r"^; adapters (.+)$",ir,re.M)
        if adapters:
            if not clang: raise BackendError("polyglot builds require Clang")
            ir=ir.replace("define i32 @main()", "define i32 @dna_entry()")
        sanitize=os.getenv("DNA_ASAN")=="1"
        if sanitize:
            if not clang: raise BackendError("DNA_ASAN requires Clang")
            ir=re.sub(r"^(define [^\n]+\)) \{", r"\1 sanitize_address {", ir, flags=re.M)
        if clang:
            cmd=[clang,f'-O{optimization}',str(src),'-o',str(output)]
            if sanitize and not adapters: cmd.insert(1,"-fsanitize=address")
            if os.name == 'nt':
                # Only the string overload uses a pointer as its second argument.
                ir, count = re.subn(r'call i32 \(ptr, \.\.\.\) @printf\((ptr @\.str\d+(?:_[a-f0-9]*)?, ptr )',
                                    r'call i32 @dna_text(\1', ir)
                if count:
                    ir += '\ndeclare i32 @dna_text(ptr, ptr)\n'
                    runtime = temp/'console.c'
                    runtime.write_text(_WINDOWS_TEXT, encoding='ascii')
                    cmd.insert(2, str(runtime))
            src.write_text(ir,encoding='utf-8')
            # DNA emits target-neutral IR. Clang selecting the host is intentional.
            if 'target triple =' not in ir:
                cmd.insert(1, '-Wno-override-module')
        else:
            obj=temp/'program.o'; linux_object(ir,obj,optimization)
            cc=shutil.which('cc')
            if not cc: raise BackendError('System C linker missing (install GCC or Clang).')
            cmd=[cc,str(obj),'-o',str(output)]
        try:
            if adapters: link_adapters(cmd,temp,output,optimization,project,adapters[1].split())
            else: subprocess.run(cmd,check=True)
        except (OSError,subprocess.CalledProcessError) as exc: raise BackendError(f'Native linker failed: {exc}') from exc
    return output
