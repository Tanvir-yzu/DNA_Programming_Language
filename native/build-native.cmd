@echo off
setlocal
set "ROOT=%~dp0.."
if not defined DNA_CC set "DNA_CC=clang"
if not exist "%ROOT%\bin" mkdir "%ROOT%\bin" || exit /b 1
"%DNA_CC%" -std=c11 -O2 -Dmain=dna_translate_main -c "%ROOT%\bootstrap\seed.c" -o "%ROOT%\bin\dna-seed.obj" || exit /b 1
"%DNA_CC%" -std=c11 -O2 "%ROOT%\native\driver.c" "%ROOT%\bin\dna-seed.obj" -o "%ROOT%\bin\dna.exe" || exit /b 1
del "%ROOT%\bin\dna-seed.obj"
"%ROOT%\bin\dna.exe" --version
