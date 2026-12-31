"""Native LLVM backend. Prefer clang; Linux x86-64 fallback uses LLVM C API."""
import ctypes as C
import ctypes.util
import os
import re
from pathlib import Path
import platform
import shutil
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

def build(ir, output, optimization=2):
    output=Path(output).resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='dna-') as directory:
        temp=Path(directory); src=temp/'program.ll'
        clang=shutil.which('clang')
        if clang:
            cmd=[clang,f'-O{optimization}',str(src),'-o',str(output)]
            if os.name == 'nt':
                # Only the string overload uses a pointer as its second argument.
                ir, count = re.subn(r'call i32 \(ptr, \.\.\.\) @printf\((ptr @\.str\d+, ptr )',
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
        try: subprocess.run(cmd,check=True)
        except (OSError,subprocess.CalledProcessError) as exc: raise BackendError(f'Native linker failed: {exc}') from exc
    return output
