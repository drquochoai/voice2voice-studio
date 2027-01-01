"""doc.py thu <mốc|goc> <file> [<mốc> <file>...]: đọc câu thử bằng từng bản giọng, mở phần mềm một lần cho mọi mốc (viec.sh gọi sau khi train). Đọc văn bản thật thì qua may_chu.py."""
import os, shutil, sys
from pathlib import Path
import doi_doc
import tien_do
import tieng as T

if __name__ == "__main__":
    G, cap = Path(os.environ["GIONG"]), list(zip(sys.argv[2::2], sys.argv[3::2])); loi = 0
    D = doi_doc.Doi(); c = D.tach([T.CAC_TIENG[T.cua(G)[0]][2]], T.cua(G)[0])[0]
    tam = Path(os.environ["W"]) / f"tam/thu_{os.getpid()}.wav"; tam.parent.mkdir(exist_ok=True)
    for i, (moc, ra) in enumerate(cap):
        if moc != "goc":
            tien_do.ghi(5, i, len(cap), "Đang tạo file nghe thử của từng mốc")
        try:
            doi_doc.ghep(D.doc(G, T.goc(G) if moc == "goc" else G / "MODEL" / moc, [x[1] for x in c]), [x[2] for x in c], tam)
            shutil.copyfile(tam, f"{ra}.tam"); os.replace(f"{ra}.tam", ra)
        except Exception as e:
            print(f"Khong tao duoc file nghe thu {moc}: {e}", flush=True); loi = 1
    D.nha(); tam.unlink(missing_ok=True); sys.exit(loi)
