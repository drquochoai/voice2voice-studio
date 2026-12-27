"""doc.py thu <mốc|goc> <file>: đọc câu thử bằng một bản giọng (viec.sh gọi sau khi train). Đọc văn bản thật thì qua may_chu.py."""
import os, shutil, sys
from pathlib import Path
import doi_doc
import tieng as T

if __name__ == "__main__":
    G, moc, ra = Path(os.environ["GIONG"]), sys.argv[2], Path(sys.argv[3])
    d = T.goc(G) if moc == "goc" else G / "MODEL" / moc
    D = doi_doc.Doi(); c = D.tach([T.CAC_TIENG[T.cua(G)[0]][2]], T.cua(G)[0])[0]
    tam = Path(os.environ["W"]) / "tam/thu.wav"; tam.parent.mkdir(exist_ok=True)
    doi_doc.ghep(D.doc(G, d, [x[1] for x in c]), [x[2] for x in c], tam); D.nha()
    shutil.copyfile(tam, f"{ra}.tam"); os.replace(f"{ra}.tam", ra)
