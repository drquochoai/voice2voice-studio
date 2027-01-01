#!/bin/bash
# Train, tự tiếp tục từ trạng thái cuối cùng. Mã 3: quá ít câu.
{
set -uo pipefail
export ITERS=${ITERS:-3000} SAVE=${SAVE:-100} MOC=${MOC:-500} AVGP=${AVGP:-100}
EXP="$TD/train/exp"; L="$W/tam/train"; IFS=$'\t' read -r M BO_CHU < <(python "$MA/tieng.py" goc)
G=$(ls "$M"/checkpoint-*.pt 2>/dev/null | sort -V | tail -1); G=${G:-$M/model.pt}; [ -f "$G" ] || { echo "Khong thay mo hinh goc: $M"; exit 1; }
# Mô hình người dùng tải trên mạng có thể giấu mã chạy được, mà ViZipvoice lại mở kiểu cho chạy. Mở thử kiểu chỉ nhận số liệu trước, có mã lạ thì không train.
python -c "import sys,torch;torch.load(sys.argv[1],map_location='cpu',weights_only=True,mmap=True)['model']" "$G" || { echo "Mo hinh goc co noi dung la, khong mo: $G"; exit 4; }
python3 "$MA/tien_do.py" 4 0 0 "Đang chuẩn bị dữ liệu để train"
rm -rf "$L"; mkdir -p "$L" "$EXP"
python "$MA/chia.py" "$L" || exit $?
chuan_bi(){   # <train|dev>, chạy trong tiến trình con; nhiều việc cùng lúc nên mỗi việc chỉ dùng 2 luồng
  local s=$1; export OMP_NUM_THREADS=2
  python "$MA/chay.py" zipvoice.bin.prepare_dataset --tsv-path "$L/$s.tsv" --prefix me --subset $s --num-jobs 8 --output-dir "$L/man" || exit 1
  if [ $BO_CHU = emilia ]; then      # bộ chữ này tách chậm nên tách trước một lần
    python "$MA/chay.py" zipvoice.bin.prepare_tokens --input-file "$L/man/me_cuts_$s.jsonl.gz" --output-file "$L/man/chu_$s.jsonl.gz" --tokenizer emilia --num-jobs 8 && mv -f "$L/man/chu_$s.jsonl.gz" "$L/man/me_cuts_$s.jsonl.gz" || exit 1
  fi
  python "$MA/chay.py" zipvoice.bin.compute_fbank --source-dir "$L/man" --dest-dir "$L/fbank" --dataset me --subset $s --num-jobs 8 || exit 1
}
chuan_bi dev & p=$!         # hai phần không dính nhau nên làm cùng lúc
(chuan_bi train) || { kill $p 2>/dev/null; exit 1; }
wait $p || exit 1
# Ít dữ liệu mà chia 10 nhóm thì không nhóm nào đủ một lượt: train quay vòng mãi mà không học gì
NHOM=$(python -c "import soundfile as s,sys;print(max(2,min(10,int(sum(s.info(l.rstrip().split(chr(9))[2]).duration for l in open(sys.argv[1],encoding='utf-8'))//300))))" "$L/train.tsv") || exit 1
chay_train(){   # <fp16> <max-duration>
  local r e; r=$(python "$MA/luu_tung_phan.py" tim | tail -1); e=${r%%$'\t'*}; export TIEP_TUC="${r#*$'\t'}"
  [ -n "$TIEP_TUC" ] && [[ "$TIEP_TUC" == *"/checkpoint-$ITERS.pt" ]] && grep -qs "global_batch_idx: $ITERS, validation" "$EXP"/log/* && return 0
  python "$MA/chay.py" zipvoice.bin.train_zipvoice \
    --world-size 1 --use-fp16 $1 --finetune 1 --base-lr 0.0001 --tensorboard 0 --start-epoch "$e" \
    --num-iters $ITERS --save-every-n $SAVE --average-period $AVGP --keep-last-k 10 \
    --max-duration $2 --max-len 15 --num-buckets $NHOM --num-workers 4 \
    --model-config "$M/model.json" --token-file "$M/tokens.txt" --tokenizer $BO_CHU --lang default \
    --checkpoint "$G" \
    --dataset custom --train-manifest "$L/fbank/me_cuts_train.jsonl.gz" \
    --dev-manifest "$L/fbank/me_cuts_dev.jsonl.gz" --exp-dir "$EXP"
}
if [ -f "$TD/train/an_toan" ]; then chay_train 0 50 || exit 1
else chay_train 1 ${MAXDUR:-100} || { echo "Thu lai o che do an toan hon..."; touch "$TD/train/an_toan"; chay_train 0 50; } || exit 1; fi
python "$MA/luu_tung_phan.py" chot || exit 1
rm -rf "$L"
exit
}
