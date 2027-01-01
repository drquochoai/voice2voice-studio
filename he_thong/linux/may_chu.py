"""Máy chủ chạy nền: phục vụ giao diện (web/) và MCP (mcp_giong.py), giao việc đọc cho doi_doc.py. Tự nó không giữ model, và tự tắt khi không còn cửa sổ lẫn việc (class Canh).
Chỉ nghe ở 127.0.0.1. Bài đọc lưu tại CAC_GIONG/<giọng>/TIEN_DO/doc/<mã>.json; mất điện thì lần mở sau đọc tiếp."""
import asyncio, fcntl, hashlib, itertools, json, os, queue, re, shutil, subprocess, sys, threading, time, traceback, uuid, zipfile
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import numpy as np, soundfile as sf, uvicorn
import am_mau
import api_openai
import dich as D
import doi_doc
import du_an
import phu_de
import phong_thu as P
import sua_giong
import tai_link
import tieng as T
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from tien_do import CO_TIENG

MA = Path(__file__).resolve().parent
GOC = MA.parent.parent
W = Path(os.environ.setdefault("W", "/root/giong"))
CAC, KQ, CONG = GOC / "CAC_GIONG", GOC / "KET_QUA", int(os.environ.get("CONG", 17860))
TEN = re.compile(r"^[^\W_][\w _-]{0,39}$")
NGHI = (0, 5, 15, 30, -1)           # số phút chờ trước khi gỡ mô hình cho người dùng chọn; 0 = gỡ ngay, -1 = giữ tới khi đóng cửa sổ
CHU_GIAY = T.CAC_TIENG["vi"][1]     # tiếng Việt đọc khoảng 23 ký tự mỗi giây; tiếng khác thì quy đổi bằng T.nang


# ---------- Tiện ích ----------
def loi(chu, ma=400):
    raise HTTPException(ma, chu)


def doc_json(p, md=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return md


def ghi_json(p, d):
    p = Path(p); tam = p.with_name(p.name + ".tam")
    with open(tam, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(tam, p)


CAI = {"nghi": 5, "nhanh": False, "vram": {}, "toc": 4.0}      # cài đặt của máy này; vram: bộ nhớ card từng mô hình đã dùng (đo thật), toc: số giây âm thanh đọc được mỗi giây


def luu_cai(**k):
    CAI.update(k); ghi_json(CAC / "cai_dat.json", CAI)


def win(p):
    """/mnt/d/a -> D:\\a"""
    m = re.match(r"^/mnt/([a-z])(/.*)?$", str(p))
    return f"{m[1].upper()}:" + (m[2] or "/").replace("/", "\\") if m else str(p)


def nix(p):
    """D:\\a -> /mnt/d/a"""
    p = str(p).strip().strip('"')
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", p)
    return Path(f"/mnt/{m[1].lower()}/" + m[2].replace("\\", "/")) if m else Path(p)


def thu_muc(ten):
    if TEN.match(ten or "") and (CAC / ten).is_dir():
        return CAC / ten
    return sua_giong.theo_ten_cu(SUA.H, ten) or loi("Không có giọng này.", 404)


def cac_moc(g):
    return sorted((int(d.name) for d in (g / "MODEL").glob("*") if d.name.isdigit() and any(d.glob("checkpoint-*.pt"))))


def moc_chon(g):
    c = g / "MODEL/chon.txt"
    return c.read_text().strip() if c.exists() else ""


def noi_model(g, moc):
    moc = str(moc or moc_chon(g) or "goc")
    if moc != "goc" and (not moc.isdigit() or int(moc) not in cac_moc(g)):
        loi(f"Giọng này không có bản {moc}.")
    d = T.goc(g) if moc == "goc" else g / "MODEL" / moc
    if not doi_doc.file_model(d).is_file():
        loi(f"Không thấy mô hình {d.name}. Hãy bỏ lại mô hình đó vào thư mục MO_HINH.")
    return moc, d


def ten_file(chu):
    t = " ".join(re.sub(r"[^\w\s-]", " ", chu).split()[:7])[:50].strip() or "bai doc"
    return f"{t} - {time.strftime('%d-%m %Hh%M')}"


def chua_trung(p):
    """Không bao giờ ghi đè file có sẵn."""
    p, i, ra = Path(p), 2, Path(p)
    while ra.exists():
        ra = p.with_name(f"{p.stem} ({i}){p.suffix}"); i += 1
    return ra


def ten_sach(t, dai=80):
    """Tên file hợp lệ trên Windows."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(t or "")).strip(" .")[:dai].strip(" .")


def chuyen_ket_qua():
    """Bản cũ để mọi kết quả chung một chỗ trong CAC_GIONG/<giọng>/KET_QUA. Chuyển sang KET_QUA/<giọng>/VAN_BAN/<bài>/. Dở dang thì lần mở sau làm tiếp."""
    for cu in CAC.glob("*/KET_QUA"):
        g, vb = cu.parent, KQ / cu.parent.name / "VAN_BAN"
        for f in sorted(cu.iterdir()):
            try:
                if not f.is_file():
                    continue
                if f.name == "ghi_chu.txt" and f.stat().st_size < 100:
                    f.unlink(); continue
                k = g / "NGHE_THU" if re.fullmatch(r"[012]_\w+\.wav", f.name) else vb / f.stem
                k.mkdir(parents=True, exist_ok=True)
                if not (k / f.name).exists():
                    os.rename(f, k / f.name)
            except OSError as e:       # file đang mở ở chương trình khác: để lần sau
                print("Chua chuyen duoc", f, e, flush=True)
        for p in (g / "TIEN_DO/doc").glob("*.json"):
            v = doc_json(p, {}) or {}
            moi = {x: str(vb / Path(d).stem / Path(d).name) for x, d in (v.get("ra") or {}).items() if Path(d).parent == cu}
            if moi and all(Path(d).is_file() for d in moi.values()):
                v["ra"].update(moi); ghi_json(p, v)
        try:
            cu.rmdir()
        except OSError:
            pass


def khoa_ban():
    """viec.sh (train/cài) đang giữ khóa?"""
    try:
        with open(W / ".khoa", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError:
        return True


def ps(file, *a):
    subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", win(GOC / "he_thong/cua_so" / file), *a],
                     cwd=str(GOC), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ffmpeg(*a):
    r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", *map(str, a)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr.strip()[-400:])


def gio_srt(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def ghi_srt(p, cau, moc):
    p.write_text("".join(f"{i + 1}\n{gio_srt(a)} --> {gio_srt(b)}\n{c}\n\n" for i, (c, (a, b)) in enumerate(zip(cau, moc))), encoding="utf-8-sig")


# ---------- Train ----------
class Train:
    vua_bam = ("", 0.0)

    def dang(self):
        """Tên giọng đang train, hoặc ''."""
        ten, luc = self.vua_bam
        if khoa_ban():
            v = (CAC / "dang_chay.txt").read_text(encoding="utf-8-sig").strip().split("|", 1) if (CAC / "dang_chay.txt").exists() else []
            return v[1] if len(v) == 2 and v[0] == "train" else "?"
        if ten and time.time() - luc < 40:      # Windows đang khởi động việc
            t = doc_json(CAC / ten / "TIEN_DO/tien_do_train.json", {})
            if t.get("trang_thai") == "dang_chay":
                return ten
        return ""


TRAIN = Train()
BUOC, PHUT = (1000, 1500, 3000), (30, 60, 120)      # các mức cho chọn khi tạo giọng: số bước train, số phút giọng rõ cần gom
THONG_SO = dict(buoc=1500, phut=60)
DAI, DO_FILE = {}, ThreadPoolExecutor(2)            # (đường dẫn, cỡ, ngày) -> số giây; -1 = không có tiếng


def do_file(p):
    """Số giây của file; -1 nếu không có tiếng, 0 nếu không rõ độ dài."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", str(p)], capture_output=True, text=True)
    t = json.loads(r.stdout or "{}")
    if not any(s.get("codec_type") == "audio" for s in t.get("streams", [])):
        return -1
    try:
        return round(float(t["format"]["duration"]), 1)
    except (KeyError, ValueError):
        return 0


def file_train(g):
    """Các file đã thả vào để tạo giọng. Độ dài được đo ở luồng khác, đo chưa xong thì dai = None."""
    ds = []
    for f in sorted((g / "VIDEO").glob("*")):
        if f.suffix.lower() not in CO_TIENG:
            continue
        try:
            s = f.stat()
        except OSError:         # vừa bị xóa
            continue
        k = (str(f), s.st_size, s.st_mtime)
        if k not in DAI:
            DAI[k] = None; DO_FILE.submit(lambda k=k, f=f: DAI.update({k: do_file(f)}))
        ds.append(dict(ten=f.name, co=s.st_size, dai=DAI[k]))
    return ds


def thong_so(g):
    """Giọng tạo từ bản phần mềm cũ không có file này: khi đó luôn là 3000 bước, 60 phút."""
    cu = doc_json(g / "TIEN_DO/train/thong_so.json")
    return cu or (dict(buoc=3000, phut=60) if (g / "TIEN_DO/train/train.tsv").exists() else THONG_SO)


# ---------- Không cho Windows ngủ khi còn bài đang đọc ----------
class Thuc:
    may, khoa = None, threading.Lock()

    def dat(self, can):
        with self.khoa:         # luồng đọc và luồng dịch cùng gọi
            self._dat(can)

    def _dat(self, can):
        """Tiến trình Windows giữ máy thức; nó tự thoát khi đầu ống bên này đóng, kể cả lúc máy chủ bị tắt ngang."""
        try:
            if can and (not self.may or self.may.poll() is not None):
                self.may = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", win(GOC / "he_thong/cua_so/giu_thuc.ps1")],
                                            cwd="/mnt/c", stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif not can and self.may:
                self.may.stdin.close(); self.may = None
        except OSError:
            self.may = None


# ---------- Bộ đọc: một luồng riêng giữ model ----------
class HetDia(RuntimeError):
    """Ổ đĩa sắp đầy."""


class Dung(Exception):
    """Người dùng bấm dừng, hoặc phải nhường máy cho việc tạo giọng."""


class Hang(queue.PriorityQueue):
    """Bài dán chữ và video được làm trước, phụ đề hàng loạt làm sau: treo cả trăm file vẫn đọc xen bài khác được. Cùng loại thì ai xếp trước làm trước."""
    def __init__(self):
        super().__init__(); self.so = itertools.count()

    def put(self, x):
        doc = x[0] == "doc"
        super().put(((2 if x[1]["loai"] == "phu_de" else 1) if doc else 0, x[1]["luc"] if doc else 0, next(self.so), x))

    def get(self, **k):
        return super().get(**k)[3]

    def co_bai_gap(self):
        with self.mutex:
            return any(x[0] == 1 for x in self.queue)


class May:
    def __init__(self):
        self.hang, self.viec, self.khoa, self.thuc = Hang(), {}, threading.RLock(), Thuc()
        self.dich = ThreadPoolExecutor(4)       # dịch phụ đề ở luồng khác, trong lúc đó card vẫn đọc bài khác được
        self.gap = queue.Queue()        # đoạn nghe thử của Phòng thu: chen vào giữa các lượt của bài đang đọc
        self.doi, self.dung_luc, self.dang_lam, self.nhanh = doi_doc.Doi(pin=lambda: dung_pin()), time.time(), False, False       # nhanh: người dùng bấm "Thử chạy nhanh hơn" cho lần này

    def chay(self):
        self._doc_do(); self._don()
        while True:
            try:
                lenh, v = self.hang.get(timeout=3)
            except queue.Empty:
                if self.doi.tho and self.con_giu() == 0:
                    self.doi.nha()
                continue
            try:
                self.dung_luc, self.dang_lam = time.time(), True
                if lenh == "gap":
                    self._lam_gap()
                elif lenh == "nha":
                    self.doi.nha()
                elif v["trang_thai"] != "cho":      # đã dừng khi còn xếp hàng
                    pass
                elif v["loai"] == "phu_de" and (TRAIN.dang() or self._bi_train()):      # đang tạo giọng: phụ đề đứng chờ, xong thì tự đọc
                    self.hang.put((lenh, v)); time.sleep(3)
                elif not v.get("dung"):
                    self.thuc.dat(True); self._lam(v)
                else:
                    self._cap_nhat(v, trang_thai="dung")
            except Dung:            # dừng ngay lúc còn đang chuẩn bị chữ
                self._cap_nhat(v, trang_thai="dung")
            except Exception as e:
                traceback.print_exc()
                if isinstance(e, (doi_doc.HetNho, doi_doc.MatTho)):
                    self.doi.nha()
                if lenh == "doc" and v["loai"] == "phu_de" and not v.get("thu_lai") and not v.get("dung") and not TRAIN.dang() and not self._bi_train() and not isinstance(e, HetDia):
                    self._cap_nhat(v, trang_thai="cho", thu_lai=1); self.hang.put(("doc", v))      # chạy qua đêm không ai trông: tự thử lại một lần
                elif lenh == "doc":
                    self._cap_nhat(v, trang_thai="loi", loi=getattr(e, "detail", None) or str(e))
            finally:
                self.dung_luc, self.dang_lam = time.time(), False
                if lenh == "doc" and self.hang.empty():
                    self.thuc.dat(bool(self.dang_doc())); self.nhanh = False; self.doi.con(1); self._don()

    def con_giu(self):
        """Còn bao nhiêu giây nữa thì tự gỡ mô hình; None = giữ tới khi đóng cửa sổ."""
        return None if CAI["nghi"] < 0 else max(0, round((CAI["nghi"] * 60 or 10) - (time.time() - self.dung_luc)))

    def mo_hinh(self):
        return "dang_nap" if self.doi.dang_nap else "dang_doc" if self.dang_lam and self.doi.tho else "cho" if self.doi.tho else "chua_nap"

    def dang_doc(self):
        return [v for v in list(self.viec.values()) if v["trang_thai"] in ("cho", "dang_doc")]

    def con_lai(self):
        """Ước lượng số giây để làm hết các bài đang xếp hàng."""
        return sum(v["con_chu"] if "con_chu" in v else len(v.get("chu") or "") * T.nang(CAC / v["giong"]) for v in self.dang_doc()) / CHU_GIAY / max(0.3, self.doi.toc or CAI["toc"])

    @staticmethod
    def _don():
        """Dọn câu cũ. Bài nào chưa xong thì câu đã đọc của nó được giữ."""
        chua = {x["ma"] for x in cac_bai() if x["trang_thai"] != "xong"}
        for f in doi_doc.GIU.glob("*.txt"):
            if f.stem not in chua:
                f.unlink(missing_ok=True)
        doi_doc.don_nho()

    def _doc_do(self):
        """Bài đang đọc dở lúc mất điện: đọc tiếp."""
        ds = [v for v in cac_bai() if v["trang_thai"] in ("cho", "dang_doc") and v["ma"] not in self.viec]
        for t in sorted(ds, key=lambda v: v["luc"]):
            v = doc_json(CAC / t["giong"] / "TIEN_DO/doc" / f"{t['ma']}.json")
            v.update(trang_thai="cho", giong=t["giong"]); self.viec[v["ma"]] = v; self.xep(v)

    def xep(self, v):
        """Đưa bài vào hàng chờ. Bài phải dịch thì dịch trước, xong mới xếp hàng chờ card."""
        if (v.get("phien_dich") or {}).get("xong", True):
            return self.hang.put(("doc", v))
        v["dich_tien"], v["luot"] = [0, len(v["doan"])], object(); self.dich.submit(self._dich, v, v["luot"])

    def _dich(self, v, luot):
        def dung():         # bấm dừng, hoặc đã dừng rồi bấm Đọc tiếp (lượt mới sẽ lo)
            return v.get("luot") is not luot or bool(v.get("dung")) or v["trang_thai"] != "cho"
        try:
            if dung():
                return
            self.thuc.dat(True); ds, ma = v["doan"], T.cua(CAC / v["giong"])[0]; cau = [dict(text=x["text"]) for x in ds]
            if v["kieu"] == "khop":         # số ký tự đọc kịp trong khoảng giờ của câu, cho đọc nhanh lên một chút
                for i, x in enumerate(ds):
                    het = ds[i + 1]["start"] if i + 1 < len(ds) else x["end"]; cau[i]["dai"] = max(4, round(min(het - x["start"], x["end"] - x["start"] + 1.5) * T.CAC_TIENG[ma][1] * min(v["nhanh"], 1.15)))
            ra = D.dich(cau, ma, dung, lambda a, b: v["dich_tien"].__setitem__(slice(None), [a, b]))
            with self.khoa:
                if dung():
                    return
                for x, t in zip(ds, ra):
                    x["goc"], x["text"] = x["text"], t
                v["phien_dich"]["xong"] = True; v["chu"] = phu_de.lien(ds) if v["kieu"] == "lien" else "\n".join(ra); self._cap_nhat(v)
            self.hang.put(("doc", v))
        except D.Ngung:
            pass
        except Exception as e:
            if not isinstance(e, D.LoiDich):
                traceback.print_exc()
            if not dung():
                self._cap_nhat(v, trang_thai="loi", loi=str(e))
        finally:
            if not self.dang_doc():
                self.thuc.dat(False)

    def _cap_nhat(self, v, **k):
        with self.khoa:
            v.update(k)
            ghi_json(CAC / v["giong"] / "TIEN_DO/doc" / f"{v['ma']}.json", {a: b for a, b in list(v.items()) if a not in ("dung", "file", "chuan_bi", "luot", "dich_tien")})
            if (v["giong"], v["ma"]) not in BAI:
                MUC_LUC[0] = 0.0
            BAI[v["giong"], v["ma"]] = gon_bai(v)

    def them(self, v):
        v.update(ma=uuid.uuid4().hex[:12], trang_thai="cho", luc=time.time(), xong=[], loi="", tao=time.time())
        (CAC / v["giong"] / "TIEN_DO/doc").mkdir(parents=True, exist_ok=True)
        self._cap_nhat(v); self.viec[v["ma"]] = v; self.xep(v); return v

    def tim(self, ma):
        if not re.fullmatch(r"[0-9a-f]{12}", ma):
            loi("Mã không đúng.", 404)
        if ma not in self.viec:
            p = next(CAC.glob(f"*/TIEN_DO/doc/{ma}.json"), None)
            v = p and doc_json(p)
            if not v:
                loi("Không tìm thấy bài này.", 404)
            v["giong"] = p.parts[-4]        # thư mục giọng có thể đã được đổi tên
            self.viec[ma] = v
        return self.viec[ma]

    def _lam(self, v):
        if TRAIN.dang():
            raise RuntimeError("Máy đang tạo giọng. Hãy tạm dừng việc đó rồi đọc lại.")
        g, t0 = CAC / v["giong"], time.time()
        v["moc"], d = noi_model(g, v["moc"]); self.doi.san = str(doi_doc.file_model(d))
        if not v.get("cau"):
            c = self.doi.tach([v["chu"]], T.cua(g)[0])[0] if "doan" not in v or v.get("kieu") == "lien" else self._tach_doan(v)
            if not c:
                raise RuntimeError("Không có chữ nào để đọc.")
            v.update(cau=[x[0] for x in c], doc=[x[1] for x in c], nghi=[x[2] for x in c])
        for i in [i for i, x in enumerate(v["doc"]) if x is None]:      # câu người dùng vừa sửa chữ
            v["doc"][i] = " ".join(x[1] for x in self.doi.tach([v["cau"][i]], T.cua(g)[0])[0]) or v["cau"][i]
        ch = v["ch"] = P.chuan(v.get("ch"))         # bài cũ chưa có cấu hình thì dùng bản gốc
        v.pop("ghep", None); v.pop("chuan_bi", None); self._cap_nhat(v, trang_thai="dang_doc")
        m, chinh, co_chu, xem_dia = ch["model"], {}, [len(x) * T.nang(g) for x in v["doc"]], [0.0]; tong_chu = sum(co_chu); da = [0, set()]

        def bao(ra, xong):          # câu nào vừa đọc xong thì chỉnh âm luôn, để nghe được ngay
            moi = [i for i in sorted(xong) if ra[i] not in chinh]
            for k in range(0, len(moi), 8):
                for i, f in zip(moi[k:k + 8], P.chinh_cac([ra[i] for i in moi[k:k + 8]], ch["am"])):
                    chinh[ra[i]] = f
                v["file"] = [chinh.get(f) for f in ra]; v["xong"] = [i for i in sorted(xong) if ra[i] in chinh]
            da[0] += sum(co_chu[i] for i in xong - da[1]); da[1] = set(xong); v["con_chu"] = tong_chu - da[0]
            if xem_dia[0] == 0:
                self._du_dia(v, True)
        hat = {int(k): m["hat"] + h - 666 for k, h in v.get("hat", {}).items()}

        def dung():
            self._lam_gap()
            if time.time() - xem_dia[0] > 20:
                xem_dia[0] = time.time(); self._du_dia(v); self.doi.nhanh = CAI["nhanh"] or self.nhanh
            return v.get("dung") or self._bi_train() or v["loai"] == "phu_de" and self.hang.co_bai_gap()

        def doc(toc_do):
            toc_do = [x * m["toc_do"] for x in toc_do] if isinstance(toc_do, list) else toc_do * m["toc_do"]
            ra = self.doi.doc(g, d, v["doc"], toc_do, m["buoc"], hat, bao, dung, ma=v["ma"], dai=self.con_lai() > 600, **self._ts(m))
            return ra and [chinh[f] for f in ra]
        try:
            ra = doc(v["toc_do"])
            if ra is None:
                raise Dung
            v["ghep"] = True; self._ghep_bai(v, ra, doc, g)
        except Dung:
            if v.get("dung"):
                return self._cap_nhat(v, trang_thai="dung")
            if v["loai"] == "phu_de":
                self._cap_nhat(v, trang_thai="cho"); return self.hang.put(("doc", v))
            raise RuntimeError("Đã nhường máy cho việc tạo giọng. Bấm đọc lại sau, phần đã đọc vẫn còn.") from None
        v.pop("ghep", None); self._cap_nhat(v, trang_thai="xong", mat=round(time.time() - t0, 1)); doi_doc.bo_giu(v["ma"])
        if self.doi.toc or self.doi.vram:
            luu_cai(toc=round(self.doi.toc or CAI["toc"], 2), vram={**CAI["vram"], (k := T.cua(g)[1] or "vi"): max(self.doi.vram, CAI["vram"].get(k, 0))})        # bài ngắn đo ra ít hơn, giữ số lớn nhất
        print(f"Doc xong {v['ten']}: {len(ra)} cau, {v['dai']:.1f}s am thanh, mat {v['mat']}s", flush=True)

    def _ghep_bai(self, v, ra, doc, g):
        if v["loai"] == "video":
            self._ghep_video(v, ra, doc)
        elif v["loai"] == "phu_de":
            self._ghep_phu_de(v, ra, doc)
        else:
            self._ghep(v, ra, g)

    @staticmethod
    def _du_dia(v, dau=False):
        """Hết ổ đĩa giữa chừng là hỏng cả hệ thống Linux lẫn Windows: báo sớm. dau: tính cả phần sắp ghi."""
        giay = v.get("con_chu", 0) / CHU_GIAY; am = max(giay, v["doan"][-1].get("end", 0) if v.get("doan") else 0) * 2 * v["ch"]["am"]["tan_so"] if dau else 0
        for o, can in ((Path("/mnt/c"), 3e9 + (giay * 96000 if dau else 0) + am), (GOC, 1e9 + am * 1.5)):
            trong = shutil.disk_usage(o).free if o.is_dir() else 1e15
            if trong < can:
                raise HetDia(f"Ổ {win(o)[:2]} chỉ còn trống {trong / 1e9:.0f} GB, bài này cần khoảng {can / 1e9:.0f} GB. Hãy dọn bớt rồi bấm Đọc tiếp, phần đã đọc vẫn còn.")

    def _lam_gap(self):
        while True:
            try:
                ham, hen = self.gap.get_nowait()
            except queue.Empty:
                return
            try:
                hen.set_result(ham())
            except Exception as e:
                hen.set_exception(e)

    def goi_gap(self, ham, cho=600):
        """Chạy ham() trong luồng giữ bộ đọc, chen trước mọi bài đang xếp hàng. Gọi từ luồng khác."""
        if TRAIN.dang():
            raise RuntimeError("Máy đang tạo giọng. Hãy tạm dừng việc đó rồi thử lại.")
        hen = Future(); self.gap.put((ham, hen)); self.hang.put(("gap", None))
        return hen.result(cho)

    def doc_gap(self, g, cau, model):
        """Đọc ngay các câu (đã chuẩn hóa) với thông số model cho trước, trả về các file chưa chỉnh âm."""
        _, d = noi_model(g, model["moc"])
        return self.goi_gap(lambda: self.doi.doc(g, d, cau, model["toc_do"], model["buoc"], **self._ts(model)))

    @staticmethod
    def _ts(m):
        return dict(mau=m["mau"], bam=m["bam"], t_shift=m["t_shift"], hat_goc=m["hat"])

    @staticmethod
    def nghi(v):
        """Khoảng nghỉ sau từng câu theo cấu hình (0,18 = sau câu, 0,45 = sau đoạn, 0,08 = giữa câu dài bị ngắt)."""
        m = v["ch"]["model"]
        return [{0.18: m["nghi_cau"], 0.45: m["nghi_doan"]}.get(n, n) for n in v["nghi"]]

    def _bi_train(self):
        return time.time() - TRAIN.vua_bam[1] < 60

    def _ghep(self, v, ra, g):
        if v.get("ra", {}).get("wav"):          # làm lại bài cũ: ghi đúng chỗ cũ
            k = Path(v["ra"]["wav"]).parent
        elif v.get("noi"):
            k = Path(v["noi"])
        else:                                   # mỗi bài một thư mục riêng
            k = KQ / v["giong"] / "VAN_BAN"
            v["ten_that"] = v.get("ten_that") or chua_trung(k / v["ten"]).name; k = k / v["ten_that"]
        k.mkdir(parents=True, exist_ok=True)
        if not v.get("ten_that"):
            v["ten_that"] = chua_trung(k / f"{v['ten']}.wav").stem
        wav = k / f"{v['ten_that']}.wav"
        v["moc_gio"] = doi_doc.ghep(ra, self.nghi(v), wav); P.ca_bai_file(wav, v["ch"]["am"])
        v["dai"] = v["moc_gio"][-1][1]
        self._ra_mp3(wav, wav.with_suffix(".mp3"))
        ghi_srt(wav.with_suffix(".srt"), v["cau"], v["moc_gio"])
        v["ra"] = {x: str(wav.with_suffix("." + x)) for x in ("mp3", "wav", "srt")}

    @staticmethod
    def _ra_mp3(wav, mp3):
        ffmpeg("-i", wav, "-b:a", "192k", "-f", "mp3", f"{mp3}.tam"); os.replace(f"{mp3}.tam", mp3)

    # --- lồng tiếng video, phụ đề: mỗi đoạn có giờ bắt đầu ---
    def _tach_doan(self, v):
        ra, v["thuoc"] = [], []
        for k in range(0, len(v["doan"]), 1000):
            if v.get("dung"):
                raise Dung
            v["chuan_bi"] = k
            for i, ds in enumerate(self.doi.tach([s["text"] for s in v["doan"][k:k + 1000]], T.cua(CAC / v["giong"])[0]), k):
                ra += ds; v["thuoc"] += [i] * len(ds)
        return ra

    def _khop_gio(self, v, ra, doc, tong, wav):
        """Đặt từng đoạn đúng giờ của nó rồi ghi ra wav. Ghi nối tiếp chứ không giữ cả bài trong bộ nhớ, nên phim dài mấy giờ cũng được. Trả về (giờ từng câu, độ dài lời, lưu ý)."""
        SR, nghi, doan, thuoc, n = P.SR, self.nghi(v), v["doan"], v["thuoc"], len(v["doan"])

        def dai_doan(ra):
            d = [0.0] * n
            for i, f in enumerate(ra):
                d[thuoc[i]] += sf.info(f).duration + (nghi[i] if i + 1 < len(ra) and thuoc[i + 1] == thuoc[i] else 0)
            return d
        het = [doan[i + 1]["start"] if i + 1 < n else max(tong, doan[i]["start"]) for i in range(n)]
        d = dai_doan(ra)
        # đoạn nào dài hơn chỗ trống thì đọc nhanh lên, tối đa v["nhanh"] lần
        he_so = [min(v["nhanh"], max(1.0, d[i] / max(0.3, het[i] - doan[i]["start"] - 0.05))) for i in range(n)]
        if v.get("giu_moc"):        # nhiều khung nối thành một câu mà đọc xong sớm thì khung sau bị sớm theo: đọc chậm lại một chút cho vừa giờ
            he_so = [max(0.85, min(1.0, d[i] / max(0.3, x["end"] - x["start"]))) if x.get("gop") and h <= 1 else h for i, (x, h) in enumerate(zip(doan, he_so))]
        if any(abs(h - 1) > 0.01 for h in he_so):
            ra = doc([v["toc_do"] * he_so[t] for t in thuoc])
            if ra is None:
                raise Dung
        luu_y, moc, t, i, da = [], [], 0.0, 0, 0       # da: số mẫu đã ghi
        with sf.SoundFile(wav, "w", SR, 1, "PCM_16", format=doi_doc.dang_wav((max(tong, doan[-1]["start"]) + sum(d)) * SR)) as o:
            def lang(toi):
                nonlocal da
                while da < toi:
                    k = min(toi - da, SR * 60); o.write(np.zeros(k, "float32")); da += k
            for k in range(n):
                t = max(doan[k]["start"], t)
                if t - doan[k]["start"] > 0.3:
                    luu_y.append(f"Đoạn {k + 1} bắt đầu trễ {t - doan[k]['start']:.1f} giây vì đoạn trước dài.")
                while i < len(ra) and thuoc[i] == k:
                    x = sf.read(ra[i], dtype="float32")[0]
                    lang(round(t * SR)); o.write(x); da += len(x)
                    moc.append((t, t + len(x) / SR)); t += len(x) / SR
                    if i + 1 < len(ra) and thuoc[i + 1] == k:
                        t += nghi[i]
                    i += 1
            lang(int(tong * SR))
        P.ca_bai_file(wav, v["ch"]["am"])
        return moc, t, luu_y

    def _ghep_phu_de(self, v, ra, doc):
        k = Path(v["noi"]) if v.get("noi") else KQ / v["giong"] / "PHU_DE" / v["lo"]
        cu = v.get("ra")
        if not cu:
            k.mkdir(parents=True, exist_ok=True)
            t = chua_trung(k / f"{v['ten']}.mp3").stem
            cu = dict(mp3=str(k / f"{t}.mp3"), wav=str(k / "WAV" / f"{t}.wav"), srt=str(k / f"{t} (khớp giọng).srt"))
        tam = W / "tam" / f"{v['ma']}.wav"; tam.parent.mkdir(exist_ok=True)
        try:
            if v["kieu"] == "lien":
                moc, luu_y = doi_doc.ghep(ra, self.nghi(v), tam), []; dai = moc[-1][1]; P.ca_bai_file(tam, v["ch"]["am"])
            else:
                moc, dai, luu_y = self._khop_gio(v, ra, doc, v["doan"][-1]["end"], tam)
            if tam.stat().st_size > doi_doc.WAV_TOI_DA:     # dài cỡ một ngày trở lên: file wav thường không chứa nổi, chỉ để mp3
                cu.pop("wav", None)
            for d in cu.values():
                Path(d).parent.mkdir(parents=True, exist_ok=True)
            self._ra_mp3(tam, cu["mp3"])
            if "wav" in cu:
                shutil.copyfile(tam, cu["wav"] + ".tam"); os.replace(cu["wav"] + ".tam", cu["wav"])
        finally:
            tam.unlink(missing_ok=True)
        ghi_srt(Path(cu["srt"]), v["cau"], moc)
        v.update(moc_gio=moc, dai=max(dai, v["doan"][-1]["end"]) if v["kieu"] == "khop" else dai, luu_y=luu_y, ra=cu)

    def _ghep_video(self, v, ra, doc):
        video = Path(v["video"])
        thong_tin = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", str(video)],
                                              capture_output=True, text=True).stdout or "{}")
        tong = float(thong_tin.get("format", {}).get("duration", 0))
        co_tieng = any(s["codec_type"] == "audio" for s in thong_tin.get("streams", []))
        tam = W / "tam" / f"{v['ma']}.wav"; tam.parent.mkdir(exist_ok=True)
        dich = Path(v.setdefault("dich", str(chua_trung(v["dich_muon"]))))
        dich.parent.mkdir(parents=True, exist_ok=True)
        nua = dich.with_name(f"{dich.stem}.dang_ghep{dich.suffix}")
        nen = float(v["am_goc"])
        if co_tieng and nen > 0:
            am = ["-filter_complex", f"[0:a:0]volume={nen}[a];[a][1:a]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[o]", "-map", "0:v:0", "-map", "[o]"]
        else:
            am = ["-map", "0:v:0", "-map", "1:a"]
        try:
            moc, t, luu_y = self._khop_gio(v, ra, doc, tong, tam)
            if tong and t > tong + 0.1:
                luu_y.append(f"Lời đọc dài hơn video {t - tong:.1f} giây; phần cuối chỉ có tiếng, hình đứng.")
            ffmpeg("-i", video, "-i", tam, *am, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", nua)
            os.replace(nua, dich)
        finally:
            tam.unlink(missing_ok=True); nua.unlink(missing_ok=True)
        ghi_srt(dich.with_suffix(".srt"), v["cau"], moc)
        v.update(moc_gio=moc, dai=t, luu_y=luu_y, ra={"video": str(dich), "srt": str(dich.with_suffix(".srt"))})


MAY = May()
MUC_LUC = [0.0, []]     # (lúc xem, các khóa của BAI): liệt kê thư mục trên ổ Windows chậm nên chỉ làm lại sau vài giây
BAI = {}        # (giọng, mã) -> tóm tắt bài. Đọc lại hàng trăm file từ ổ Windows mỗi lần xem thì chậm


def gon_bai(v):
    return {**{a: v.get(a) for a in ("ma", "loai", "giong", "ten", "trang_thai", "loi", "dai", "luc", "tao", "lo", "dau", "ten_ch", "tam", "du_an")},
            "ra": v.get("ra") or {}, "n": len(v.get("cau") or []), "luu_y": len(v.get("luu_y") or [])}


def cac_bai():
    """Tóm tắt mọi bài của mọi giọng."""
    if time.monotonic() - MUC_LUC[0] < 10:
        return [BAI[k] for k in MUC_LUC[1] if k in BAI]
    luc, ds = time.monotonic(), []
    for k in CAC.glob("*/TIEN_DO/doc"):
        g = k.parts[-3]
        for f in os.listdir(k):
            if re.fullmatch(r"[0-9a-f]{12}\.json", f):
                if (g, f[:-5]) not in BAI:
                    v = doc_json(k / f) or {}
                    if v.get("ma") != f[:-5]:
                        continue
                    BAI.setdefault((g, f[:-5]), gon_bai({**v, "giong": g}))
                ds.append((g, f[:-5]))
    MUC_LUC[:] = [luc, ds]
    return [BAI[k] for k in ds if k in BAI]


def giong_gan_nhat():
    """Giọng dùng gần nhất đã sẵn sàng. Giọng tiếng khác thì phải tự chọn, nếu không bài tiếng Việt sẽ bị đọc bằng giọng đó."""
    ds = [g for g in CAC.glob("*") if (g / "MODEL/mau.txt").exists() and TEN.match(g.name)]
    return max(ds, key=lambda g: ((g / "MODEL/chon.txt").exists(), T.cua(g)[0] == "vi", (g / "TIEN_DO/doc").stat().st_mtime if (g / "TIEN_DO/doc").exists() else 0), default=None)


def dat_mui_gio():
    """Ubuntu có thể đang để giờ quốc tế; lấy múi giờ của Windows để tên bài ghi đúng giờ."""
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "[int][TimeZoneInfo]::Local.GetUtcOffset([DateTime]::Now).TotalMinutes"], capture_output=True, text=True, cwd="/mnt/c", timeout=20)
        p = int(r.stdout)
        os.environ["TZ"] = f"LOC{'-' if p >= 0 else '+'}{abs(p) // 60}:{abs(p) % 60:02d}"; time.tzset()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


# ---------- Trang web ----------
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
CHO_PHEP = {f"127.0.0.1:{CONG}", f"localhost:{CONG}"}
CSP = "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
GIONG_NHO, KHOA_NHO = [0.0, None, []], threading.Lock()         # (lúc đọc, giọng đang train lúc đó, danh sách giọng)


@app.middleware("http")
async def chi_may_nay(rq: Request, tiep):
    """Chặn trang web lạ trên trình duyệt gọi lén vào máy chủ này."""
    nguon, v1, h = rq.headers.get("origin"), rq.url.path.startswith("/v1/"), rq.headers
    la = h.get("host") not in CHO_PHEP or bool(nguon and nguon.split("://")[-1] not in CHO_PHEP) or h.get("sec-fetch-site") in ("cross-site", "same-site")
    cors = {"Access-Control-Allow-Origin": nguon, "Vary": "Origin", "Access-Control-Allow-Headers": "Authorization, Content-Type", "Access-Control-Allow-Methods": "GET, POST"} if v1 and nguon and la else {}
    if v1:          # API: đã đặt khóa thì phải có khóa; có khóa đúng thì ứng dụng web và Docker trên máy này cũng gọi được
        khoa = api_openai.cai()["khoa"]
        if rq.method == "OPTIONS" and khoa:
            return Response(status_code=204, headers=cors)
        if (khoa or la) and not api_openai.dung_khoa(rq):
            return api_openai.hong("Missing or wrong API key." if khoa else "Blocked. Create an API key in Voice2Voice Studio to call from a web page or a container.", 401, "authentication_error")
    elif la:
        return JSONResponse({"detail": "Bị chặn"}, 403)
    if rq.method not in ("GET", "HEAD", "PUT"):       # mọi lệnh đều là JSON ngắn; file thì gửi bằng PUT, có giới hạn riêng
        if "transfer-encoding" in h or not h.get("content-length", "0").isdigit() or int(h.get("content-length", 0)) > 30_000_000:
            return JSONResponse({"detail": "Lệnh quá dài."}, 413)
    if "sec-fetch-site" not in rq.headers and rq.url.path != "/api/song":       # AI hoặc script gọi, không phải cửa sổ
        CANH.luc_ai = time.monotonic()
    sse = rq.url.path == "/api/cua_so"; CANH.goi += not sse
    try:
        r = await tiep(rq)
    finally:
        CANH.goi -= not sse
        if rq.method not in ("GET", "HEAD"):
            GIONG_NHO[0] = 0.0          # vừa có thay đổi: lần xem trạng thái tới phải đọc lại từ ổ đĩa
    r.headers["Cache-Control"] = "no-cache"
    r.headers.update({**cors, "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Content-Security-Policy": CSP})
    return r


BAN = (GOC / "VERSION").read_text().strip() if (GOC / "VERSION").exists() else ""


@app.get("/api/song")
def song():
    return {"goc": win(GOC), "may": "san_sang", "ban": BAN, "cua_so": CANH.so}


def tom_tat(v):
    k = ("ma", "loai", "giong", "ten", "moc", "toc_do", "ten_ch", "trang_thai", "loi", "xong", "cau", "moc_gio", "dai", "mat", "luc", "luu_y", "chu", "lo", "kieu", "phien_dich")
    r = {a: v[a] for a in k if a in v}
    r["ra"] = {a: win(b) for a, b in v.get("ra", {}).items()}; r["ghep"] = bool(v.get("ghep"))
    if v["trang_thai"] == "cho" and not (v.get("phien_dich") or {}).get("xong", True):
        r["dich"] = v.get("dich_tien") or [0, len(v["doan"])]
    elif v["trang_thai"] == "cho":
        r["truoc"] = sum(1 for x in list(MAY.viec.values()) if x["trang_thai"] == "dang_doc" or x["trang_thai"] == "cho" and x["luc"] < v["luc"] and (x["loai"] != "phu_de" or v["loai"] == "phu_de"))
    return r


def dung_pin():
    """Laptop không cắm sạc thì Windows hãm GPU, đọc chậm khoảng 4 lần."""
    try:
        ds = [(p / "status").read_text().strip() for p in Path("/sys/class/power_supply").iterdir() if (p / "type").read_text().strip() == "Battery"]
        return "Discharging" in ds
    except OSError:
        return False


@app.get("/api/trang_thai")
def trang_thai():
    """Cửa sổ hỏi 2 giây một lần. Thông tin giọng nằm trên ổ Windows, đọc hết một lượt khá chậm, nên giữ lại một lúc; có lệnh thay đổi nào thì đọc lại ngay."""
    dang = TRAIN.dang()
    with KHOA_NHO:
        gan = [f for g in GIONG_NHO[2] for f in g["video"] if f["dai"] is None]
        if GIONG_NHO[1] != dang or time.monotonic() - GIONG_NHO[0] > (1.5 if dang or gan or TAI.ban() else 12):
            luc = time.monotonic(); GIONG_NHO[:] = [luc, dang, _cac_giong(dang)]; GAN[0] = giong_gan_nhat()
        giong = [{**g, "link": TAI.tom(CAC / g["ten"])} for g in GIONG_NHO[2]]
    gan = GAN[0]
    ds_do = [x for x in cac_bai() if x.get("tam")]; dang_doc = MAY.dang_doc(); con = MAY.con_lai(); do = MAY.doi.do
    return dict(may="san_sang", loi="", tren=MAY.doi.loai, mo_hinh=MAY.mo_hinh(), con_giu=MAY.con_giu(), do_dang=len(ds_do), so_bai=len(dang_doc), du_an=DA.ban(), con_lai=round(con), may_dich=D.ten_may() if D.san_sang() else "",
                nhanh=dict(duoc=MAY.doi.loai == "cuda" and con > 600 and not dung_pin(), bat=MAY.nhanh or CAI["nhanh"], so_ban=len(MAY.doi.tho) if dang_doc else 0, do=dict(n=do.n, xong=do.xong, ly_do=do.ly_do) if do else None),
                train=dang, pin=dung_pin(), duoi=sorted(CO_TIENG), giong=giong, mac_dinh=gan.name if gan else "", goc=win(GOC))


GAN = [None]


def _cac_giong(dang):
    ds = []
    for g in sorted(p for p in CAC.glob("*") if p.is_dir() and TEN.match(p.name)):
        t = doc_json(g / "TIEN_DO/tien_do_train.json", {})
        if t.get("trang_thai") == "dang_chay" and dang != g.name:
            t = {**t, "trang_thai": "dung", "chu": "Lần trước bị ngắt giữa chừng. Bấm Chạy tiếp để làm tiếp từ chỗ dở."}
        ds.append(dict(ten=g.name, ghi_chu=sua_giong.thong_tin(SUA.H, g).get("ghi_chu", ""), san_sang=(g / "MODEL/mau.txt").exists(), da_train=bool(moc_chon(g)), chon=moc_chon(g), moc=cac_moc(g), tien_do=t, cau_hinh=PT.ten_cau_hinh(g), ch_mac_dinh=PT._mac_dinh(g),
                       video=[] if moc_chon(g) else file_train(g), thong_so=thong_so(g), tieng="" if (t := T.cua(g)[0]) == "vi" else T.CAC_TIENG[t][0], ma_tieng=t, mo_hinh=T.cua(g)[1], chu_giay=T.CAC_TIENG[t][1], da_chot=(g / "TIEN_DO/train/train.tsv").exists(), co_file=any(f.suffix.lower() in CO_TIENG for f in (g / "VIDEO").glob("*")),
                       thu=[f.name for f in sorted((g / "NGHE_THU").glob("[01]_*.wav"))]))
    return ds


def nhan_chung(d):
    g = thu_muc(d.get("giong") or (giong_gan_nhat() or Path("")).name)
    if not (g / "MODEL/mau.txt").exists():
        loi("Giọng này chưa sẵn sàng, cần tạo giọng trước.")
    if TRAIN.dang():
        loi("Máy đang tạo giọng. Hãy tạm dừng việc đó rồi đọc.", 409)
    ten, ch = PT.lay(g, d.get("cau_hinh"))
    moc, _ = noi_model(g, d.get("moc") or ch["model"]["moc"])
    return dict(giong=g.name, moc=moc, toc_do=min(1.5, max(0.6, float(d.get("toc_do") or 1))), hat={}, ch=ch, ten_ch=ten)


@app.post("/api/doc")
def tao_doc(d: dict = Body()):
    chu = str(d.get("chu") or "").strip()
    if not re.search(r"\w", chu):
        loi("Hãy nhập chữ cần đọc.")
    if len(chu) > 300_000:
        loi("Bài quá dài (tối đa 300.000 ký tự). Hãy chia nhỏ.")
    v = nhan_chung(d)
    noi = nix(d["noi"]) if d.get("noi") else None
    if noi and not noi.is_absolute():
        loi("Cần đường dẫn thư mục đầy đủ, ví dụ D:\\Video.")
    ten = ten_sach(d.get("ten")) or ten_file(chu)
    return tom_tat(MAY.them(dict(v, loai="doc", chu=chu, ten=ten, noi=str(noi) if noi else "")))


@app.post("/api/video")
def tao_video(d: dict = Body()):
    v, video = nhan_chung(d), nix(d.get("video") or "")
    if not video.is_absolute() or not video.is_file():
        loi(f"Không thấy video: {d.get('video')}")
    doan = sorted(({"start": max(0.0, float(s["start"])), "text": str(s["text"])} for s in d.get("doan") or [] if str(s.get("text", "")).strip()), key=lambda s: s["start"])
    if not doan:
        loi("Chưa có đoạn lời nào.")
    dich = nix(d["dich"]) if d.get("dich") else video.with_name(f"{video.stem} - long tieng{video.suffix}")
    if not dich.is_absolute() or dich.suffix.lower() not in (".mp4", ".mkv", ".mov"):
        dich = dich.with_suffix(".mp4") if dich.is_absolute() else loi("Cần đường dẫn đầy đủ cho file kết quả.")
    return tom_tat(MAY.them(dict(v, loai="video", chu="\n".join(s["text"] for s in doan), ten=dich.stem, video=str(video), dich_muon=str(dich), doan=doan,
                                 am_goc=min(1.0, max(0.0, float(d.get("am_goc") or 0))), nhanh=min(1.6, max(1.0, float(d.get("nhanh") or 1.25))))))


# ---------- Phụ đề ----------
def tao_phu_de(b, ten, d, lo, chung):
    """Một file phụ đề -> một bài. d: kieu "khop" (đúng giờ) hoặc "lien" (đọc liền), nhanh: tăng tốc tối đa, noi: thư mục kết quả."""
    p = Path(str(ten).replace("\\", "/")).name
    if len(b) > 20_000_000:
        loi(f"{p}: file quá lớn, không giống phụ đề.")
    doan = phu_de.gom(phu_de.doc(b, p))
    if not doan:
        loi(f"{p}: không thấy câu phụ đề nào trong file này.")
    if doan[-1]["end"] > 300 * 3600:
        loi(f"{p}: giờ trong phụ đề vượt quá 300 giờ, có thể file bị sai.")
    kieu, nhanh = "lien" if d.get("kieu") == "lien" else "khop", min(2.0, max(1.0, float(d.get("nhanh") or 1.3)))
    noi = nix(d["noi"]) if d.get("noi") else None
    if noi and not noi.is_absolute():
        loi("Cần đường dẫn thư mục đầy đủ, ví dụ D:\\Video.")
    pd = can_dich(" ".join(x["text"] for x in doan), chung["giong"], d.get("dich"), p)
    dau = hashlib.md5(b + json.dumps([p, chung["giong"], chung["moc"], chung["toc_do"], chung["ch"], kieu, nhanh, str(noi or "")] + ["dich"] * bool(pd), sort_keys=True).encode()).hexdigest()
    if d.get("bo_qua"):         # chạy tự động nhiều lần: file nào có kết quả hoặc đang xếp hàng thì thôi
        for x in cac_bai():
            if x["dau"] == dau and (x["trang_thai"] in ("cho", "dang_doc") or x["trang_thai"] == "xong" and Path(x["ra"].get("mp3", "/khong")).is_file()):
                return {**x, "bo_qua": x["trang_thai"] == "xong"}
            if x["dau"] == dau and x["trang_thai"] in ("dung", "loi"):      # lần trước dở: đọc tiếp bài đó
                doc_lai(x["ma"], {}); return BAI[x["giong"], x["ma"]]
    v = MAY.them(dict(chung, hat={}, loai="phu_de", ten=ten_sach(Path(p).stem) or "phu de", chu=phu_de.lien(doan) if kieu == "lien" else "\n".join(x["text"] for x in doan), doan=doan, kieu=kieu, nhanh=nhanh,
                      noi=str(noi) if noi else "", lo=lo, dau=dau, **({"phien_dich": pd} if pd else {})))
    return gon_bai(v)


def can_dich(chu, giong, cach, ten):
    """Phụ đề khác tiếng với giọng thì phải dịch trước. cach: "khong" = đọc nguyên văn. Trả về None nếu không cần dịch."""
    nguon, dich = D.tieng_gi(chu), T.cua(CAC / giong)[0]
    if cach == "khong" or nguon == dich or not nguon and not D.san_sang():      # không đoán được tiếng gì mà cũng chưa có máy dịch: cứ đọc như trước nay
        return None
    if not D.san_sang():
        loi(f"{ten}: phụ đề này là {T.CAC_TIENG[nguon][0].replace('T', 't', 1)}, còn giọng nói {T.CAC_TIENG[dich][0].replace('T', 't', 1)}. Vào Cài đặt, mục Dịch phụ đề để chọn máy dịch (Claude, Codex, Gemini, DeepSeek), hoặc chọn “Đọc nguyên văn”.")
    return dict(nguon=nguon, dich=dich, xong=False)


def ten_lo(t=""):
    return ten_sach(t, 60) or time.strftime("%d-%m %Hh%M")


@app.put("/api/phu_de/{ten}")
async def gui_phu_de(ten: str, rq: Request):
    """Giao diện gửi nội dung một file, cài đặt nằm trong địa chỉ (?giong=...&cau_hinh=...&toc_do=...&kieu=...&nhanh=...&lo=...)."""
    d, b = dict(rq.query_params), bytearray()
    async for k in rq.stream():
        b += k
        if len(b) > 20_000_000:
            loi(f"{ten}: file quá lớn, không giống phụ đề.", 413)
    b = bytes(b)
    return await asyncio.to_thread(lambda: tra_bai(tao_phu_de(b, ten, d, ten_lo(d.get("lo")), nhan_chung(d))))


@app.post("/api/phu_de")
def nhan_phu_de(d: dict = Body()):
    """Cho script và AI: {"file": [đường dẫn file hoặc thư mục], giong, cau_hinh, toc_do, kieu, nhanh, noi, lam_lai}. File đã làm rồi thì bỏ qua."""
    chung, ds, hong = nhan_chung(d), [], []
    for x in [d["file"]] if isinstance(d.get("file"), str) else d.get("file") or []:
        p = nix(x)
        if p.is_dir():
            ds += sorted(f for f in p.rglob("*") if f.suffix.lower() in phu_de.DUOI and f.is_file() and not f.stem.endswith("(khớp giọng)"))
        elif p.is_file():
            ds.append(p)
        else:
            hong.append(dict(file=str(x), loi="Không thấy file này."))
    if not ds and not hong:
        loi("Không thấy file phụ đề nào.")
    lo, ra = ten_lo(d.get("lo")), []
    for p in ds:
        try:
            if p.stat().st_size > 20_000_000:
                raise ValueError("File quá lớn, không giống phụ đề.")
            ra.append({**tra_bai(tao_phu_de(p.read_bytes(), p.name, {**d, "bo_qua": not d.get("lam_lai")}, lo, dict(chung))), "file": win(p)})
        except (HTTPException, OSError, ValueError, OverflowError) as e:
            hong.append(dict(file=win(p), loi=getattr(e, "detail", None) or str(e)))
    return dict(bai=ra, hong=hong)


def tra_bai(x):
    """Tóm tắt một bài phụ đề để hiện ra; bài đang đọc thì kèm tiến độ."""
    v = MAY.viec.get(x["ma"]) if x["trang_thai"] in ("cho", "dang_doc") else None
    r = {k: x.get(k) for k in ("ma", "giong", "ten", "lo", "trang_thai", "loi", "dai", "n", "luu_y", "luc", "ten_ch", "bo_qua")}
    if v and v["trang_thai"] == "dang_doc":
        r.update(xong=len(v.get("xong", [])), n=len(v.get("cau", [])), ghep=bool(v.get("ghep")))
    elif v and not (v.get("phien_dich") or {}).get("xong", True):
        r.update(dich=v.get("dich_tien") or [0, len(v["doan"])], n=len(v["doan"]))
    elif v and "chuan_bi" in v:
        r.update(chuan_bi=v["chuan_bi"], n=len(v["doan"]))
    r["ra"] = {a: win(b) for a, b in x["ra"].items()}
    return r


@app.get("/api/phu_de")
def ds_phu_de(ma: str = ""):
    """ma: chỉ lấy các bài này (cách nhau bằng dấu phẩy)."""
    m = set(filter(None, ma.split(",")))
    ds = sorted((x for x in cac_bai() if x["loai"] == "phu_de" and (not m or x["ma"] in m)), key=lambda x: -(x["tao"] or x["luc"]))
    return [tra_bai(x) for x in ds[:1000]]


@app.post("/api/phu_de/dung")
def dung_phu_de():
    for v in list(MAY.viec.values()):
        if v["loai"] == "phu_de" and v["trang_thai"] in ("cho", "dang_doc"):
            dung_bai(v)
    return {}


@app.post("/api/phu_de/tiep")
def tiep_phu_de():
    """Đọc tiếp mọi bài phụ đề đã dừng hoặc bị lỗi."""
    if TRAIN.dang():
        loi("Máy đang tạo giọng. Hãy tạm dừng việc đó rồi đọc.", 409)
    for x in sorted((x for x in cac_bai() if x["loai"] == "phu_de" and x["trang_thai"] in ("dung", "loi")), key=lambda x: x["tao"] or 0):
        doc_lai(x["ma"], {})
    return {}


def dung_bai(v):
    v["dung"] = True
    if v["trang_thai"] == "cho":        # chưa tới lượt: dừng luôn, khỏi chờ bài trước xong
        MAY._cap_nhat(v, trang_thai="dung")


@app.get("/api/viec/{ma}")
async def xem(ma: str, cho: float = 0, gon: bool = False):
    """cho: giữ kết nối tối đa ngần ấy giây cho tới khi xong (MCP dùng). gon: không kèm bài gốc, cho cửa sổ hỏi liên tục đỡ nặng."""
    v, het = MAY.tim(ma), time.time() + min(cho, 100)
    while v["trang_thai"] in ("cho", "dang_doc") and time.time() < het:
        await asyncio.sleep(0.2)
    r = tom_tat(v)
    if gon:
        r.pop("chu", None)
    return r


@app.post("/api/viec/{ma}/dung")
def dung_doc(ma: str):
    dung_bai(MAY.tim(ma)); return {}


@app.post("/api/viec/{ma}/bo")
def bo_bai(ma: str):
    """Bỏ hẳn một bài đọc dở khỏi danh sách. Các câu đã đọc của nó sẽ được dọn; file kết quả (nếu có) không bị đụng tới."""
    v = MAY.tim(ma)
    if v["trang_thai"] not in ("dung", "loi"):
        loi("Chỉ bỏ được bài đã dừng hoặc bị lỗi.", 409)
    with MAY.khoa:
        (CAC / v["giong"] / "TIEN_DO/doc" / f"{ma}.json").unlink(missing_ok=True); BAI.pop((v["giong"], ma), None); MAY.viec.pop(ma, None); MUC_LUC[0] = 0.0
    doi_doc.bo_giu(ma); return {}


@app.post("/api/viec/{ma}/doc_lai")
def doc_lai(ma: str, d: dict = Body()):
    """Đọc lại một câu (cach khác), hoặc cả bài nếu trước đó bị dừng/lỗi. {"cau": số, "chu": chữ mới (nếu muốn sửa)}"""
    v = MAY.tim(ma)
    if v["trang_thai"] in ("cho", "dang_doc"):
        loi("Bài này đang đọc.", 409)
    if TRAIN.dang():
        loi("Máy đang tạo giọng. Hãy tạm dừng việc đó rồi đọc.", 409)
    if d.get("cau") is not None:
        i = int(d["cau"])
        if not 0 <= i < len(v.get("cau", [])):
            loi("Không có câu này.")
        moi = str(d.get("chu") or "").strip()
        if moi and moi != v["cau"][i]:
            if not re.search(r"\w", moi):
                loi("Câu mới không có chữ.")
            v["cau"][i], v["doc"][i] = " ".join(moi.split()), None       # tới lượt đọc mới đổi số và chữ viết tắt
        else:
            v["hat"][str(i)] = v["hat"].get(str(i), 666) + 1
    for k in ("dung", "thu_lai", "tam"):
        v.pop(k, None)
    v["loi"] = ""; v["luc"] = time.time(); MAY._cap_nhat(v, trang_thai="cho"); MAY.xep(v)
    return tom_tat(v)


@app.post("/api/viec/{ma}/cau_hinh")
def doi_cau_hinh(ma: str, d: dict = Body()):
    """Làm lại bài đã đọc bằng cấu hình khác. Chỉ đổi phần chỉnh âm thì không phải đọc lại."""
    v = MAY.tim(ma)
    if v["trang_thai"] in ("cho", "dang_doc"):
        loi("Bài này đang đọc.", 409)
    moi = nhan_chung({"giong": v["giong"], "cau_hinh": d.get("cau_hinh")})
    for k in ("dung", "tam", "con_chu"):
        v.pop(k, None)
    v.update(ch=moi["ch"], ten_ch=moi["ten_ch"], moc=moi["moc"], xong=[], loi="", luc=time.time()); v.pop("file", None)
    MAY._cap_nhat(v, trang_thai="cho"); MAY.xep(v)
    return tom_tat(v)


@app.get("/api/viec/{ma}/cau/{i}")
def nghe_cau(ma: str, i: int):
    v = MAY.tim(ma)
    if i not in v.get("xong", []) or not v.get("file"):
        loi("Câu này chưa đọc xong.", 404)
    return FileResponse(v["file"][i], media_type="audio/wav")


@app.get("/api/viec/{ma}/file/{loai}")
def tai(ma: str, loai: str):
    v = MAY.tim(ma); p = v.get("ra", {}).get(loai)
    if not p or not Path(p).is_file():
        loi("File này đã bị xóa hoặc chuyển đi.", 404)
    return FileResponse(p)


@app.get("/api/lich_su")
def lich_su(giong: str = ""):
    ds = [{a: v[a] for a in ("ma", "loai", "giong", "ten", "trang_thai", "dai", "luc")} for v in cac_bai() if v["loai"] != "phu_de" and not v.get("du_an") and (not giong or v["giong"] == giong)]
    return sorted(ds, key=lambda x: -x["luc"])[:100]


# ---------- Giọng ----------
def ten_moi(ten, g=None):
    """Tên giọng dùng được không. g: giọng đang đổi tên, khi đó chỉ đổi chữ hoa chữ thường cũng được."""
    ten = " ".join(str(ten or "").split())
    if not TEN.match(ten) or ten != ten.rstrip(" ."):
        loi("Tên chỉ được có chữ, số, khoảng trắng, dấu - và _ (tối đa 40 ký tự).")
    if (CAC / ten).exists() and not (g and ten.lower() == g.name.lower()):
        loi("Tên này đã có rồi, hãy chọn tên khác.")
    return ten


def quen(ten):
    """Giọng vừa đổi tên hoặc bị xóa: bỏ những gì đang nhớ theo tên cũ, lần sau đọc lại từ ổ đĩa."""
    for ma, v in list(MAY.viec.items()):
        if v["giong"] == ten:
            MAY.viec.pop(ma, None)
    for k in [k for k in list(BAI) if k[0] == ten]:
        BAI.pop(k, None)
    TAI.viec.pop(ten, None); MUC_LUC[0] = 0.0


def tao_thu_muc(ten):
    ten = ten_moi(ten)
    for x in ("VIDEO", "MODEL", "TIEN_DO/doc"):
        (CAC / ten / x).mkdir(parents=True)
    return CAC / ten


@app.post("/api/giong")
def tao_giong(d: dict = Body()):
    """tieng: "" = tiếng Việt, hoặc "<mã>|<tên mô hình trong MO_HINH>"."""
    ma, _, m = str(d.get("tieng") or "").partition("|")
    if ma and not any(x["ten"] == m and ma in x["tieng"] for x in T.cac_mo_hinh()):
        loi("Không dùng được mô hình này. Hãy xem lại mục Cài đặt.")
    g = tao_thu_muc(d.get("ten"))
    if ma:
        ghi_json(g / "MODEL/tieng.json", dict(ma=ma, mo_hinh=m))
    return {"ten": g.name}


async def nhan_file(rq, dich, toi_da=50e9):
    dai = rq.headers.get("content-length", ""); tam = dich.with_name(dich.name + ".dang_chep")
    if not dai.isdigit() or int(dai) > toi_da:
        loi("File quá lớn.", 413)
    if shutil.disk_usage(dich.parent).free < int(dai) + 2e9:
        loi("Ổ đĩa sắp đầy, hãy dọn bớt rồi thử lại.")
    try:
        with open(tam, "wb") as f:
            gom = bytearray()         # ghi từng mẩu nhỏ sang ổ Windows rất chậm nên gom 4 MB một lần
            async for k in rq.stream():
                gom += k
                if len(gom) >= 1 << 22:
                    await asyncio.to_thread(f.write, gom); gom = bytearray()
            await asyncio.to_thread(f.write, gom)
        if tam.stat().st_size != int(dai):
            loi("Chép chưa trọn file, hãy thử lại.")
        os.replace(tam, dich)
    finally:
        tam.unlink(missing_ok=True)


@app.put("/api/giong/{ten}/video/{file}")
async def them_video(ten: str, file: str, rq: Request):
    g = thu_muc(ten)
    if "/" in file or "\\" in file or Path(file).suffix.lower() not in CO_TIENG:
        loi(f"{file}: không phải file âm thanh hay video.")
    if (g / "TIEN_DO/train/train.tsv").exists():
        loi("Giọng này đã chốt dữ liệu. Hãy bấm Sửa rồi chọn làm lại từ khâu chọn file, hoặc tạo bản mới.")
    (g / "VIDEO").mkdir(exist_ok=True)
    dich = chua_trung(g / "VIDEO" / file); await nhan_file(rq, dich)
    if await asyncio.to_thread(do_file, dich) < 0:
        dich.unlink(missing_ok=True); loi(f"{file}: file này không có tiếng.")
    return {}


@app.post("/api/giong/{ten}/chon")
def chon_moc(ten: str, d: dict = Body()):
    g = thu_muc(ten); moc, _ = noi_model(g, d.get("moc"))
    if moc == "goc":
        loi("Hãy chọn một bản đã train.")
    (g / "MODEL/chon.txt").write_text(moc); return {}


@app.get("/api/giong/{ten}/thu/{file}")
def nghe_thu(ten: str, file: str):
    p = thu_muc(ten) / "NGHE_THU" / file
    if not re.fullmatch(r"[012]_\w+\.wav", file) or not p.is_file():
        loi("Không có file này.", 404)
    return FileResponse(p)


@app.post("/api/giong/{ten}/train")
def bat_dau_train(ten: str, d: dict = Body({})):
    """d: {"buoc": số bước train, "phut": số phút giọng rõ cần gom}. Chỉ đổi được khi dữ liệu train chưa chốt."""
    g = thu_muc(ten)
    if TRAIN.dang():
        loi("Máy đang bận tạo giọng rồi.", 409)
    if not moc_chon(g) and not any(f.suffix.lower() in CO_TIENG for f in (g / "VIDEO").glob("*")):
        loi("Chưa có file nào. Hãy kéo video hoặc file âm thanh vào trước.")
    cu = doc_json(g / "TIEN_DO/tien_do_train.json", {})
    trong = shutil.disk_usage(GOC).free / 1e9
    if trong < 15:
        loi(f"Ổ đĩa chỉ còn {trong:.0f} GB trống, cần ít nhất 15 GB.")
    if not (g / "TIEN_DO/train/train.tsv").exists():
        ts = thong_so(g)
        ts = {k: d.get(k) if d.get(k) in cac else ts[k] for k, cac in (("buoc", BUOC), ("phut", PHUT))}
        (g / "TIEN_DO/train").mkdir(parents=True, exist_ok=True); ghi_json(g / "TIEN_DO/train/thong_so.json", ts)
    ghi_json(g / "TIEN_DO/tien_do_train.json", dict(buoc=cu.get("buoc") or 1, xong=cu.get("xong") or 0, tong=cu.get("tong") or 0, chu="Đang khởi động...", trang_thai="dang_chay", luc=int(time.time())))
    TRAIN.vua_bam = (ten, time.time()); MAY.hang.put(("nha", None))
    ps("goi_nen.ps1", "-Viec", "train", "-Giong", ten); return {}


@app.post("/api/train/dung")
def dung_train():
    ten = TRAIN.dang(); TRAIN.vua_bam = ("", 0.0)
    # gỡ lệnh tự chạy lại khi đăng nhập, rồi mới dừng
    subprocess.run(["reg.exe", "delete", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", "/v", "GiongDocDangChay", "/f"], capture_output=True, cwd="/mnt/c")
    subprocess.run(["bash", str(MA / "viec.sh"), "dung"], capture_output=True)
    if ten and ten != "?":
        p = CAC / ten / "TIEN_DO/tien_do_train.json"
        ghi_json(p, {**doc_json(p, {}), "trang_thai": "dung", "chu": "Đã tạm dừng. Phần đã làm được giữ nguyên, bấm Chạy tiếp để làm tiếp."})
    return {}


@app.put("/api/mo_hinh/{file}")
async def them_mo_hinh(file: str, rq: Request, dau: int = 0):
    """Nhận từng file mô hình người dùng đã tải. Tên kiểu "model (1).pt" cũng nhận."""
    ten = {".pt": "model.pt", ".json": "model.json", ".txt": "tokens.txt"}.get(Path(file).suffix.lower())
    if not ten:
        loi(f"{file}: không phải file mô hình.")
    if dau:
        shutil.rmtree(T.NHAN, ignore_errors=True)
    T.NHAN.mkdir(parents=True, exist_ok=True)
    await nhan_file(rq, T.NHAN / ten, 10e9); return {}


@app.post("/api/mo_hinh")
def xong_mo_hinh():
    try:
        ten, co = T.nhan_xong(chua_trung)
    except ValueError as e:
        loi(str(e))
    return {"ten": ten, "co": co}


@app.post("/api/mo")
def mo(d: dict = Body()):
    """Mở thư mục/nhật ký bằng Windows."""
    cai = d.get("cai")
    if cai == "bai":
        ra = MAY.tim(d["ma"]).get("ra", {}); p = Path(ra.get("mp3") or ra.get("video") or "")
        if not p.is_file():
            loi("File này đã bị xóa hoặc chuyển đi.", 404)
        subprocess.Popen(["explorer.exe", "/select,", win(p)], cwd="/mnt/c"); return {}
    if cai == "ket_qua":
        p = KQ / thu_muc(d["giong"]).name; p.mkdir(parents=True, exist_ok=True)
    elif cai == "phu_de":
        p = KQ / thu_muc(d["giong"]).name / "PHU_DE"; p.mkdir(parents=True, exist_ok=True)
    elif cai == "mo_hinh":
        p = T.KHO; p.mkdir(exist_ok=True)
    else:
        p = thu_muc(d["giong"]) / {"video": "VIDEO", "nhat_ky": "TIEN_DO/nhat_ky.txt"}[cai]
    if not p.exists():
        loi("Chưa có gì để mở.")
    subprocess.Popen(["explorer.exe", win(p)], cwd="/mnt/c"); return {}


# ---------- Chia sẻ ----------
def tai_ve(ten):
    """Thư mục Downloads của người dùng Windows."""
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;(New-Object -ComObject Shell.Application).Namespace('shell:Downloads').Self.Path"],
                       capture_output=True, cwd="/mnt/c").stdout.decode("utf-8", "ignore").strip()
    d = nix(r) if r else GOC
    return chua_trung((d if d.is_dir() else GOC) / ten)


def nen(dich, cap, kieu):
    def muc(ten):
        i = zipfile.ZipInfo(ten, time.localtime()[:6]); i.compress_type = kieu; return i

    tam, dem = dich.with_name(dich.name + ".tam"), W / "tam" / f"nen_{uuid.uuid4().hex}"     # ghi từng mẩu nhỏ sang ổ Windows rất chậm nên nén ở ổ Linux trước
    dem.parent.mkdir(exist_ok=True)
    try:
        with zipfile.ZipFile(dem, "w", kieu) as z:
            for nguon, ten in cap:
                with open(nguon, "rb") as a, z.open(muc(ten), "w", force_zip64=True) as b:
                    shutil.copyfileobj(a, b, 1 << 23)
        with open(dem, "rb") as a, open(tam, "wb") as b:
            shutil.copyfileobj(a, b, 1 << 23)
        os.replace(tam, dich)
    finally:
        tam.unlink(missing_ok=True); dem.unlink(missing_ok=True)
    subprocess.Popen(["explorer.exe", "/select,", win(dich)], cwd="/mnt/c")
    return {"file": win(dich)}


@app.post("/api/giong/{ten}/xuat")
def xuat(ten: str):
    m = thu_muc(ten) / "MODEL"; c = moc_chon(m.parent)
    if not c:
        loi("Giọng này chưa train xong nên chưa xuất được.")
    return nen(tai_ve(f"Giong - {ten}.zip"), [(m / x, x) for x in ("mau.wav", "mau.txt", "chon.txt", "tieng.json") if (m / x).exists()] + [(p, f"{c}/{p.name}") for p in (m / c).iterdir()] + PT.de_xuat(m.parent), zipfile.ZIP_STORED)


@app.put("/api/nhap/{ten}")
async def nhap(ten: str, rq: Request):
    tam = W / "tam" / f"nhap_{uuid.uuid4().hex}.zip"; tam.parent.mkdir(exist_ok=True)
    await nhan_file(rq, tam, 6e9)

    def bung():
        try:
            z = zipfile.ZipFile(tam)
        except zipfile.BadZipFile:
            loi("File này không phải file zip.")
        with z:
            # chỉ lấy đúng các file của một giọng, bỏ qua mọi thứ khác trong zip
            n = {i.filename.replace("\\", "/"): i for i in z.infolist()}
            n = {k: i for k, i in n.items() if re.fullmatch(r"mau\.(wav|txt)|chon\.txt|tieng\.json|\d+/(checkpoint-\d+\.pt|model\.json|config\.json|tokens\.txt)", k) or PT.nhan_duoc(k)}
            if not {"mau.wav", "mau.txt", "chon.txt"} <= n.keys() or not any(k.endswith(".pt") for k in n):
                loi("File này không phải giọng được xuất từ chương trình.")
            if sum(i.file_size for i in n.values()) > 5e9:
                loi("File quá lớn, không giống một giọng.")
            g = tao_thu_muc(ten)
            for k, i in sorted(n.items(), key=lambda x: x[0] == "mau.txt"):     # mau.txt sau cùng = dấu đã sẵn sàng
                p = (g if k.startswith("PHONG_THU/") else g / "MODEL") / k; p.parent.mkdir(parents=True, exist_ok=True)
                with z.open(i) as a, open(p, "wb") as b:
                    shutil.copyfileobj(a, b, 1 << 20)
            (g / "TIEN_DO/xong").touch()
            ghi_json(g / "TIEN_DO/tien_do_train.json", dict(buoc=5, xong=1, tong=1, chu="Giọng đã sẵn sàng.", trang_thai="xong", luc=int(time.time())))
    try:
        await asyncio.to_thread(bung)
    finally:
        tam.unlink(missing_ok=True)
    return {"ten": ten}


@app.post("/api/dong_goi")
def dong_goi():
    """Phần mềm không kèm giọng/video của ai."""
    T = "Voice2Voice Studio"
    ds = [(GOC / x, f"{T}/{x}") for x in ("BAM_VAO_DAY.bat", "DOC_PHU_DE.bat", "SUA_LOI.bat", "HUONG_DAN.html", "README.md", "VERSION", "LICENSE-MIT", "LICENSE-APACHE") if (GOC / x).exists()]
    for t in ("linux", "cua_so", "web"):
        ds += [(p, f"{T}/he_thong/{t}/{p.name}") for p in (GOC / "he_thong" / t).iterdir() if p.is_file()]
    ds += [(GOC / "he_thong" / x, f"{T}/he_thong/{x}") for x in ("chinh.ps1", "CAU_TRUC.md")]
    return nen(tai_ve(f"voice2voice-studio-v{BAN or 0}.zip"), ds, zipfile.ZIP_DEFLATED)


@app.post("/api/ket_noi")
def ket_noi(d: dict = Body()):
    """Tự thêm MCP vào Claude Code / Codex trên Windows."""
    if d.get("app") not in ("claude", "codex"):
        loi("Chưa hỗ trợ ứng dụng này.")
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", win(GOC / "he_thong/cua_so/ket_noi_ai.ps1"), "-App", d["app"]],
                       capture_output=True, cwd="/mnt/c")
    chu = r.stdout.decode("utf-8", "ignore").strip()
    if r.returncode:
        loi(chu[-300:] or "Chưa kết nối được.")
    return {"chu": chu}


# ---------- Bộ nhớ, đóng cửa sổ, tắt ----------
class Canh:
    """Đếm cửa sổ đang mở. Đóng hết cửa sổ: không có việc thì tắt sau 30 giây, đang có việc thì hỏi người dùng (hoi_tat.ps1)."""
    so, goi, cho_hoi = 0, 0, False      # goi: số lệnh đang chạy dở (đang xuất giọng, nhận file...)

    def __init__(self):
        self.luc_dong = self.luc_ban = time.monotonic(); self.luc_ai = -1e9        # chưa có AI nào gọi

    def viec(self):
        return bool(MAY.dang_doc() or MAY.dang_lam or not MAY.hang.empty() or self.goi or PT.ban() or TAI.ban() or DICH_CHU.ban() or DA.ban() or TRAIN.dang())

    def chay(self):
        while True:
            time.sleep(2)
            try:
                nay = time.monotonic()
                if self.so or not self.cho_hoi and api_openai.cai()["luon"]:       # bật "API luôn sẵn sàng" thì chạy mãi; mô hình vẫn tự gỡ khi rảnh
                    continue
                if self.viec():
                    self.luc_ban = nay
                    if self.cho_hoi and nay - self.luc_dong > 3 and (MAY.dang_doc() or DA.ban()):
                        self.cho_hoi = False; ps("hoi_tat.ps1")
                    continue
                cho_ai = max(1, CAI["nghi"] if CAI["nghi"] >= 0 else 5) * 60         # AI hay gọi vài lần liền nhau, tắt vội thì lần nào cũng phải mở lại
                if nay - max(self.luc_dong, self.luc_ban) > 30 and nay - self.luc_ai > cho_ai:
                    print("Khong con cua so va viec nao: tu tat", flush=True); thoat()
            except Exception:
                traceback.print_exc()


CANH = Canh()


def thoat(dung=False):
    """dung: người dùng chọn dừng, lần sau mở lên thì hỏi có làm tiếp không. Không thì bài dở tự đọc tiếp khi mở lại."""
    with MAY.khoa:          # giữ khóa tới lúc thoát để luồng đọc không ghi đè trạng thái
        if dung:
            for v in MAY.dang_doc():
                if not v.get("du_an"):         # dự án lồng tiếng tự làm tiếp khi mở lại
                    MAY._cap_nhat(v, trang_thai="dung", tam=True)
        for t in MAY.doi.tho:
            t.tat()
        DA.tat(); subprocess.run(["pkill", "-9", "-P", str(os.getpid()), "ffmpeg"])
        os._exit(0)


@app.get("/api/cua_so")
async def cua_so():
    """Mỗi cửa sổ giữ một đường nối này. Đứt là cửa sổ đã đóng."""
    async def nhip():
        CANH.so += 1; CANH.cho_hoi = True
        try:
            while True:
                yield ": \n\n"; await asyncio.sleep(2)
        finally:
            CANH.so -= 1; CANH.luc_dong = time.monotonic()
    return StreamingResponse(nhip(), media_type="text/event-stream")


@app.post("/api/tat")
def tat(d: dict = Body({})):
    """cach: "ngay" = dừng việc, lần sau làm tiếp; "xong" = làm cho xong rồi tự tắt (khi cửa sổ đã đóng); bỏ trống = tắt luôn, mở lại thì tự làm tiếp."""
    if d.get("cach") == "xong":
        CANH.cho_hoi = False; return {}
    if TRAIN.dang():
        loi("Đang tạo giọng, hãy tạm dừng trước khi tắt.", 409)
    threading.Timer(0.5, thoat, [d.get("cach") == "ngay"]).start(); return {}


@app.post("/api/nha")
def nha():
    if MAY.dang_lam:
        loi("Máy đang đọc nên chưa gỡ được. Hãy bấm Dừng trước, hoặc chờ đọc xong máy tự gỡ.", 409)
    MAY.hang.put(("nha", None)); return {}


@app.post("/api/nhanh")
def nhanh(d: dict = Body()):
    """Thử chạy nhiều bản cùng lúc cho các việc đang xếp hàng."""
    MAY.nhanh = bool(d.get("bat")); MAY.doi.do = None; return {}


@app.post("/api/lam_tiep")
def lam_tiep(d: dict = Body({})):
    """Các bài người dùng đã dừng lúc tắt phần mềm. bo: để đó, không hỏi nữa (vẫn bấm Đọc tiếp từng bài được)."""
    if not d.get("bo") and TRAIN.dang():
        loi("Máy đang tạo giọng. Hãy tạm dừng việc đó rồi đọc.", 409)
    for x in sorted((x for x in cac_bai() if x.get("tam")), key=lambda x: x["tao"] or 0):
        if d.get("bo"):
            MAY._cap_nhat(MAY.tim(x["ma"]), tam=False)
        else:
            doc_lai(x["ma"], {})
    return {}


@app.get("/api/cai_dat")
def xem_cai_dat():
    return dict(nghi=CAI["nghi"], nhanh=CAI["nhanh"], cac_nghi=NGHI, vram=CAI["vram"].get("vi", 0), khac=[{**m, "tieng": [[t, T.CAC_TIENG[t][0]] for t in m["tieng"]], "vram": CAI["vram"].get(m["ten"], 0)} for m in T.cac_mo_hinh()], kho=win(T.KHO), toc=CAI["toc"], mo_hinh=MAY.mo_hinh())


@app.post("/api/cai_dat")
def dat_cai_dat(d: dict = Body()):
    if d.get("nghi") in NGHI:
        luu_cai(nghi=d["nghi"])
    if "nhanh" in d:
        luu_cai(nhanh=bool(d["nhanh"]))
    return xem_cai_dat()


@app.get("/api/bo_nho")
def bo_nho():
    """Bộ nhớ card và RAM theo Windows, xem được cả khi chưa nạp mô hình."""
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", win(GOC / "he_thong/cua_so/bo_nho.ps1")], capture_output=True, cwd="/mnt/c", timeout=30)
    try:
        return json.loads(r.stdout.decode("utf-8", "ignore"))
    except ValueError:
        return {}


class DichChu:
    """Nút Dịch ở mục Đọc. Bài dài mất vài phút nên chạy nền, cửa sổ hỏi tiến độ."""
    def __init__(self):
        self.viec = {}

    def ban(self):
        return any(x["trang_thai"] == "dang" for x in list(self.viec.values()))

    def them(self, chu, ma_tieng):
        if self.ban():
            loi("Đang dịch bài trước, chờ chút rồi thử lại.", 409)
        ma = uuid.uuid4().hex[:12]; x = dict(trang_thai="dang", xong=0, tong=0, chu="", loi="", dung=False); self.viec = {ma: x}

        def lam():
            try:
                x["chu"] = D.dich_chu(chu, ma_tieng, dung=lambda: x["dung"], bao=lambda a, b: x.update(xong=a, tong=b)); x["trang_thai"] = "xong"
            except Exception as e:
                x.update(trang_thai="loi", loi="Đã dừng." if isinstance(e, D.Ngung) else str(e))
        threading.Thread(target=lam, daemon=True).start(); return ma


DICH_CHU = DichChu()


@app.post("/api/dich")
def dich_chu(d: dict = Body()):
    chu = str(d.get("chu") or "").strip()
    if not re.search(r"\w", chu) or len(chu) > 300_000:
        loi("Hãy nhập chữ cần dịch (tối đa 300.000 ký tự).")
    if not D.san_sang():
        loi("Chưa chọn máy dịch. Vào Cài đặt, mục Dịch phụ đề để chọn Claude, Codex, Gemini hoặc DeepSeek.")
    return {"ma": DICH_CHU.them(chu, T.cua(thu_muc(d.get("giong")))[0])}


@app.get("/api/dich/{ma}")
def xem_dich(ma: str):
    return DICH_CHU.viec.get(ma) or loi("Không còn bản dịch này.", 404)


@app.post("/api/dich/{ma}/dung")
def dung_dich(ma: str):
    xem_dich(ma)["dung"] = True; return {}


@app.get("/api/may_dich")
def xem_may_dich():
    return D.xem()


@app.post("/api/may_dich")
def dat_may_dich(d: dict = Body()):
    try:
        return D.luu(d)
    except D.LoiDich as e:
        loi(str(e))


@app.post("/api/may_dich/thu")
def thu_may_dich():
    """Dịch thử một câu, để biết máy dịch đã chạy được."""
    t0 = time.time()
    try:
        ra = D.thu()
    except D.LoiDich as e:
        loi(str(e))
    return dict(chu=ra, giay=round(time.time() - t0, 1))


@app.get("/api/may_dich/model")
def model_may_dich():
    try:
        return D.cac_model()
    except D.LoiDich as e:
        loi(str(e))


PT = am_mau.PhongThu(app, MAY, SimpleNamespace(loi=loi, thu_muc=thu_muc, ghi_json=ghi_json, doc_json=doc_json, nhan_file=nhan_file, cac_moc=cac_moc, noi_model=noi_model,
                                               W=W, CAC=CAC, TEN=TEN, TRAIN=TRAIN))
TAI = tai_link.TaiLink(app, SimpleNamespace(loi=loi, thu_muc=thu_muc, ghi_json=ghi_json, doc_json=doc_json, ten_sach=ten_sach, CAC=CAC, GOC=GOC, train=lambda ten: bat_dau_train(ten, {})))
SUA = sua_giong.SuaGiong(app, SimpleNamespace(loi=loi, thu_muc=thu_muc, ghi_json=ghi_json, doc_json=doc_json, chua_trung=chua_trung, thong_so=thong_so, ten_moi=ten_moi, tao_thu_muc=tao_thu_muc, quen=quen,
                                              CAC=CAC, KQ=KQ, GOC=GOC, TEN=TEN, TRAIN=TRAIN, MAY=MAY, BUOC=BUOC, CO_TIENG=CO_TIENG, TAI=lambda: TAI, PT=lambda: PT))
DA = du_an.DuAn(app, MAY, SimpleNamespace(loi=loi, thu_muc=thu_muc, ghi_json=ghi_json, doc_json=doc_json, chua_trung=chua_trung, ten_sach=ten_sach, nhan_file=nhan_file, ghi_srt=ghi_srt, win=win, nix=nix, gan_nhat=giong_gan_nhat,
                                          dung_bai=dung_bai, bo_bai=bo_bai, doc_lai=doc_lai, nhan_giong=lambda p: nhan_chung(dict(giong=p["giong"], cau_hinh=p["cau_hinh"])), GOC=GOC, TRAIN=TRAIN))
API = api_openai.Api(app, MAY, SimpleNamespace(loi=loi, nhan_chung=nhan_chung, noi_model=noi_model, gan_nhat=giong_gan_nhat, ten_cu=lambda t: sua_giong.theo_ten_cu(SUA.H, t), win=win, CAC=CAC, GOC=GOC, BAN=BAN, TEN=TEN, PT=lambda: PT))
app.mount("/", StaticFiles(directory=GOC / "he_thong/web", html=True))

if __name__ == "__main__":
    khoa = open(W / ".khoa_may_chu", "a")
    try:
        fcntl.flock(khoa, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("May chu da chay san.")
    CAC.mkdir(exist_ok=True); KQ.mkdir(exist_ok=True)
    try:
        chuyen_ket_qua()
    except OSError:
        traceback.print_exc()
    try:
        SUA.lam_do()
    except (OSError, ValueError):
        traceback.print_exc()
    CAI.update(doc_json(CAC / "cai_dat.json") or {})
    # lệnh mở MCP nằm ở chỗ cố định, nên dời thư mục phần mềm đi đâu các AI agent vẫn gọi được
    (W / "mcp.sh").write_text(f'#!/bin/bash\nexport PYTHONDONTWRITEBYTECODE=1\nexec {W}/venv/bin/python "{MA}/mcp_giong.py"\n')
    threading.Thread(target=dat_mui_gio, daemon=True).start()
    threading.Thread(target=MAY.chay, daemon=True).start()
    threading.Thread(target=PT.lam_do, daemon=True).start()
    threading.Thread(target=CANH.chay, daemon=True).start()
    threading.Thread(target=TAI.lam_do, daemon=True).start()
    threading.Thread(target=D.don, daemon=True).start()
    threading.Thread(target=DA.lam_do, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=CONG, log_level="warning")
