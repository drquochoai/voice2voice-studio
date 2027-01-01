#!/bin/bash
# viec.sh <train|cai|dung> <tên giọng> [amd8060|nvidia|cpu]
# Mã thoát: 0 xong, 10 thiếu file âm thanh/video, 11 không có GPU để train, 12 đang có việc khác chạy, 20 lỗi
# Gọi lại lúc nào cũng được: phần nào xong rồi thì bỏ qua, phần dở thì làm tiếp.
set -uo pipefail
chinh(){
export MA="$(cd "$(dirname "$0")" && pwd)" GOC="$(cd "$(dirname "$0")/../.." && pwd)" W="${GIONG_W:-/root/giong}"
export VIEC="$1" GIONG="$GOC/CAC_GIONG/${2:-}" LOAI="${3:-cpu}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HUB_DISABLE_PROGRESS_BARS=1
mkdir -p "$W"

if [ "$VIEC" = dung ]; then
  p=$(cat "$W/.pid" 2>/dev/null) || exit 0
  grep -qa viec.sh "/proc/$p/cmdline" 2>/dev/null || exit 0
  g=$(ps -o pgid= -p "$p" | tr -d ' '); [ -n "$g" ] || exit 0
  kill -TERM -- "-$g"; for _ in 1 2 3 4 5 6; do sleep 0.5; kill -0 -- "-$g" 2>/dev/null || exit 0; done
  kill -KILL -- "-$g"; exit 0
fi
[ -n "${2:-}" ] && [ -d "$GIONG" ] || { echo "Khong thay giong: ${2:-}"; exit 20; }
export TD="$GIONG/TIEN_DO"; mkdir -p "$GIONG"/{VIDEO,MODEL,NGHE_THU} "$TD"/{nghe/clips,nghe/khuc,nghe/parts,train,doc}
exec 9>"$W/.khoa"; flock -w 15 9 || exit 12
echo $$ > "$W/.pid"
LOG="$TD/nhat_ky.txt"; [ -f "$LOG" ] && [ "$(stat -c%s "$LOG")" -gt 5000000 ] && mv -f "$LOG" "$TD/nhat_ky_cu.txt"
exec > >(tee -a "$LOG") 2>&1
echo; echo "######## $(date) | $VIEC | $LOAI ########"
td(){ python3 "$MA/tien_do.py" "$@"; }
THU=; cho_thu(){ [ -z "$THU" ] || wait "$THU" || echo "(Chua tao duoc file nghe thu, van di tiep)"; THU=; }
hong(){ echo "!!! DUNG LAI: $*"; td 0 0 0 "$*" loi; exit 20; }

if [ ! -f "$W/.cai_xong" ]; then
  td 1 0 0 "Đang cài phần mềm, tải khoảng 15 GB"
  for lan in 1 2 3; do LAN=$lan bash "$MA/cai_dat.sh" && break; echo "Loi khi cai lan $lan, tu sua roi thu lai"; td 1 0 0 "Bị ngắt, đang tự thử lại (lần $lan)"; sleep $((lan*10)); done
  if [ ! -f "$W/.cai_xong" ]; then
    [ "$(df -Pk "$W" | awk 'NR==2{print $4}')" -gt 3000000 ] || hong "Ổ đĩa đầy. Hãy dọn bớt rồi bấm Thử lại."
    getent hosts huggingface.co >/dev/null || hong "Không vào được mạng. Kiểm tra mạng (tắt VPN nếu có) rồi bấm Thử lại."
    hong "Cài đặt chưa xong. Bấm Thử lại, phần đã tải được dùng lại. Vẫn lỗi thì bấm đúp SUA_LOI.bat."
  fi
fi
cd "$W"; source venv/bin/activate
if [ ! -f .cai_2 ]; then                 # máy đã cài bản trước: chỉ thêm phần kết nối AI (MCP)
  td 1 0 0 "Đang cập nhật phần mềm"
  pip install -q mcp -c "$MA/phien_ban.txt" && touch .cai_2 || hong "Cập nhật chưa xong. Kiểm tra mạng rồi thử lại."
fi
[ "$VIEC" = cai ] && { td 1 1 1 "Đã cài xong" xong; exit 0; }
GPU=1; python "$MA/kiem_tra_gpu.py" || { GPU=0; export HIP_VISIBLE_DEVICES=-1 CUDA_VISIBLE_DEVICES=-1; }

[ -f "$TD/xong" ] && { td 5 1 1 "Giọng đã sẵn sàng" xong; exit 0; }
if [ ! -f "$GIONG/MODEL/chon.txt" ]; then
  ts="$TD/train/thong_so.json"            # mức người dùng chọn; không có file này thì theo mặc định trong train.sh và nghe.py
  [ -f "$ts" ] && eval "$(python3 -c "import json,sys;d=json.load(open(sys.argv[1]));print(f'export ITERS={int(d[\"buoc\"])} DU={int(d[\"phut\"])}')" "$ts")"
  if [ ! -f "$TD/train/train.tsv" ]; then
    python "$MA/nghe.py"; r=$?
    [ $r = 10 ] && { td 2 0 0 "Chưa có file nào. Hãy kéo video hoặc file âm thanh vào rồi bấm Bắt đầu." thieu_video; exit 10; }
    [ $r = 0 ] || hong "Không lấy được giọng từ các file này. Cần file chỉ có một người nói, không nhạc nền."
  fi
  if [ ! -f "$GIONG/NGHE_THU/0_chua_train.wav" ]; then
    td 3 0 1 "Đang tạo file nghe thử khi chưa train"       # làm cùng lúc với phần chuẩn bị dữ liệu để train
    python "$MA/doc.py" thu goc "$GIONG/NGHE_THU/0_chua_train.wav" 9>&- & THU=$!
  fi
  [ $GPU = 1 ] || { cho_thu; td 4 0 0 "Máy này không có GPU phù hợp để train. Vẫn đọc được bằng giọng mẫu, nhưng kém giống hơn." khong_gpu; exit 11; }
  bash "$MA/train.sh"; r=$?; cho_thu
  [ $r = 3 ] && hong "Giọng sạch còn quá ít (cần ít nhất 60 câu). Thêm file rồi bấm Chạy tiếp."
  [ $r = 4 ] && hong "File mô hình ngôn ngữ này hỏng hoặc không an toàn nên không dùng. Hãy tải lại bằng nút “Tải mô hình” trong Cài đặt, mục Ngôn ngữ."
  [ $r = 0 ] || hong "Train bị lỗi. Phần đã train vẫn được giữ."
fi
C=$(cat "$GIONG/MODEL/chon.txt"); ds=()
for d in $(ls "$GIONG/MODEL" | grep -E '^[0-9]+$' | sort -n); do
  f="$GIONG/NGHE_THU/1_da_train_moc_$d.wav"; [ -f "$f" ] || ds+=("$d" "$f")
done
[ ${#ds[@]} = 0 ] || python "$MA/doc.py" thu "${ds[@]}"
cp "$GIONG/NGHE_THU/1_da_train_moc_$C.wav" "$GIONG/NGHE_THU/2_MAY_CHON.wav" || hong "Train xong nhưng chưa đọc thử được."
touch "$TD/xong"; rm -f "$TD"/train/exp/*.pt      # trạng thái train (~6 GB) không cần nữa
td 5 1 1 "XONG! Giọng đã sẵn sàng. Sang mục Kiểm tra để nghe thử." xong
}
chinh "$@"; exit
