"""Ngôn ngữ của từng giọng. Mặc định tiếng Việt, mô hình có sẵn. Tiếng khác: người dùng tự tải mô hình về MO_HINH/<tên>/, phần mềm không tự tải.
Giọng tiếng khác có file MODEL/tieng.json {"ma": "zh", "mo_hinh": "ZipVoice"}. Không dùng torch.
python tieng.py goc: in ra thư mục mô hình gốc và bộ tách chữ của giọng $GIONG (train.sh gọi)."""
import json, os, re, sys, zipfile
from pathlib import Path

W, KHO = Path(os.environ.get("W", "/root/giong")), Path(__file__).resolve().parents[2] / "MO_HINH"
# mã: (tên, số ký tự đọc mỗi giây, câu thử)
CAC_TIENG = {
    "vi": ("Tiếng Việt", 23, "Xin chào các bạn, đây là giọng đọc của tôi. Hôm nay chúng ta cùng tìm hiểu về bệnh suy giãn tĩnh mạch chân."),
    "zh": ("Tiếng Trung", 5, "大家好，这是我的声音。今天我们一起来了解怎样保持身体健康。"),
    "en": ("Tiếng Anh", 16, "Hello everyone, this is my voice. Today we will talk about how to stay healthy."),
}
CAN = ("model.pt", "model.json", "tokens.txt")
CHU_HAN = re.compile(r"[\u3400-\u9fff]")


def cua(g):
    """Thư mục giọng -> (mã ngôn ngữ, tên mô hình)."""
    try:
        d = json.loads((Path(g) / "MODEL/tieng.json").read_text(encoding="utf-8")); return (d["ma"], str(d["mo_hinh"])) if d["ma"] in CAC_TIENG else ("vi", "")
    except (OSError, ValueError, KeyError, TypeError):
        return "vi", ""


def goc(g):
    """Thư mục mô hình gốc (chưa train) của giọng này."""
    m = cua(g)[1]
    return KHO / Path(m).name if m else W / "model_goc"


def nang(g):
    """Một ký tự của tiếng này đọc lâu gấp mấy lần một ký tự tiếng Việt."""
    return CAC_TIENG["vi"][1] / CAC_TIENG[cua(g)[0]][1]


def so_tu(chu):
    """Số tiếng trong câu. Chữ Hán viết liền nên đếm từng chữ."""
    han = len(CHU_HAN.findall(chu))
    return han + len(CHU_HAN.sub(" ", chu).split()) if han else len(chu.split())


def la_emilia(d):
    """Bộ chữ của ZipVoice gốc (Trung, Anh) có các vần pinyin như ang1; bản tiếng Việt chỉ có từng chữ cái."""
    try:
        return "\nang1\t" in (Path(d) / "tokens.txt").read_text(encoding="utf-8")
    except OSError:
        return False


def kiem(d):
    """Xem một thư mục mô hình có dùng được không. Trả về câu báo lỗi, rỗng là dùng được."""
    d = Path(d); thieu = [x for x in CAN if not (d / x).is_file()]
    if thieu:
        return "Thiếu file " + ", ".join(thieu) + "."
    try:
        with zipfile.ZipFile(d / "model.pt") as z:
            muc = z.read(next(x for x in z.namelist() if x.endswith("/data.pkl")))
        json.loads((d / "model.json").read_text(encoding="utf-8"))["model"]
    except (OSError, ValueError, KeyError, StopIteration, zipfile.BadZipFile):
        return "File tải về bị thiếu hoặc hỏng. Hãy tải lại."
    if b"guidance_scale_embed" in muc:
        return "Đây là bản rút gọn (distill), không tạo giọng được. Hãy lấy file trong thư mục zipvoice."
    if b"fm_decoder" not in muc or b"text_encoder" not in muc or not la_emilia(d):
        return "Đây không phải mô hình ZipVoice Trung/Anh nên phần mềm chưa dùng được."
    return ""


def cac_mo_hinh():
    """Các mô hình người dùng đã bỏ vào MO_HINH."""
    ds = sorted(p for p in KHO.iterdir() if p.is_dir()) if KHO.is_dir() else []
    return [dict(ten=p.name, loi=(e := kiem(p)), tieng=[] if e else ["zh", "en"]) for p in ds]


if __name__ == "__main__":
    print(goc(os.environ["GIONG"]), "emilia" if la_emilia(goc(os.environ["GIONG"])) else "simple", sep="\t")
