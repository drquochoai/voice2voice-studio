"""Chia câu thành train/dev MỘT lần (để chạy tiếp vẫn đúng dữ liệu cũ), rồi ghi bản có đường dẫn cho lần chạy này."""
import os, random, sys
from pathlib import Path
import chay  # noqa: F401
import tieng as T
from zipvoice.vizipvoice import normalize_vietnamese_text

TD, ra = Path(os.environ["TD"]), Path(sys.argv[1])
norm = normalize_vietnamese_text if T.cua(os.environ["GIONG"])[0] == "vi" else str      # tiếng khác: bộ chữ của mô hình tự đổi số
clips, luu = TD / "nghe/clips", TD / "train"


def ghi(p, dong):
    tam = p.with_suffix(".tam"); tam.write_text("\n".join(dong) + "\n", encoding="utf-8"); os.replace(tam, p)


if not (luu / "train.tsv").exists():
    rows = []
    for line in (TD / "nghe/cau.tsv").read_text(encoding="utf-8-sig").splitlines():
        if "\t" in line:
            uid, text = (x.strip().strip('"') for x in line.split("\t", 1))
            if text and (clips / f"{uid}.wav").is_file():
                rows.append(f"{uid}\t{' '.join(norm(text).split())}")
    if len(rows) < 60:
        print(f"Moi co {len(rows)} cau."); sys.exit(3)
    random.Random(0).shuffle(rows)
    n = max(12, len(rows) // 30)
    ghi(luu / "dev.tsv", rows[:n]); ghi(luu / "train.tsv", rows[n:])   # train.tsv ghi sau cùng = dấu đã xong
for s in ("train", "dev"):
    r = [x.split("\t")[:2] for x in (luu / f"{s}.tsv").read_text(encoding="utf-8").splitlines()]
    ghi(ra / f"{s}.tsv", [f"{u}\t{t}\t{clips}/{u}.wav" for u, t in r])
    print(s, len(r), "cau")
