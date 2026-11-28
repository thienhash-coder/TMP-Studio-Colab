@echo off
chcp 65001 >nul
title TMP Studio Colab - Phien am 1-click tren GPU T4
echo ============================================================
echo  TMP Studio Colab - Phien am 1-click tren GPU T4
echo ============================================================
echo.
set "TOOL_DIR=%~dp0"

:: --- Lấy file video: kéo-thả vào file này (%1), hoặc bấm đúp thì chọn file ---
set "VIDEO=%~1"
if "%VIDEO%"=="" (
  echo Chua chon video. Dang mo cua so chon file...
  for /f "delims=" %%i in ('powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.OpenFileDialog; $d.Filter = 'Video|*.mp4;*.mov;*.mkv;*.avi;*.webm;*.mp3;*.wav;*.m4a|Tat ca|*.*'; $d.Title = 'Chon video can phien am tren Colab'; if ($d.ShowDialog() -eq 'OK') { $d.FileName }"') do set "VIDEO=%%i"
)
if "%VIDEO%"=="" (
  echo [LOI] Chua chon file video nao.
  pause
  exit /b 1
)
if not exist "%VIDEO%" (
  echo [LOI] Khong tim thay file: %VIDEO%
  pause
  exit /b 1
)
echo Video: %VIDEO%
echo.

:: --- Chọn model ---
echo Chon model Whisper:
echo   1 = large-v3-turbo (mac dinh, nhanh, du dung cho hau het video)
echo   2 = large-v3 (chinh xac hon, cham hon, tai 3 GB lan dau)
choice /C 12 /N /M "Nhap 1 hoac 2 (mac dinh 1 sau 10 giay): " /T 10 /D 1
if %errorlevel% equ 2 set "MODEL=large-v3" else set "MODEL=large-v3-turbo"
echo Model: %MODEL%
echo.

:: --- Chọn GPU (mặc định T4, Enter là dùng T4) ---
set "GPU=T4"
set /p GPU="GPU Colab (Enter = T4, hoac go L4 / A100): "
if "%GPU%"=="" set "GPU=T4"
echo GPU: %GPU%
echo.

:: --- Đổi đường dẫn Windows sang WSL, rồi gọi script trong Ubuntu ---
echo Dang chuyen sang WSL2 de chay...
for /f "delims=" %%i in ('wsl wslpath "%VIDEO%"') do set "VIDEO_WSL=%%i"
for /f "delims=" %%i in ('wsl wslpath "%TOOL_DIR%phien-am-colab.sh"') do set "RUN_WSL=%%i"
echo Video trong WSL: %VIDEO_WSL%
echo.
wsl -d Ubuntu -- bash "%RUN_WSL%" "%VIDEO_WSL%" "%MODEL%" "%GPU%"
set "RC=%errorlevel%"
echo.
if %RC% neq 0 (
  echo [LOI] Phien am that bai (ma %RC%). Xem dong loi phia tren:
  echo  - Het phien / khong co GPU T4: doi chut roi chay lai.
  echo  - Chua dang nhap Google: mo Ubuntu, chay "colab new" roi dang nhap.
  echo  - Mang yeu / file video lon: thu video ngan truoc.
) else (
  echo [XONG] Da phien am xong. Ket qua nam trong thu muc
  echo        ^<ten-video^>_colab canh file video goc.
)
pause
