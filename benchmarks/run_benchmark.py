"""Reproducible, small native optimization-level benchmark."""
import json, os, platform, statistics, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    report={"scope":"Single deterministic integer workload; not a comparison with Blood or Rattle.","platform":platform.platform(),"python":platform.python_version(),"results":[]}
    with tempfile.TemporaryDirectory() as d:
        for level in (0,3):
            exe=Path(d)/("bench"+(".exe" if os.name=="nt" else ""))
            start=time.perf_counter()
            subprocess.run([sys.executable,"-m","dna","build",str(ROOT/"benchmarks/integer_loop.dna"),"-O",str(level),"-o",str(exe)],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
            build_seconds=time.perf_counter()-start
            samples=[]; output=[]
            for _ in range(4):
                start=time.perf_counter()
                r=subprocess.run([str(exe)],check=True,capture_output=True,text=True,timeout=60)
                elapsed=time.perf_counter()-start
                samples.append(elapsed); output.append(r.stdout.strip())
            assert len(set(output))==1
            report["results"].append({"optimization":level,"compile_wall_seconds":round(build_seconds,6),"run_seconds":[round(x,6) for x in samples[1:]],"median_run_seconds":round(statistics.median(samples[1:]),6),"checksum":output[-1],"binary_bytes":exe.stat().st_size})
    assert report["results"][0]["checksum"]==report["results"][1]["checksum"]
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
