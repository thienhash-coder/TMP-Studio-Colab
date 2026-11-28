@echo off
rem Mo TMP Studio Colab nhu mot phan mem rieng. Muon xem nhat ky tren dong lenh: tmp-studio-colab-cli.cmd ui
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" -m tmp_studio ui --app %*
) else (
  ".venv\Scripts\python.exe" -m tmp_studio ui %*
  if errorlevel 1 pause
)
