@echo off
chcp 65001 >nul
title A股回测系统

echo.
echo   ╔══════════════════════════════════╗
echo   ║     📈 A股回测系统 一键启动      ║
echo   ╚══════════════════════════════════╝
echo.

REM 1. 检查 Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo   [❌] 未检测到 Python，请先安装 Python 3.10+
    echo       下载地址: https://www.python.org/downloads/
    echo       安装时务必勾选 "Add Python to PATH"
    pause
    exit /b 1
)
echo   [✓] Python 已就绪

REM 2. 跳到脚本所在目录
cd /d "%~dp0backend"

REM 3. 安装依赖（静默）
echo   [ ] 正在检查依赖...
pip install -r requirements.txt -q --disable-pip-version-check 2>nul
echo   [✓] 依赖已就绪

REM 4. 启动服务
echo.
echo   [🚀] 正在启动后端服务...
echo   ─────────────────────────────────
echo.
start "" http://localhost:8765
echo   请在浏览器中访问: http://localhost:8765
echo   按 Ctrl+C 可以停止服务
echo.
python server.py

pause
