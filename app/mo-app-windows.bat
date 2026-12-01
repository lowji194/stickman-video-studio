@echo off
rem Mở app Video vẽ tay trên Windows: lần đầu tự cài môi trường Python, sau đó mở trình duyệt.
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Chưa có Python. Cài Python 3.10 trở lên tại https://www.python.org/downloads/ rồi mở lại file này.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Đang chuẩn bị lần đầu, mất khoảng 1-2 phút...
  %PY% -m venv .venv || goto fail
)
fc /b requirements.txt .venv\installed.txt >nul 2>nul
if errorlevel 1 (
  echo Đang cài thư viện...
  ".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto fail
  copy /y requirements.txt .venv\installed.txt >nul
)

set PYTHONIOENCODING=utf-8
echo Đang mở Video vẽ tay. Giữ cửa sổ này mở trong lúc dùng app; đóng cửa sổ để tắt app.
".venv\Scripts\python.exe" backend\server.py
if errorlevel 1 goto fail
exit /b 0

:fail
echo.
echo Không mở được app. Xem thông báo lỗi ở trên.
pause
exit /b 1
