@echo off
setlocal
if "%~1"=="" (
  echo Usage: rebuild.cmd path-to-seed.exe [output-directory]
  exit /b 1
)
set "SEED=%~f1"
set "OUT=%~2"
if not defined OUT set "OUT=%~dp0build"
if not exist "%OUT%" mkdir "%OUT%"
if not defined CC set "CC=clang"
"%SEED%" < "%~dp0compiler.dna" > "%OUT%\stage2.c" || exit /b 1
"%CC%" -std=c11 -O2 "%OUT%\stage2.c" -o "%OUT%\stage2.exe" || exit /b 1
"%OUT%\stage2.exe" < "%~dp0compiler.dna" > "%OUT%\stage3.c" || exit /b 1
fc /b "%OUT%\stage2.c" "%OUT%\stage3.c" > nul || exit /b 1
"%CC%" -std=c11 -O2 "%OUT%\stage3.c" -o "%OUT%\stage3.exe" || exit /b 1
"%OUT%\stage3.exe" < "%~dp0compiler.dna" > "%OUT%\stage4.c" || exit /b 1
fc /b "%OUT%\stage3.c" "%OUT%\stage4.c" > nul || exit /b 1
echo DNA bootstrap fixed point: stage2, stage3, stage4 C source identical.
