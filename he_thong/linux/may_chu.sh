#!/bin/bash
# Chạy máy chủ nền. Gọi lại khi đang chạy rồi thì thoát ngay.
export MA="$(cd "$(dirname "$0")" && pwd)" W="${GIONG_W:-/root/giong}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HUB_DISABLE_PROGRESS_BARS=1 HF_HUB_OFFLINE=1
L="$W/may_chu.txt"; [ -f "$L" ] && [ "$(stat -c%s "$L")" -gt 2000000 ] && mv -f "$L" "$W/may_chu_cu.txt"
cd "$W" && source venv/bin/activate && exec python -W ignore "$MA/may_chu.py" >> "$L" 2>&1
