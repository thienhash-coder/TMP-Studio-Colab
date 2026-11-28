@echo off
chcp 65001 >nul
title Cai dat TMP Studio Colab
echo ============================================================
echo  TMP Studio Colab - Cai dat 1-click
echo  WSL2 + Ubuntu + uv + google-colab-cli + ffmpeg
echo ============================================================
echo.

:: --- Tự xin quyền Admin nếu chưa có ---
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Dang xin quyen Admin...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

set "TOOL_DIR=%~dp0"
echo Thu muc tool: %TOOL_DIR%
echo.

:: --- Bước 1: bật WSL2, cài Ubuntu nếu chưa có ---
echo [1/3] Kiem tra WSL2 va Ubuntu...
wsl --set-default-version 2
wsl -l -v | findstr /I "Ubuntu" >nul 2>&1
if %errorlevel% neq 0 (
  echo Chua co Ubuntu trong WSL. Dang cai WSL2 + Ubuntu...
  echo (Tai khoang vai tram MB, xong may se can khoi dong lai.)
  wsl --install -d Ubuntu --web-download
  echo.
  echo ============================================================
  echo  Da cai xong WSL2 + Ubuntu.
  echo  MAY CAN KHOI DONG LAI, roi chay lai file Cai-dat-Colab.cmd
  echo  nay mot lan nua de cai tiep phan trong Ubuntu.
  echo ============================================================
  echo.
  choice /C YN /M "Khoi dong lai may ngay bay gio"
  if %errorlevel% equ 1 shutdown /r /t 10
  pause
  exit /b 0
)
echo Da co Ubuntu trong WSL.
wsl -l -v
echo.

:: --- Bước 2: chạy setup-colab.sh trong Ubuntu ---
echo [2/3] Cai dat trong Ubuntu (uv, Python 3.12, google-colab-cli, ffmpeg)...
echo (Lan dau mat vai phut, tuy toc do mang.)
for /f "delims=" %%i in ('wsl wslpath "%TOOL_DIR%setup-colab.sh"') do set "SETUP_WSL=%%i"
echo Duong dan trong WSL: %SETUP_WSL%
wsl -d Ubuntu -- bash "%SETUP_WSL%"
if %errorlevel% neq 0 (
  echo.
  echo [LOI] Cai dat trong Ubuntu that bai. Thu lai file nay,
  echo neu van loi thi mo Ubuntu len chay tay:
  echo   bash "%SETUP_WSL%"
  pause
  exit /b 1
)
echo.

:: --- Bước 3: đăng nhập Google lần đầu ---
echo [3/3] Dang nhap Google cho Colab (chi lam 1 lan duy nhat)...
echo Se mo trinh duyet de Thien dang nhap tai khoan Google dung Colab.
echo Neu trinh duyet khong tu mo, copy duong link hien trong cua so
echo Ubuntu roi dan vao Coc Coc / Chrome tren Windows de dang nhap.
wsl -d Ubuntu -- colab new
echo.
echo Dang tat phien vua mo (chi de lay token dang nhap, khong can giu may)...
wsl -d Ubuntu -- colab stop >nul 2>&1
echo.
echo ============================================================
echo  XONG. Tu gio Thien chi can:
echo   - Keo video tha vao Chay-Phien-Am-Colab.bat, hoac bam dup
echo     file do roi chon video.
echo   - Chon 1 = large-v3-turbo (nhanh), 2 = large-v3 (chinh xac hon).
echo  Ket qua segments.json / words.json / transcript.srt se nam
echo  trong thu muc <ten-video>_colab canh file video goc.
echo ============================================================
pause
