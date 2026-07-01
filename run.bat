@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo   Khoi dong ViralClip Cutter - AI Video Generator
echo ===================================================

cd /d "%~dp0"

:: Kiem tra Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python chua duoc cai dat hoac chua duoc them vao PATH!
    echo Vui long cai dat Python 3.10 tro len.
    pause
    exit /b 1
)

:: Tao moi truong ao neu chua co
if not exist "venv" (
    echo [INFO] Dang tao moi truong ao Python venv...
    python -m venv venv
    if !errorlevel! neq 0 (
        echo [ERROR] Khong the tao venv!
        pause
        exit /b 1
    )
    echo [INFO] Tao venv thanh cong.
)

:: Kich hoat moi truong ao
echo [INFO] Dang kich hoat moi truong ao...
call venv\Scripts\activate

:: Cai dat dependencies
echo [INFO] Dang kiem tra va cai dat cac thu vien can thiet...
python -m pip install --upgrade pip
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Cai dat thu vien that bai!
    pause
    exit /b 1
)

:: Kiem tra FFmpeg
ffmpeg -version >nul 2>&1
if %errorlevel% neq 0 (
    echo [WARNING] FFmpeg chua duoc cai dat hoac chua duoc them vao PATH!
    echo Cong cu cat video va ghi phu de can co FFmpeg de hoat dong.
    echo Vui long cai dat va dam bao command 'ffmpeg' co the chay duoc.
)

:: Khoi chay FastAPI backend
echo [INFO] Dang khoi dong Web Server (FastAPI)...
echo Vui long truy cap: http://localhost:8000
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

pause
