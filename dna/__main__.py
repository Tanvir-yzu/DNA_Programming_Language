import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from . import __version__
from .compiler import compile_source, CompileError
from .backend import build, BackendError

def main():
    p=argparse.ArgumentParser(prog='dna',description='DNA experimental native compiler')
    p.add_argument('--version',action='version',version=f'DNA {__version__}')
    sub=p.add_subparsers(dest='command',required=True)
    for name in ['check','emit-ir','build','run']:
        q=sub.add_parser(name); q.add_argument('source',type=Path)
        if name in ('emit-ir','build'): q.add_argument('-o','--output',type=Path)
        if name in ('build','run'): q.add_argument('-O',choices=range(4),type=int,default=2)
    a=p.parse_args()
    try:
        ir=compile_source(a.source.read_text(encoding='utf-8'))
        if a.command=='check': print('Type check passed'); return 0
        if a.command=='emit-ir':
            if a.output:
                if a.output.resolve()==a.source.resolve(): raise BackendError('Output would overwrite source')
                a.output.write_text(ir,encoding='utf-8')
            else: print(ir,end='')
            return 0
        suffix='.exe' if os.name=='nt' else ''
        if a.command=='build':
            out=a.output or a.source.with_suffix(suffix or '.bin')
            if out.resolve()==a.source.resolve(): raise BackendError('Output would overwrite source')
            print(f'Built {build(ir,out,a.O)}'); return 0
        with tempfile.TemporaryDirectory() as d:
            exe=build(ir,Path(d)/('program'+suffix),a.O)
            r=subprocess.run([str(exe)]).returncode
            return r if r>=0 else 128-r
    except (CompileError,BackendError,OSError,UnicodeError,RecursionError) as e:
        print(f'{a.source}: {e}',file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
