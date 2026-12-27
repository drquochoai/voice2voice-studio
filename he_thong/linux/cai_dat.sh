#!/bin/bash
# Cài phần mềm vào Ubuntu. Đứt giữa chừng thì chạy lại, phần đã tải được dùng lại.
# LAN: lần thử thứ mấy. Từ lần 2 thì tự sửa các chỗ hay hỏng rồi mới cài tiếp.
{
set -euo pipefail
cd "$W"
export DEBIAN_FRONTEND=noninteractive PIP_RETRIES=10 PIP_TIMEOUT=60
buoc(){ python3 "$MA/tien_do.py" 1 "$1" 6 "$2"; }
buoc 0 "Đang cài công cụ cơ bản"
if [ "${LAN:-1}" -gt 1 ]; then      # lần trước tắt máy giữa lúc cài: Ubuntu kẹt ở trạng thái dở
  dpkg --configure -a || true; apt-get -f install -y || true
  [ ! -d venv ] || venv/bin/python -m pip --version >/dev/null 2>&1 || rm -rf venv
fi
CHO="-o DPkg::Lock::Timeout=300 -o Acquire::Retries=5"
apt-get $CHO update
apt-get $CHO install -y git ffmpeg python3.12-venv libnuma1 libnuma-dev libsndfile1
BAN=7c09abc215c775ea0c6377bd018e90aa45bddcc8
git -C ViZipvoice checkout -q $BAN 2>/dev/null || { rm -rf ViZipvoice; git clone https://github.com/iamdinhthuan/ViZipvoice.git; git -C ViZipvoice checkout -q $BAN; }
[ -x venv/bin/pip ] || { rm -rf venv; python3.12 -m venv venv; }
source venv/bin/activate
pip install --upgrade pip
buoc 1 "Đang tải phần tính toán (vài GB, lâu nhất)"
case "$LOAI" in
  # Radeon 8060S/8050S/8040S (gfx1151). 10.1.0 vì AMD cảnh báo 10.2.0 có thể lỗi trên WSL2.
  amd8060) pip install --index-url https://stable.repo.amd.com/rocm/whl-next/ "torch[device-gfx1151]==2.13.0+rocm10.1.0" "torchaudio==2.11.0.2+rocm10.1.0";;
  nvidia)  pip install "torch==2.13.0" "torchaudio==2.11.0";;
  *)       pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.13.0" "torchaudio==2.11.0";;
esac
buoc 2 "Đang tải các thư viện"
# phien_ban.txt khóa đúng các phiên bản đã chạy được, để bản mới trên mạng không làm hỏng
pip install -r ViZipvoice/requirements.txt lhotse lilcom faster-whisper av mcp -c "$MA/phien_ban.txt"
buoc 3 "Đang tải mô hình giọng tiếng Việt"
hf download contextboxai/ViZipvoice --local-dir model_goc
hf download charactr/vocos-mel-24khz
buoc 4 "Đang tải bộ nghe chép lời (3 GB)"
hf download Systran/faster-whisper-large-v3
buoc 5 "Đang kiểm tra lại"
touch .cai_xong; r=$(bash "$MA/kiem_tra_cai.sh" | tail -3) || true; [ "$r" = TOT ] || { rm -f .cai_xong; echo "$r"; exit 1; }
touch .cai_2
exit
}
