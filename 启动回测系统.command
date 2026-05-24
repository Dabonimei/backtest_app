#!/bin/bash
cd "$(dirname "$0")/backend"

echo "========================================="
echo "  A股回测系统"
echo "========================================="

# 检查 Python
if ! command -v python3 &> /dev/null; then
    echo "[X] 未检测到 Python3，请先安装"
    echo "    https://www.python.org/downloads/"
    read -p "按回车退出..."
    exit 1
fi

echo "[OK] Python 已就绪"

# 安装依赖
echo "[-] 检查依赖..."
pip3 install -r requirements.txt -q 2>/dev/null

# 启动
echo "[OK] 正在启动..."
open http://localhost:8765 2>/dev/null || true
python3 server.py
