#!/bin/bash
# Linux/macOS 一键启动脚本
cd "$(dirname "$0")/backend"

echo "=============================="
echo "  A股回测系统"
echo "=============================="

# Check Python
PYTHON=""
if command -v python3 &> /dev/null; then
    PYTHON="python3"
elif command -v python &> /dev/null; then
    PYTHON="python"
else
    echo "[X] 未检测到 Python，请先安装 Python 3.10+"
    echo "    下载: https://www.python.org/downloads/"
    exit 1
fi

echo "[OK] $PYTHON 已就绪"
echo "[-] 检查依赖..."
$PYTHON -c "import fastapi" 2>/dev/null || {
    echo "[-] 正在安装依赖..."
    $PYTHON -m pip install -r requirements.txt -q
}
echo "[OK] 依赖已就绪"

echo "[*] 启动服务..."
echo "    浏览器访问: http://localhost:8765"

# Auto-open browser after 2s
(sleep 2 && open http://localhost:8765 2>/dev/null || xdg-open http://localhost:8765 2>/dev/null) &

$PYTHON server.py
