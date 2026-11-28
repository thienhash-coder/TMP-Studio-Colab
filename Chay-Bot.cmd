@echo off
rem Chay bot Telegram tu dong cap key TMP Studio Colab. Bot chay cho toi khi ban tat cua so nay.
chcp 65001 >nul
title Telegram Key Bot - TMP Studio Colab
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chua co .venv. Hay chay "Cai dat TMP Studio Colab.cmd" truoc roi chay lai file nay.
  pause
  exit /b 1
)
if not exist "Telegram-Key-Bot.py" (
  echo Khong thay Telegram-Key-Bot.py trong thu muc nay.
  pause
  exit /b 1
)
.venv\Scripts\python.exe Telegram-Key-Bot.py
echo.
echo Bot da dung.
pause
