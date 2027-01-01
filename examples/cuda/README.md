# CUDA transfer test

This optional project requires a compatible NVIDIA GPU and driver. The lock selects Windows x64 CPython 3.12 wheels for CuPy and CUDA 12 libraries. Allow several GB. From the repository root run

~~~powershell
$env:PYTHONPATH="$PWD"
$env:DNA_AUDIT="1"
cd examples/cuda
py -3.12 -m dna pkg install
py -3.12 -m dna run main.dna
~~~

The program queries the driver, uploads three integers into an opaque CuPy object, adds it to itself on the device and calls get for a synchronized host copy. It checks all three values and prints 60. CPU fallback is deliberately absent. GPU memory stays in the Python worker. This check covers CuPy only.
