"""doc.py thu <mốc|goc> <file>: đọc câu thử bằng một bản giọng (viec.sh gọi sau khi train). Đọc văn bản thật thì qua may_chu.py."""
import os, shutil, sys
from pathlib import Path
import bo_doc

CAU_THU = "Xin chào các bạn, đây là giọng đọc của tôi. Hôm nay chúng ta cùng tìm hiểu về bệnh suy giãn tĩnh mạch chân."

if __name__ == "__main__":
    G, moc, ra = Path(os.environ["GIONG"]), sys.argv[2], Path(sys.argv[3])
    d = Path(os.environ["W"]) / "model_goc" if moc == "goc" else G / "MODEL" / moc
    c = bo_doc.tach_cau(CAU_THU)
    tam = Path(os.environ["W"]) / "tam/thu.wav"; tam.parent.mkdir(exist_ok=True)
    bo_doc.ghep(bo_doc.BoDoc().doc(G, d, [x[1] for x in c]), [x[2] for x in c], tam)
    shutil.copyfile(tam, f"{ra}.tam"); os.replace(f"{ra}.tam", ra)
