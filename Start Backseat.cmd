@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\backseat.exe" (
  echo Run the Windows setup in README.md first.
  pause
  exit /b 1
)
if exist ".venv\Lib\site-packages\ffmpeg\binaries\bin\ffmpeg.exe" set "PATH=%CD%\.venv\Lib\site-packages\ffmpeg\binaries\bin;%PATH%"
start "" "%CD%\.venv\Scripts\backseat.exe"
