# 🧬 DNA Programming Language — Setup Guide

**Version:** 0.6.0 (Native CLI)<br>
**Platform:** Windows x64 (CMD / PowerShell), Linux x64  
**Scientific examples** — For the 0.6.0 lab, use Windows x64 CPython 3.12, Clang, Go 1.24+, Cargo, rustc and a working native linker. Follow examples/lab/README.md in the checkout or extracted ZIP. Use the LLVM frontend with the --full switch for native dense array examples. GPU installation is separate under examples/cuda. The installer does not bundle those dependencies.

**Source file extension:** `.dna`

DNA is an experimental native programming language. The native CLI uses the DNA-written bootstrap compiler through a C/Clang backend; the fuller LLVM-based compiler and Python-style syntax are available separately.

## Windows installer

1. For an unpublished development build, use the local artifacts in `dist/hardening-060`. For a published version, match the filenames to the release tag. Download `DNA-Setup-0.6.0-windows-x64.exe` and `SHA256SUMS.txt` from the same [latest release](https://github.com/Tanvir-yzu/DNA_Programming_Language/releases/latest). These builds are unsigned. Check the matching filename and hash with `Get-FileHash .\DNA-Setup-0.6.0-windows-x64.exe -Algorithm SHA256`.
2. Run Setup as your Windows user. It checks 64-bit Python 3.10+, Clang 17+ targeting Windows x64 MSVC, the C++ tools and Windows SDK headers and libraries. A compile and link check must pass.
3. For automatic setup, keep the dependency task selected only if you agree to the applicable vendor terms. WinGet must be available through Microsoft App Installer. The downloads may require several GB, UAC approval and a restart. If installation stops, follow the message and retry. For offline setup install the tools manually first and clear the download task.
4. Select PATH registration for the full `dna.cmd` launcher. Optional tasks register a non-executing .dna editor association and install the bundled syntax extension into VS Code. If VS Code is missing, use **Install from VSIX** later with the installed `dna-language.vsix`.
5. Open a new PowerShell window and try the following commands from your project folder.

```powershell
dna --version
'print("Hello, DNA!")' | Set-Content hello.dna -Encoding ascii -NoClobber
dna doctor hello.dna --check-only
dna run hello.dna
dna build hello.dna -o hello.exe
dna serve hello.dna
```

Stop the server with Ctrl+C. Setup defaults to `%LOCALAPPDATA%\Programs\DNA`. The restricted native CLI is in `bin`. Rerun Setup to refresh tool locations after moving Python or LLVM. Uninstall via Windows Installed apps. User projects, sample files, separately installed tools and the VS Code extension remain.

The installer downloads third-party tools through their package managers. It does not redistribute Python, LLVM, MSVC or the Windows SDK. Silent installs only check prerequisites unless explicitly authorized with `/AUTODEPS=1` and the dependencies task selected.

## Update and recovery

If your CLI does not recognize the update command, run the latest Windows Setup once or extract a fresh ZIP into a separate folder.

| Command | Behavior |
| --- | --- |
| `dna update --check` | Checks GitHub for a newer numbered release on any platform without installing it. |
| `dna update` | On Windows x64, asks before downloading the portable package. Type `y` or `yes` to proceed. |
| `dna update --rollback` | Asks before restoring the previous local runtime without a network connection. |

The updater verifies the size and SHA-256 against GitHub release metadata and `SHA256SUMS.txt`. This is an integrity check. It does not verify a Windows publisher certificate. The launcher switches only after the new native and Python CLIs both report the expected version. If staging fails, the previous CLI stays active.

The Windows CLI stores runtime copies under `bin\updates` beside the original launcher. It leaves projects, examples, dependencies, PATH, the VS Code extension and the Windows installer version unchanged. Use `dna --version` for the active version. Running Setup again resets the selection. Old runtime folders may remain after uninstall. Use the original launcher for rollback, even if the active executable is missing.

The full CLI checks GitHub in the background at most once a day in an interactive terminal. A later invocation displays the cached notice on stderr. To disable background checks and notices, set `$env:DNA_NO_UPDATE_NOTICES = '1'` in PowerShell or `set DNA_NO_UPDATE_NOTICES=1` in CMD. Manual checks still work.

## 1. Windows requirements

- LLVM/Clang 17 or newer, installed for the correct CPU architecture.
- Visual Studio C++ Build Tools and Windows SDK (native linker and runtime libraries).
- The extracted DNA v0.6.0 source project.

The following Windows environment has been tested by the project owner: Clang **23.1.7**, target **x86_64-pc-windows-msvc**, Windows SDK **10.0.26100.0**, MSVC Build Tools **14.51.36231**.

Native builds, runs and C syntax checks work without Python. Install Python 3.10+ for `dna serve`, `dna doctor`, the LLVM frontend and the automated test suite.

## 2. Windows CMD setup (verified)

Open Command Prompt, then navigate to your extracted project. This example uses the project owner's actual installation folder; adjust it if your folder is different.

```bat
cd /d "D:\Programming\DNA_Programming"
set "PATH=C:\Program Files\LLVM\bin;%PATH%"
clang --version
native\build-native.cmd
.\bin\dna.exe --version
.\bin\dna.exe run main.dna
```

Expected output:

```text
DNA 0.6.0 (native bootstrap CLI)
total 30
```

The build produces `bin\dna.exe`. The current Windows build may show seven CRT deprecation warnings. These were observed during the successful build, not compilation errors.

### Use the short `dna` command

In the same CMD session:

```bat
doskey dna=.\bin\dna.exe $*
dna run main.dna
```

This DOSKEY alias works while the current directory is the DNA project root and the session is open. It does not configure future terminals.

To make the native CLI available in new terminals, open **Edit environment variables for your account**, edit the user `Path`, and add these directories without removing existing entries:

```text
C:\Program Files\LLVM\bin
D:\Programming\DNA_Programming\bin
```

Open a new terminal and run `where dna` and `dna --version`. In the project root, CMD may still select the legacy `dna.cmd` Python launcher before PATH. Use the explicit `.\bin\dna.exe` command or the DOSKEY alias. If you prefer, rename the legacy launcher to `dna-python.cmd` yourself so the native EXE can be found through PATH. The full frontend remains accessible with `python -m dna`.

## 3. Windows PowerShell alternative

Do not paste PowerShell syntax into CMD.

```powershell
Set-Location 'D:\Programming\DNA_Programming'
$env:Path = "C:\Program Files\LLVM\bin;$env:Path"
clang --version
.\native\build-native.cmd
$env:Path = "$PWD\bin;$env:Path"
Get-Command dna
dna --version
dna run main.dna
```

If `Get-Command dna` selects the wrong launcher, explicitly run `.\bin\dna.exe run main.dna`.

## 4. Write your first DNA program

Create `main.dna` in the project root:

```text
fn main() -> Int {
    var x = 20;
    var y = 30;
    print(x + y);
    return 0;
}
```

Run it with the native compiler:

```bat
dna run main.dna
```

Output: `50`.

## 5. Native CLI reference

| Command | Purpose |
|---|---|
| `dna --version` | Display native compiler version |
| `dna run main.dna` | Compile and run |
| `dna build main.dna -O3 -o main.exe` | Build Windows executable |
| `dna check main.dna` | Translate and perform a C syntax check |
| `dna doctor main.dna` | Check trusted code, then run it with the LLVM frontend if checks pass |
| `dna doctor main.dna --check-only` | Diagnose source locations, types and ownership without running the program |
| `dna serve server.dna --port 8000` | Start the [local web server](README.md#local-web-server) with Python and LLVM |
| `dna emit-c main.dna -o main.c` | Export generated C |
| `dna --help` | Show available commands |

Run the generated executable in CMD with `main.exe`, or in PowerShell with `.\main.exe`.

- `-O0`: no optimization
- `-O1`: basic optimization
- `-O2`: balanced optimization (default)
- `-O3`: aggressive optimization (not always faster)
- `-o`: output filename

The native driver intentionally refuses to overwrite an existing output file. Use a new output name, or remove your old generated executable before rebuilding.

## 6. Full LLVM frontend (modern syntax)

The current native bootstrap supports a restricted **brace-syntax subset** only. To use the fuller LLVM frontend, including modern indentation syntax and implemented ownership checks, install Python 3.10+ and use:

```bat
python --version
python -m dna --version
python -m dna run examples\modern.dna
python -m dna run examples\ownership.dna
python -m dna build examples\modern.dna -O 3 -o modern.exe
```

Modern DNA syntax:

```text
def main() -> int:
    x = 20
    y = 30
    print(x + y)
    return 0
```

The compiler runs with Python, but its generated native executable does not need Python or a language garbage collector.

## 7. Self-hosting bootstrap

The bootstrap compiler itself is written in `bootstrap\compiler.dna`. A generated C seed allows it to be rebuilt without Python.

In CMD:

```bat
clang -std=c11 -O2 bootstrap\seed.c -o dna-seed.exe
bootstrap\rebuild.cmd dna-seed.exe
```

The rebuild script compares generated C output across successive compiler generations. The Linux proof-of-concept generated byte-identical C output. This is a true restricted source-to-C self-hosted subset, not yet a full self-hosting implementation of the modern LLVM frontend.

## 8. Troubleshooting

| Error or symptom | Fix |
|---|---|
| `'clang' is not recognized` | In CMD, run `set "PATH=C:\Program Files\LLVM\bin;%PATH%"`, then `where clang` and `clang --version`. |
| `The filename, directory name, or volume label syntax is incorrect` after `$env:Path` | PowerShell syntax was used in CMD. Follow the CMD section instead. |
| `DNA 0.6.0` without `(native bootstrap CLI)` | You are running the legacy Python launcher. Use `.\bin\dna.exe --version`. |
| `Clang is required on this platform` | Clang is not available in PATH or the legacy compiler is running. Check Clang and the selected DNA command. |
| `7 warnings generated` | The observed warnings concerned deprecated Windows CRT APIs; check that the build actually produced `bin\dna.exe`. |
| Build cannot link Windows libraries | Check MSVC C++ Build Tools and Windows SDK installation. Try a configured Developer Command Prompt and verify Clang's target. |
| Output file already exists | Choose another output name or remove the old generated build yourself. |
| Native compiler rejects modern indentation or ownership code | Use `python -m dna run <file.dna>`; the native bootstrap subset does not support these yet. |

## 9. Linux native setup

From the project root:

```sh
sh native/build-native.sh
export PATH="$PWD/bin:$PATH"
dna --version
dna run main.dna
```

A C compiler (`cc` by default, configurable via `DNA_CC`) is required. Linux x64 has been verified; the macOS and full Windows regression suite have not been independently completed.

## 10. Run tests and project status

```bat
python -m unittest discover -s tests -v
```

- **54/54 automated tests passed on Linux** for the original Linux test run.
- The project owner's Windows CMD transcript verified the native CLI build and `main.dna` output **50**.
- Native CLI checks are limited to bootstrap translation and C syntax, not comprehensive static DNA verification.
- Full self-hosting, complete memory-safety proof and general-purpose standard library remain development goals.

Only compile and run trusted source code. The native bootstrap is experimental, not a sandbox or production-grade verified compiler.

## Optional typed adapters

Use a source checkout of this branch. Existing standalone projects need no manifest or new tools. For the demo, use 64-bit CPython with venv and pip (3.11+ with matching binary wheels), Clang and its native linker, stable rustc (1.79+), and Go 1.21+. The package commands and worker installs are separate from Setup and runtime updates. Allow disk space for both the wheel cache and unpacked packages.

From the repository root in PowerShell, with Clang on PATH, run the following. The checked-in demo lock targets Windows x64 CPython 3.14. For a different target, first copy the demo sources and manifest to a fresh directory without the Windows lock. Keep each target's lock with the corresponding cache.

```powershell
$env:PYTHONPATH = "$PWD"
Set-Location examples/polyglot
python -m dna pkg install
python -m dna pkg doctor
python -m dna check main.dna
python -m dna doctor tensor.dna --check-only
python -m dna run main.dna -O0
python -m dna build tensor.dna -O2 -o tensor.exe
.\tensor.exe
python -m dna pkg install --offline
```

On Linux or macOS, from the checkout root, use a fresh directory for the target lock.

```sh
export PYTHONPATH="$PWD"
demo=$(mktemp -d)
cp examples/polyglot/*.dna examples/polyglot/dna.toml "$demo/"
cd "$demo"
python3 -m dna pkg install
python3 -m dna run main.dna
python3 -m dna run tensor.dna
```

For a new project, use these commands in the directory containing the DNA files. Use the rebuilt native launcher or replace `dna` with `python -m dna` and set PYTHONPATH to the checkout. Skip torch for a scalar-only project.

```sh
dna pkg init
dna pkg add python:numpy
dna pkg add go:math
dna pkg add rust:checked
dna pkg add python:torch
dna pkg list
dna pkg install
dna pkg doctor
```

These four built-in adapters also work without a binding manifest. For additional packages see [universal projects](#universal-package-projects). `dna pkg remove python:torch` edits the manifest. `dna pkg update python:numpy` selects the registry pin, which may already be current. Both require another explicit install to apply a changed manifest. `dna update` continues to manage the DNA runtime alone. The manifest writer owns the entire [packages] table and rewrites comments. Archive existing locks before intentionally switching targets or adapter revisions. Review the new dependency graph and hashes before sharing a lock.

Keep `dna.toml` and `dna.lock` in version control. The local `.dna/` holds generated workers, the Go module, a venv, a binding inventory and cached wheels. A clean offline install requires the lock, matching tools and `.dna/cache/`. To prune old packages, install into a fresh environment with the cache and lock. Rebuild executables after relocating a project because worker paths are absolute.

## Universal package projects

Use the full frontend from this checkout. The sample needs a 64-bit Python 3.11+ with compatible wheels, pip, venv, LLVM Clang, a native linker, Go 1.24+ with gofmt, and recent stable Rust with Cargo. Windows requires the MSVC build tools and SDK. The lock in `examples/universal` was produced on Windows x64 CPython 3.14. For a different target make a new copy of the demo without `.dna/` and `dna.lock`, and review the newly resolved lock. No toolchain or third-party wheels are included in the installer.

Run the following PowerShell commands from the checkout. The install step can fetch substantial dependencies. Review [the manifest](examples/universal/dna.toml), [bindings](examples/universal/dna.bindings.json), [local crate](examples/universal/stats/src/lib.rs) and [security notes](docs/universal.md#trust-and-failure-model) first. Use `--allow-build` only if you trust Cargo dependencies and their build scripts.

```powershell
$env:PYTHONPATH = "$PWD"
$env:Path = "C:\Program Files\LLVM\bin;$env:Path"
Set-Location examples/universal
python -m dna pkg install --allow-build
python -m dna pkg doctor
python -m dna check main.dna
python -m dna doctor main.dna --check-only
python -m dna run main.dna
python -m dna run extended.dna
python -m dna run collections.dna
python -m dna build main.dna -O2 -o demo.exe
.\demo.exe
```

On Linux or macOS with the same prerequisites, start at the checkout root and use a separate target directory.

```sh
export PYTHONPATH="$PWD"
demo=$(mktemp -d)
cp -R examples/universal/stats examples/universal/*.dna examples/universal/dna.toml examples/universal/dna.bindings.json "$demo/"
cd "$demo"
python3 -m dna pkg install --allow-build
python3 -m dna pkg doctor
python3 -m dna run main.dna
```

A previously installed project can run immediately. After editing only the bindings, use `python -m dna pkg bind --allow-build`. For locked offline replay, keep `dna.toml`, `dna.lock`, `dna.bindings.json`, any local crates and the project caches. Run `python -m dna pkg install --offline --allow-build`. See [the replay script](.github/scripts/offline_replay.py) for exact cache paths and [the verification report](docs/universal-verification.md) for tested versions and limitations.
