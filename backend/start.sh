#!/usr/bin/env bash
# Ubuntu 启动后端服务
set -e
cd "$(dirname "$0")"
python3 -m venv .venv 2>/dev/null || true
source .venv/bin/activate
pip install -q -r requirements.txt
echo "启动文档字典 API: http://0.0.0.0:8000  (文档 /docs)"
exec uvicorn app:app --host 0.0.0.0 --port 8000
