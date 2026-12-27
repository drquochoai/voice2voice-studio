#!/bin/bash
# SUA_LOI.bat gọi: in TOT nếu bản cài đủ, không thì in lý do. "card": in thông tin card đồ họa.
export MA="$(cd "$(dirname "$0")" && pwd)" W="${GIONG_W:-/root/giong}" PYTHONDONTWRITEBYTECODE=1
cd "$W" 2>/dev/null && [ -f .cai_xong ] || { echo "chưa cài xong"; exit 1; }
ls model_goc/checkpoint-*.pt model_goc/tokens.txt >/dev/null 2>&1 || { echo "thiếu mô hình"; exit 1; }
source venv/bin/activate 2>/dev/null || { echo "thiếu thư viện"; exit 1; }
[ "${1:-}" = card ] && { python -c "import torch; print(torch.__version__, 'GPU:', torch.cuda.is_available())" 2>&1 | tail -3; exit; }
export PYTHONPATH="$MA"
r=$(python -W ignore -c "import torch, torchaudio, soundfile, lhotse, vocos, faster_whisper, mcp, chay; from zipvoice.models.zipvoice import ZipVoice" 2>&1) && echo TOT || { echo "$r" | tail -3; exit 1; }
