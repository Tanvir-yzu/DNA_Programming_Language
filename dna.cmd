@echo off
setlocal
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
python -m dna %*
exit /b %ERRORLEVEL%
