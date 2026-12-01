#!/bin/bash
# Mở app Video vẽ tay trên macOS: lần đầu tự cài môi trường Python, sau đó mở trình duyệt.
cd "$(dirname "$0")" || exit 1

PY="$(command -v python3)"
if [ -z "$PY" ]; then
  echo "Chưa có Python 3. Cài Python 3.10 trở lên tại https://www.python.org/downloads/ rồi mở lại file này."
  read -r -p "Nhấn Enter để đóng."
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Đang chuẩn bị lần đầu, mất khoảng 1-2 phút..."
  "$PY" -m venv .venv || exit 1
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "Đang cài thư viện..."
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || { read -r -p "Cài thất bại. Nhấn Enter để đóng."; exit 1; }
  cp requirements.txt .venv/installed.txt
fi

export PYTHONIOENCODING=utf-8
echo "Đang mở Video vẽ tay. Giữ cửa sổ Terminal này mở trong lúc dùng app; đóng cửa sổ để tắt app."
exec .venv/bin/python backend/server.py
