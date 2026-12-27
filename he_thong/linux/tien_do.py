"""Ghi tiến độ ra TIEN_DO/tien_do_<việc>.json để cửa sổ Windows đọc. tien_do.py <bước> <xong> <tổng> <chữ> [trạng thái]"""
import json, os, sys, time

# Mọi loại file có tiếng nhận được vào thư mục VIDEO (ffmpeg đọc hết); dùng chung cho máy chủ và nghe.py
CO_TIENG = set(""".mp3 .m4a .m4b .wav .flac .aac .ogg .oga .opus .wma .aif .aiff .aifc .amr .awb .3ga .ac3 .eac3 .dts .mp2 .mpa .mka .ape .wv .tta .caf .au .snd
.ra .voc .w64 .gsm .spx .weba .mp4 .m4v .mkv .webm .mov .avi .wmv .flv .3gp .3g2 .mpg .mpeg .ts .mts .m2ts .vob .ogv .asf .rmvb .rm .f4v""".split())


def ghi(buoc, xong, tong, chu, trang_thai="dang_chay"):
    p = f"{os.environ['TD']}/tien_do_{os.environ['VIEC']}.json"
    try:
        with open(p + ".tam", "w", encoding="utf-8") as f:
            json.dump(dict(buoc=int(buoc), xong=float(xong), tong=float(tong), chu=chu, trang_thai=trang_thai,
                           luc=int(time.time())), f, ensure_ascii=False)
        os.replace(p + ".tam", p)
    except OSError:
        pass    # Windows đang đọc file; lần sau ghi lại


def con_lai(giay):
    p = int(giay // 60)
    return "dưới 1 phút" if p < 1 else f"{p} phút" if p < 60 else f"{p // 60} giờ {p % 60} phút"


if __name__ == "__main__":
    ghi(*sys.argv[1:])
