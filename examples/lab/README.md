# CPU lab

All demos share the project containing main.dna, dna.toml, dna.bindings.json, the Windows x64 CPython 3.12 lock and the reviewed stats crate. Use a clean checkout with Clang, Go 1.24+, rustc, Cargo and a native linker on PATH. The ML wheels need several GB. From the repository root in PowerShell run

~~~powershell
$env:PYTHONPATH="$PWD"
$env:DNA_TIMEOUT_MS="90000"
$env:DNA_AUDIT="1"
cd examples/lab
py -3.12 -m dna pkg install --allow-build
py -3.12 -m dna pkg doctor
py -3.12 -m dna run main.dna
py -3.12 verify.py
py -3.12 guards.py
~~~

The build flag authorizes third-party Rust build scripts. On a different target, save the supplied lock outside the project before resolving a new one. Use pkg install --offline --allow-build only after populating the caches. If you change the catalog, use pkg bind --allow-build. After reviewing a local crate change, run pkg update rust:lab_stats and install again.

| Demo | Source | Expected stdout |
|---|---|---|
| A | science.dna | {"total":60} from NumPy, Pandas, Go Sum and Rust |
| B | training.dna | 1 then {"accuracy":1.0,"positives":2} |
| C | inference.dna | 16 from a PyTorch linear layer and ReLU followed by TensorFlow matrix multiplication and ReLU |
| D | vision.dna | 3 for the restored image width after OpenCV and NumPy flips |
| E | main.dna | 1 2 then {"total":42} from SciPy factorial, Go lo and a new Rust crate |
| F | stress.dna | 3000 with live=0 workers=0 on stderr |
| Bulk | bulk.dna | 42 then -42 |
| Failure | timeout.dna, panic.dna | exit 70, zero live owners and workers |

The four deterministic training samples measure training accuracy only. The inference weights are explicit, untrained diagonal matrices. Images are generated in memory. verify.py checks stdout, failure codes and audit reports. Set DNA_MAP=1 to opt into the mapped input experiment. The CUDA demo is separate. Install it before running verify.py --cuda.
