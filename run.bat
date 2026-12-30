@echo off
rem Installs the libraries when needed, then starts Air Strings.
setlocal
set "VENV=%LOCALAPPDATA%\airstrings\venv"
fc /b "%~dp0requirements.txt" "%VENV%\installed.txt" >nul 2>&1
if not errorlevel 1 goto start

set "PYTHON=py -3"
py -3 --version >nul 2>&1 || set "PYTHON=python"
%PYTHON% --version >nul 2>&1 || (
  echo Python was not found. Install it from https://www.python.org/downloads/ and run this file again.
  goto failed
)
%PYTHON% -m venv "%VENV%" || goto failed
"%VENV%\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt" || goto failed
copy /y "%~dp0requirements.txt" "%VENV%\installed.txt" >nul

:start
"%VENV%\Scripts\python.exe" "%~dp0airstrings.py" %* || goto failed
exit /b 0

:failed
rem Keep the window open when started by double-click, so the message can be read.
if not defined CI pause
exit /b 1
