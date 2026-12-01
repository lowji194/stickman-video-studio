#!/bin/bash
# Mở app Video vẽ tay trên Ubuntu/Linux: lần đầu tự cài môi trường Python, sau đó mở trình duyệt.
# Chạy:  bash mo-app-ubuntu.sh
cd "$(dirname "$0")" || exit 1

PY="$(command -v python3)"
if [ -z "$PY" ]; then
  echo "Chưa có Python 3. Cài bằng lệnh:  sudo apt install python3 python3-venv"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Đang chuẩn bị lần đầu, mất khoảng 1-2 phút..."
  if ! "$PY" -m venv .venv; then
    rm -rf .venv
    echo "Thiếu gói venv của Python. Cài bằng lệnh:  sudo apt install python3-venv  rồi chạy lại."
    exit 1
  fi
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "Đang cài thư viện..."
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || exit 1
  cp requirements.txt .venv/installed.txt
fi

export PYTHONIOENCODING=utf-8
echo "Đang mở Video vẽ tay. Giữ cửa sổ Terminal này mở trong lúc dùng app; nhấn Ctrl+C để tắt app."
exec .venv/bin/python backend/server.py
