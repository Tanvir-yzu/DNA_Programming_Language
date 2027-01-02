import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from . import __version__
from .compiler import Module, program_for, CompileError
from .backend import build, BackendError

def run_program(ir, optimization=2, project=None):
    suffix = '.exe' if os.name == 'nt' else ''
    with tempfile.TemporaryDirectory() as directory:
        exe = build(ir, Path(directory) / ('program' + suffix), optimization, project)
        sys.stdout.flush()
        status = subprocess.run([str(exe)]).returncode
        return status if status >= 0 else 128 - status

def main():
    p=argparse.ArgumentParser(prog='dna',description='DNA experimental native compiler')
    p.add_argument('--version',action='version',version=f'DNA {__version__}')
    sub=p.add_subparsers(dest='command',required=True)
    pkg=sub.add_parser("pkg",help="manage project adapters")
    operations=pkg.add_subparsers(dest="operation",required=True)
    for op in ("init","list","doctor","install","add","remove","update","inspect","bind"):
        descriptions={
            "init":"create a project manifest","list":"show declared packages",
            "doctor":"check tool paths, lock and installed adapters",
            "install":"resolve packages or replay the project lock",
            "add":"declare a package and optional version","remove":"remove a declaration",
            "update":"change a project dependency only","inspect":"discover installed package APIs",
            "bind":"regenerate reviewed bindings from local caches"}
        parser=operations.add_parser(op,help=descriptions[op],description=descriptions[op])
        if op in ("add","remove","update"): parser.add_argument("package")
        if op=="inspect":parser.add_argument("module")
        if op=="bind":
            parser.add_argument("--infer",metavar="python:DISTRIBUTION")
            parser.add_argument("--module")
            parser.add_argument("--function")
            parser.add_argument("--alias")
        if op in ("add","update"):
            source=parser.add_mutually_exclusive_group()
            source.add_argument("--version")
            source.add_argument("--path")
        if op in ("install","bind"):
            parser.add_argument("--allow-build",action="store_true",help="allow reviewed Cargo packages to execute build scripts")
        if op=="install": parser.add_argument("--offline",action="store_true",help="require a matching lock and populated project caches")
    update=sub.add_parser('update',help='check, install or roll back a DNA release')
    action=update.add_mutually_exclusive_group()
    action.add_argument('--check',action='store_true',help='compare versions without installing')
    action.add_argument('--rollback',action='store_true',help='restore the previous local runtime')
    server=sub.add_parser('serve',help='serve a trusted DNA program on localhost')
    server.add_argument('source',type=Path)
    server.add_argument('--port',type=int,default=8000,help='local HTTP port (default 8000)')
    doctor=sub.add_parser('doctor',help='check and run a trusted program if checks pass')
    doctor.add_argument('source',type=Path)
    doctor.add_argument('--strict',action='store_true',help='fail on warnings too')
    doctor.add_argument('--json',action='store_true',help='print JSON without running the program')
    doctor.add_argument('--check-only',action='store_true',help='show diagnostics without running the program')
    for name in ['check','emit-ir','build','run']:
        q=sub.add_parser(name); q.add_argument('source',type=Path)
        if name in ('emit-ir','build'): q.add_argument('-o','--output',type=Path)
        if name in ('build','run','emit-ir'):
            q.add_argument("--no-cache",action="store_true",help="lower all native modules again")
            q.add_argument("--cache-info",action="store_true",help="report native IR cache hits on stderr")
        if name in ('build','run'): q.add_argument('-O',choices=range(4),type=int,default=2)
    if (sys.stderr.isatty() and sys.stdout.isatty() and 'update' not in sys.argv and 'pkg' not in sys.argv
            and '--json' not in sys.argv and '--help' not in sys.argv
            and not os.environ.get('CI') and os.environ.get('DNA_NO_UPDATE_NOTICES') != '1'):
        from .updater import notify
        notify(__version__)
    a=p.parse_args()
    if a.command=="pkg":
        from .packages import command
        try: return command(a)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
            print(f"dna pkg: {exc}",file=sys.stderr)
            return 1
    try:
        if a.command=='update':
            from .updater import update
            return update(__version__, a.check, a.rollback)
        if a.command=='serve':
            from .server import serve
            if not 0 <= a.port <= 65535:
                server.error('port must be between 0 and 65535')
            return serve(a.source,a.port)
        if a.command=='doctor':
            from .doctor import diagnose
            execute = None if a.check_only or a.json else lambda ir: run_program(ir,project=a.source.resolve().parent)
            return diagnose(a.source,strict=a.strict,as_json=a.json,execute=execute)
        entry=a.source.resolve(strict=True)
        funcs,graph=program_for(entry.read_text(encoding="utf-8-sig"),entry.parent,entry)
        cache=None
        if graph and a.command!='check' and not a.no_cache:
            from .module_cache import cache_for
            cache=cache_for(graph,getattr(a,"O",2))
        try:
            ir=Module(funcs).emit(cache=cache)
        finally:
            if cache: cache.prune()
        if getattr(a,"cache_info",False):
            import json
            print(json.dumps({"hits":cache.hits,"misses":cache.misses}) if cache else "cache disabled",file=sys.stderr)
        if getattr(a,"output",None) and graph:
            dest=a.output.resolve()
            if any(dest==unit.path or (dest.exists() and dest.samefile(unit.path)) for unit in graph.units.values()):
                raise BackendError("Output would overwrite source")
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
            built=build(ir,out,a.O,entry.parent)
            # A redirected Windows stream may use a legacy code page.
            message=f'Built {built}'
            try:
                print(message)
            except UnicodeEncodeError:
                print(ascii(message)[1:-1])
            return 0
        return run_program(ir,a.O,a.source.resolve().parent)
    except (CompileError,BackendError,OSError,UnicodeError,RecursionError) as e:
        print(f'{a.source}: {e}',file=sys.stderr); return 1
if __name__=='__main__':
    # python -m dna in a portable tree should follow the same selection as
    # dna.exe. The native frontend imports main() and never re-enters here.
    binary = Path(__file__).resolve().parents[1] / 'bin/dna.exe'
    if os.name == 'nt' and (binary.parent / 'updates/active').is_file() and binary.is_file():
        sys.exit(subprocess.call([binary, '--full', *sys.argv[1:]]))
    sys.exit(main())
