@echo off
chcp 65001 >nul
title 构建 A股回测系统 EXE

echo.
echo   ╔══════════════════════════════════╗
echo   ║     📦 打包 A股回测系统 EXE      ║
echo   ╚══════════════════════════════════╝
echo.

cd /d "%~dp0backend"

echo   [1/2] 安装 PyInstaller...
pip install pyinstaller -q --disable-pip-version-check 2>nul

echo   [2/2] 开始打包（预计 2-5 分钟）...
echo.
pyinstaller build_exe.spec --clean --noconfirm

echo.
echo   ✅ 打包完成！
echo   EXE 位置: backend\dist\A股回测系统.exe
echo.
pause
