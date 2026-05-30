#!/bin/bash
cd "$(dirname "$0")/backend"

echo "=============================="
echo "  A股回测系统"
echo "=============================="

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "[X] 未检测到 Python3，请先安装"
    echo "    下载: https://www.python.org/downloads/"
    read -p "按回车退出..."
    exit 1
fi

echo "[OK] Python3 已就绪"
echo "[-] 安装依赖..."
pip3 install -r requirements.txt -q 2>/dev/null

echo "[OK] 依赖已就绪"
echo "[*] 启动服务..."

# Auto-open browser
sleep 2 && open http://localhost:8765 2>/dev/null &

python3 server.py
