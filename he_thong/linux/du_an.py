"""Dự án lồng tiếng (/api/du_an/...): nhiều video nhỏ, mỗi video được tải (nếu là link), nghe chép, dịch, đọc bằng giọng đã chọn, rồi ghép lại thành một video.
DU_AN/<tên>/
  du_an.json        cài đặt và danh sách video, theo thứ tự ghép
  GOC/              video gửi lên hoặc tải về         LOI/<mã>.json   lời chép và bản dịch
  CLIP/             từng video đã lồng tiếng          <tên>.mp4/.srt  bản ghép
Không có bước nào phải nhớ "đang làm tới đâu": _buoc nhìn những gì đã có rồi chọn việc kế tiếp, nên tắt lúc nào cũng làm tiếp được, sửa một câu thì chỉ làm lại video đó.
Các khâu của nhiều video chạy gối nhau: tải, dịch ở mạng; nghe và đọc dùng card."""
import hashlib, json, os, re, shutil, subprocess, sys, threading, time, traceback, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fastapi import Body, Request
import dich as D
import phu_de
import tai_link as TL
import tieng as T

W, MA = Path(os.environ.get("W", "/root/giong")), Path(__file__).resolve().parent
TAM = W / "tam" / "du_an"           # tiếng tách ra để nghe, video tải dở, hình đã chuẩn hóa
HINH = set(".mp4 .m4v .mkv .webm .mov .avi .wmv .flv .3gp .3g2 .mpg .mpeg .ts .mts .m2ts .vob .ogv .asf .rmvb .rm .f4v".split())
CHEP_DUOC = {"h264", "hevc", "av1", "vp9"}         # để nguyên hình được trong file mp4
TOI_DA = 300
MAC = dict(giong="", cau_hinh="", am_goc=0.1, nhanh=1.3, duyet=False, ghep=True)
BUOC = dict(tai="Đang tải", nghe="Đang nghe chép lời", dich="Đang dịch", doc="Đang đọc", cho="Đang chờ", duyet="Chờ bạn xem lời", xong="Xong", loi="Lỗi")


def xem_file(p):
    """Thông tin hình và tiếng của một video. hinh=None nếu không có hình."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_data_hash", "md5", "-show_entries",
                        "stream=codec_type,codec_name,width,height,avg_frame_rate,time_base,pix_fmt,duration,extradata_hash,sample_aspect_ratio:stream_disposition=attached_pic:stream_side_data=rotation:format=duration",
                        "-of", "json", str(p)], capture_output=True, text=True)
    t = json.loads(r.stdout or "{}"); st = t.get("streams", [])
    h = next((s for s in st if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic") and s.get("width")), None)

    def so(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return 0.0
    dai = so((t.get("format") or {}).get("duration"))
    if h:
        h["xoay"] = int(next((so(x["rotation"]) for x in h.get("side_data_list", []) if "rotation" in x), 0)) % 360
        if not dai:         # video quay từ trình duyệt không ghi độ dài: đọc hết để lấy giờ của khung cuối
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
            dai = max((so(x.strip(",")) for x in r.stdout.split()), default=0.0)
    return dict(hinh=h, tieng=any(s.get("codec_type") == "audio" for s in st), dai=dai, dai_hinh=so((h or {}).get("duration")) or dai)


class Dung(Exception):
    """Người dùng bấm dừng, hoặc bỏ video này."""


class MayNghe:
    """Giữ tiến trình nghe_video.py trong lúc còn video phải nghe."""
    def __init__(self):
        self.p, self.khoa = None, threading.Lock()

    def nghe(self, d, bao, dung):
        with self.khoa:
            if not self.p or self.p.poll() is not None:
                self.p = subprocess.Popen([sys.executable, "-W", "ignore", str(MA / "nghe_video.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
            p = self.p; xong = threading.Event()

            def canh():
                while not xong.wait(0.5):
                    if dung():
                        p.kill(); return
            threading.Thread(target=canh, daemon=True).start()
            try:
                p.stdin.write(json.dumps(d) + "\n"); p.stdin.flush()
                for dong in p.stdout:
                    if dong.startswith("PHAN "):
                        bao(float(dong[5:]))
                    elif dong.startswith("XONG"):
                        return
                    elif dong.startswith("LOI"):
                        raise RuntimeError("Chưa nghe chép được: " + dong[4:].strip())
            except OSError:
                pass
            finally:
                xong.set()
            if dung():
                raise Dung
            raise RuntimeError("Phần nghe chép bị ngắt giữa chừng, có thể do thiếu bộ nhớ. Hãy tắt bớt ứng dụng rồi bấm Làm lại, phần đã nghe vẫn còn.")

    def tat(self):
        if self.p and self.p.poll() is None:
            self.p.kill()

    def nghi(self):
        """Hết việc: trả bộ nhớ."""
        if self.p and not self.khoa.locked():
            self.tat(); self.p = None


class DuAn:
    def __init__(self, app, MAY, H):
        self.MAY, self.H, self.kho, self.ds, self.khoa = MAY, H, H.GOC / "DU_AN", {}, threading.RLock()
        self.may_nghe, self.rac, self.bat = MayNghe(), set(), False
        self.nhom = {k: ThreadPoolExecutor(n) for k, n in dict(tai=2, nghe=1, dich=2, ghep=1).items()}
        for cach, duong, f in (("GET", "", self.xem_het), ("POST", "", self.tao), ("POST", "/{ma}", self.sua), ("PUT", "/{ma}/file/{ten}", self.gui), ("POST", "/{ma}/them", self.them), ("POST", "/{ma}/chay", self.chay),
                               ("POST", "/{ma}/dung", self.dung), ("POST", "/{ma}/xoa", self.xoa), ("POST", "/{ma}/mo", self.mo), ("POST", "/{ma}/clip/{c}/bo", self.bo), ("POST", "/{ma}/clip/{c}/lai", self.lai),
                               ("GET", "/{ma}/clip/{c}/loi", self.xem_loi), ("POST", "/{ma}/clip/{c}/loi", self.sua_loi)):
            app.add_api_route("/api/du_an" + duong, f, methods=[cach])

    # ---------- Lưu trữ ----------
    def _ghi(self, p):
        with self.khoa:
            if p.get("_xoa"):
                return
            d = {k: v for k, v in p.items() if k[0] != "_"}; d["ds"] = [{k: v for k, v in c.items() if k[0] != "_"} for c in p["ds"]]
            self.H.ghi_json(p["_k"] / "du_an.json", d)

    def _tim(self, ma):
        return self.ds.get(ma) or self.H.loi("Không có dự án này.", 404)

    def _clip(self, p, ma):
        return next((c for c in p["ds"] if c["id"] == ma), None) or self.H.loi("Video này không còn trong dự án.", 404)

    def _loi(self, p, c):
        """Lời của một video, nhớ sẵn vì mỗi giây phải xem một lần."""
        if "_d" not in c:
            c["_d"] = self.H.doc_json(p["_k"] / "LOI" / f"{c['id']}.json")
        return c["_d"]

    def _ghi_loi(self, p, c, d):
        (p["_k"] / "LOI").mkdir(exist_ok=True); self.H.ghi_json(p["_k"] / "LOI" / f"{c['id']}.json", d); c["_d"] = d

    def lam_do(self):
        """Lúc mở phần mềm: nạp danh sách, việc dở thì làm tiếp."""
        for f in self.kho.glob("*/du_an.json"):
            d = self.H.doc_json(f)
            if isinstance(d, dict) and d.get("ma") and isinstance(d.get("ds"), list):
                self.ds[d["ma"]] = {**MAC, **d, "_k": f.parent}
        for t in TAM.glob("*") if TAM.is_dir() else []:         # đồ tạm của dự án đã xóa, hoặc lâu không đụng tới
            if t.name not in self.ds or not self.ds[t.name].get("chay") and time.time() - t.stat().st_mtime > 3 * 86400:
                shutil.rmtree(t, ignore_errors=True)
        while True:
            time.sleep(1)
            try:
                self._nhip()
            except Exception:
                traceback.print_exc()

    # ---------- Lệnh từ cửa sổ và MCP ----------
    def xem_het(self):
        return [self._tom(p) for p in sorted(list(self.ds.values()), key=lambda p: -p["tao"])]

    def _tom(self, p):
        ds = []
        for c in list(p["ds"]):
            b, phan, chu = self._tinh_trang(p, c)
            ds.append(dict(id=c["id"], ten=c["ten"], dai=c.get("dai"), tt=b, phan=phan, chu=chu, tieng=c.get("tieng", ""), luu_y=c.get("luu_y", 0), co_loi=bool((self._loi(p, c) or {}).get("sang")), xem=bool(c.get("xong") and c["xong"] != "khong")))
        ra = {k: self.H.win(v) for k, v in (p.get("ra") or {}).items()}
        return dict(ma=p["ma"], ten=p["ten"], **{k: p[k] for k in MAC}, chay=bool(p.get("chay")), cho_nguoi=bool(p.get("chay") and p.get("_cho_nguoi")), dang_ghep=bool(p.get("_ghep")), phan=p.get("_phan"), loi=p.get("loi", ""), ra=ra, cu=bool(ra and p.get("cu")), can=bool(ds) and (p.get("cu") is not False or any(x["tt"] != "xong" for x in ds)), dai=p.get("dai"), ds=ds, thu_muc=self.H.win(p["_k"]))

    def _tinh_trang(self, p, c):
        if c.get("loi"):
            return "loi", None, c["loi"]
        b = c.get("_dang")
        if b:
            return b, c.get("_phan"), BUOC[b]
        v = self._viec(c)
        if v and v["trang_thai"] == "dang_doc":
            n = len(v.get("cau") or []); return "doc", len(v.get("xong", [])) / n if n else None, "Đang ghép vào video" if v.get("ghep") else f"Đang đọc {len(v.get('xong', []))}/{n or '?'} câu"
        if c.get("_duyet"):
            return "duyet", None, BUOC["duyet"]
        if c.get("xong"):
            return "xong", None, "Không có lời, giữ tiếng gốc" if c["xong"] == "khong" else "Xong" + (f", {c['luu_y']} chỗ đọc trễ" if c.get("luu_y") else "")
        return "cho", None, "Chờ tạo giọng xong" if p.get("chay") and self.H.TRAIN.dang() else BUOC["cho"] if p.get("chay") else "Chưa làm"

    def _dat(self, p, d):
        H = self.H
        if "ten" in d:
            t = H.ten_sach(d["ten"], 60)
            if not t:
                H.loi("Hãy đặt tên cho dự án.")
            p["ten"] = t
        if "giong" in d:
            p["giong"] = H.thu_muc(d["giong"]).name; p["cau_hinh"] = ""
        if "cau_hinh" in d:
            p["cau_hinh"] = str(d["cau_hinh"] or "")
        for k, a, b in (("am_goc", 0.0, 1.0), ("nhanh", 1.0, 1.6)):
            if d.get(k) is not None:
                p[k] = min(b, max(a, float(d[k])))
        for k in ("duyet", "ghep"):
            if k in d:
                p[k] = bool(d[k])

    def tao(self, d: dict = Body()):
        p = dict(MAC, ma=uuid.uuid4().hex[:12], ten="", ds=[], chay=False, tao=time.time(), loi="")
        self._dat(p, {**d, "ten": d.get("ten") or time.strftime("Dự án %d-%m %Hh%M"), "giong": d.get("giong") or (self.H.gan_nhat() or self.H.loi("Chưa có giọng nào sẵn sàng. Hãy tạo giọng trước.")).name})
        with self.khoa:
            self.kho.mkdir(exist_ok=True); k = self.H.chua_trung(self.kho / p["ten"]); (k / "GOC").mkdir(parents=True); p["_k"] = k; self.ds[p["ma"]] = p; self._ghi(p)
        return self._tom(p)

    def sua(self, ma: str, d: dict = Body()):
        """Đổi tên, cài đặt, hoặc thứ tự ("ds": [mã video theo thứ tự mới])."""
        p = self._tim(ma)
        with self.khoa:
            self._dat(p, d)
            if isinstance(d.get("ds"), list):
                tt = {x: i for i, x in enumerate(d["ds"])}; p["ds"].sort(key=lambda c: tt.get(c["id"], 1e9))
            p["cu"] = True; self._ghi(p)
        return self._tom(p)

    def _them(self, p, ten, **k):
        """Tên không trùng trong dự án, vì cũng là tên file của từng video."""
        ten = goc = self.H.ten_sach(ten, 80) or "video"; i = 2; co = {c["ten"].lower() for c in p["ds"]}
        while ten.lower() in co:
            ten = f"{goc} ({i})"; i += 1
        c = dict(id=uuid.uuid4().hex[:8], ten=ten, loi="", **k); p["ds"].append(c); p["cu"] = True; return c

    def _nhan(self, p, f, ten, rieng):
        t = xem_file(f)
        if not t["hinh"] or t["dai"] < 0.2:
            self.H.loi(f"{ten}: file này không có hình hoặc bị hỏng.")
        with self.khoa:
            if len(p["ds"]) >= TOI_DA:
                self.H.loi(f"Mỗi dự án tối đa {TOI_DA} video.")
            self._them(p, Path(ten).stem, file=str(f), rieng=rieng, dai=round(t["dai"], 1)); self._ghi(p)

    async def gui(self, ma: str, ten: str, rq: Request):
        """Nhận một video, hoặc một file phụ đề trùng tên với video đã gửi (khỏi phải nghe chép)."""
        import asyncio
        p = self._tim(ma); duoi = Path(ten).suffix.lower()
        if "/" in ten or "\\" in ten or duoi not in HINH | phu_de.DUOI:
            self.H.loi(f"{ten}: không phải video.")
        if duoi in phu_de.DUOI:
            b = bytearray()
            async for k in rq.stream():
                b += k
                if len(b) > 20_000_000:
                    self.H.loi(f"{ten}: file quá lớn, không giống phụ đề.", 413)
            return await asyncio.to_thread(self._nhan_phu_de, p, ten, bytes(b))
        f = self.H.chua_trung(p["_k"] / "GOC" / f"{self.H.ten_sach(Path(ten).stem) or 'video'}{duoi}"); await self.H.nhan_file(rq, f)
        try:
            await asyncio.to_thread(self._nhan, p, f, ten, True)
        except Exception:
            f.unlink(missing_ok=True); raise
        return {}

    def _nhan_phu_de(self, p, ten, b):
        goc = (self.H.ten_sach(Path(ten).stem) or "").lower(); c = next((c for c in p["ds"] if goc == c["ten"].lower()), None) or next((c for c in p["ds"] if goc.startswith(c["ten"].lower() + ".")), None)       # ten.en.srt
        if not c:
            self.H.loi(f"{ten}: không có video nào trùng tên với phụ đề này.")
        doan = [dict(start=x["start"], end=x["end"], goc=x["text"]) for x in phu_de.gom(phu_de.doc(b, ten))]
        if not doan:
            self.H.loi(f"{ten}: không thấy câu phụ đề nào trong file này.")
        t = D.tieng_gi(" ".join(x["goc"] for x in doan)); self._ghi_loi(p, c, dict(tieng=t or "?", doan=doan, sang="")); c["tieng"] = t; self._xoay(p, c); return {}

    def them(self, ma: str, d: dict = Body()):
        """{"link": [{url, ten, dai}], "file": [đường dẫn Windows, hoặc thư mục]}. File theo đường dẫn thì dùng tại chỗ, không chép."""
        p, hong = self._tim(ma), []
        for x in (d.get("link") or [])[:TOI_DA]:
            try:
                u = TL.sach_link(x.get("url"))
            except TL.LoiLink as e:
                self.H.loi(str(e))
            with self.khoa:
                if len(p["ds"]) < TOI_DA and not any(c.get("url") == u for c in p["ds"]):
                    self._them(p, str(x.get("ten") or "video"), url=u, file="", rieng=True, dai=x.get("dai"))
        for x in d.get("file") or []:
            f = self.H.nix(x); cac = sorted(y for y in f.iterdir() if y.suffix.lower() in HINH and y.is_file()) if f.is_absolute() and f.is_dir() else [f]
            for y in cac:
                try:
                    if not y.is_absolute() or not y.is_file():
                        self.H.loi(f"Không thấy file {x}")
                    self._nhan(p, y, y.name, False)
                except Exception as e:
                    hong.append(str(getattr(e, "detail", e)))
        self._ghi(p); return {**self._tom(p), "hong": hong}

    def chay(self, ma: str):
        p = self._tim(ma)
        if not p["ds"]:
            self.H.loi("Hãy thêm ít nhất một video.")
        self.H.nhan_giong(p)
        for c in p["ds"]:
            c["loi"] = ""
        p.update(chay=True, loi=""); p.pop("_cho_nguoi", None); self._ghi(p); return self._tom(p)

    def dung(self, ma: str):
        p = self._tim(ma); p["chay"] = False
        for c in p["ds"]:
            self._ngat(c)
        self._giet(p); self._ghi(p); return self._tom(p)

    def xoa(self, ma: str):
        """Chuyển cả dự án vào DA_XOA, không xóa hẳn."""
        p = self._tim(ma); self.dung(ma); het = time.time() + 15
        while time.time() < het and (p.get("_ghep") or any(c.get("_dang") or (self._viec(c) or {}).get("trang_thai") == "dang_doc" for c in p["ds"])):
            time.sleep(0.3)
        kho = self.H.GOC / "DA_XOA"; kho.mkdir(exist_ok=True)
        try:
            os.rename(p["_k"], self.H.chua_trung(kho / f"{p['_k'].name} (lồng tiếng) {time.strftime('%d-%m-%Y %Hh%M')}"))
        except OSError:
            self.H.loi("Chưa xóa được vì có file trong dự án đang mở. Hãy đóng video đang xem rồi thử lại.", 409)
        with self.khoa:
            p["_xoa"] = True; self.ds.pop(ma, None)
        self.rac |= {c["viec"] for c in p["ds"] if c.get("viec")}; shutil.rmtree(TAM / ma, ignore_errors=True); return {}

    def mo(self, ma: str, d: dict = Body({})):
        """Mở bằng Windows. cai: "xem" = bản ghép, "clip" = một video, bỏ trống = thư mục."""
        p = self._tim(ma); cai = d.get("cai"); f = p["_k"]
        if cai == "xem":
            f = Path((p.get("ra") or {}).get("video") or "/khong")
        elif cai == "clip":
            f = self._ra_clip(p, self._clip(p, d.get("clip")))
        if not f.exists():
            self.H.loi("File này đã bị xóa hoặc chuyển đi. Bấm Làm tiếp để tạo lại.", 404)
        subprocess.Popen(["explorer.exe", self.H.win(f)], cwd="/mnt/c"); return {}

    def bo(self, ma: str, c: str):
        """Bỏ một video khỏi dự án. Chỉ xóa bản chép trong thư mục dự án, file gốc của người dùng ở chỗ khác không bị đụng tới."""
        p = self._tim(ma); c = self._clip(p, c); c["_bo"] = True
        with self.khoa:
            p["ds"].remove(c); p["cu"] = True; self._ghi(p)
        self._giet(c); self._ngat(c)
        if c.get("viec"):
            self.rac.add(c["viec"])
        for f in [p["_k"] / "LOI" / f"{c['id']}.json", self._ra_clip(p, c), self._ra_clip(p, c).with_suffix(".srt")] + ([Path(c["file"])] if c.get("rieng") and c.get("file") else []):
            try:
                if p["_k"] in f.parents:
                    f.unlink(missing_ok=True)
            except OSError:         # đang mở ở chương trình khác
                pass
        shutil.rmtree(TAM / ma / c["id"], ignore_errors=True); return self._tom(p)

    def lai(self, ma: str, c: str):
        """Thử lại một video bị lỗi."""
        p = self._tim(ma); self._clip(p, c)["loi"] = ""; p.update(chay=True, loi=""); self._ghi(p); return self._tom(p)

    def xem_loi(self, ma: str, c: str):
        p = self._tim(ma); c = self._clip(p, c); d = self._loi(p, c) or self.H.loi("Video này chưa nghe chép xong.")
        return dict(ten=c["ten"], tieng=d["tieng"], doan=[dict(x, text=x.get("text", "")) for x in d["doan"]])

    def sua_loi(self, ma: str, c: str, d: dict = Body()):
        """{"text": [chữ mới của từng câu, để trống là không đọc câu đó]}"""
        p = self._tim(ma); c = self._clip(p, c); cu = self._loi(p, c); moi = d.get("text")
        if not cu or not cu.get("sang") or not isinstance(moi, list) or len(moi) != len(cu["doan"]):
            self.H.loi("Lời của video này vừa thay đổi. Hãy mở lại rồi sửa.", 409)
        self._ghi_loi(p, c, {**cu, "doan": [{**x, "text": " ".join(str(t or "").split())[:2000]} for x, t in zip(cu["doan"], moi)]})
        c["duyet_roi"] = True; self._xoay(p, c); return self._tom(p)

    def _xoay(self, p, c):
        """Lời vừa đổi: video này phải đọc lại."""
        c["loi"] = ""; c.pop("_duyet", None); p["cu"] = True; self._ghi(p)

    # ---------- Điều phối ----------
    def ban(self):
        return any(p.get("chay") and not p.get("_cho_nguoi") or p.get("_ghep") or any(c.get("_dang") for c in p["ds"]) for p in list(self.ds.values()))

    def tat(self):
        """Lúc tắt máy chủ."""
        self.may_nghe.tat()
        for p in list(self.ds.values()):
            self._giet(p)

    def _giet(self, p):
        for x in [p, *p.get("ds", [])]:
            for t in list(x.get("_tt", ())):
                t.kill()

    def _ngat(self, c):
        v = self._viec(c)
        if v and v["trang_thai"] in ("cho", "dang_doc"):
            self.H.dung_bai(v)

    def _viec(self, c):
        if not c.get("viec"):
            return None
        try:
            return self.MAY.viec.get(c["viec"]) or self.MAY.tim(c["viec"])
        except Exception:           # bài đã bị dọn
            c["viec"] = ""; return None

    def _nhip(self):
        for ma in list(self.rac):
            v = self._viec(dict(viec=ma))
            if v and v["trang_thai"] in ("cho", "dang_doc"):
                self.H.dung_bai(v); continue
            self.rac.discard(ma)
            if v:
                v["trang_thai"] = "dung"; self.H.bo_bai(ma)         # chỉ bỏ được bài không còn là "xong"
        for p in list(self.ds.values()):
            if p.get("chay"):
                try:
                    self._nhip_mot(p)
                except Exception as e:
                    traceback.print_exc(); p.update(chay=False, loi=str(getattr(e, "detail", None) or e)[:300]); self._ghi(p)
        ban = self.ban()
        if ban or self.bat:
            self.MAY.thuc.dat(ban or bool(self.MAY.dang_doc())); self.bat = ban
        if not any(c.get("_dang") == "nghe" for p in list(self.ds.values()) for c in p["ds"]):
            self.may_nghe.nghi()

    def _nhip_mot(self, p):
        ds = list(p["ds"]); b = []
        for c in ds:
            b.append("loi" if c.get("loi") else c["_dang"] if c.get("_dang") else self._buoc(p, c))
        p["_cho_nguoi"] = "duyet" in b and all(x in ("duyet", "xong", "loi") for x in b) and not p.get("_ghep")
        if any(x not in ("xong", "loi") for x in b) or p.get("_ghep"):
            return
        if "loi" in b or not ds:
            n = b.count("loi"); p.update(chay=False, loi=f"{n} video bị lỗi nên chưa ghép. Bấm Làm lại, hoặc bỏ video đó rồi bấm Làm tiếp." if n else ""); return self._ghi(p)
        khoa = self._ma([[c["id"], c["xong"], c["file"]] for c in ds] + [p["ten"]])
        if not p["ghep"] or p.get("da_ghep") == khoa and all(Path(x).is_file() for x in (p.get("ra") or {"": "/khong"}).values()):
            p.update(chay=False, cu=False); return self._ghi(p)
        p["_ghep"] = True; self.nhom["ghep"].submit(self._lam, p, p, "_ghep", lambda: self._ghep(p, ds, khoa))

    @staticmethod
    def _ma(x):
        return hashlib.md5(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16]

    def _ra_clip(self, p, c):
        return p["_k"] / "CLIP" / f"{c['ten']}{'.mkv' if c.get('mkv') else '.mp4'}"

    def _khoa_doc(self, p, c, d):
        return self._ma([p["giong"], p["cau_hinh"], p["am_goc"], p["nhanh"], c["file"], [[x["start"], x["text"]] for x in d["doan"]]])

    def _giao(self, p, c, b, f):
        c["_dang"], c["_phan"] = b, None; self.nhom[b].submit(self._lam, p, c, "_dang", lambda: f(p, c)); return b

    def _lam(self, p, x, co, f):
        """Chạy một khâu. x: video (hoặc cả dự án khi ghép), co: cờ đang làm của nó."""
        try:
            self._con(p, x); f()
        except (Dung, D.Ngung):
            pass
        except Exception as e:
            if not isinstance(e, (TL.LoiLink, D.LoiDich)):
                traceback.print_exc()
            if p.get("chay") and not x.get("_bo"):
                x["loi"] = str(getattr(e, "detail", None) or e)[:300]
                if x is p:
                    p["chay"] = False
        finally:
            x["_phan"] = None; x.pop(co, None); self._ghi(p)

    @staticmethod
    def _con(p, c):
        if not p.get("chay") or c.get("_bo"):
            raise Dung

    def _buoc(self, p, c):
        """Việc kế tiếp của một video, nhìn theo những gì đã có."""
        c.pop("_duyet", None); dang_train = self.H.TRAIN.dang()
        if not c.get("file"):
            c["xong"] = ""; return self._giao(p, c, "tai", self._tai)
        if not Path(c["file"]).is_file():
            if c.get("url"):
                c["file"] = ""; return "cho"
            c["loi"] = "Không thấy file video gốc, có thể đã bị xóa hoặc chuyển đi."; return "loi"
        d = self._loi(p, c)
        if d is None:
            c["xong"] = ""; return "cho" if dang_train else self._giao(p, c, "nghe", self._nghe)
        c["tieng"] = d["tieng"]
        if not d["doan"]:
            c["xong"] = "khong"; return "xong"
        ma = T.cua(self.H.thu_muc(p["giong"]))[0]
        if d.get("sang") != ma:
            c["xong"] = ""; return self._giao(p, c, "dich", self._dich)
        if p["duyet"] and not c.get("duyet_roi"):
            c["_duyet"] = True; return "duyet"
        if not any(re.search(r"\w", x["text"]) for x in d["doan"]):
            c["xong"] = "khong"; return "xong"
        khoa = self._khoa_doc(p, c, d)
        if c.get("xong") == khoa and self._ra_clip(p, c).is_file():
            return "xong"
        c["xong"] = ""; return self._doc(p, c, d, khoa, dang_train)

    # ---------- Từng khâu ----------
    def _doc(self, p, c, d, khoa, dang_train):
        """Giao cho hàng đọc chung của phần mềm (loai "video"), rồi mỗi nhịp xem nó tới đâu."""
        v = self._viec(c)
        if v and c.get("khoa_viec") != khoa:        # đã đổi lời, đổi giọng
            self.rac.add(c["viec"]); c["viec"] = ""; v = None
        if not v:
            if dang_train:
                return "cho"
            try:
                t = self.H.nhan_giong(p)
                (p["_k"] / "CLIP").mkdir(exist_ok=True); c["mkv"] = (xem_file(c["file"])["hinh"] or {}).get("codec_name") not in CHEP_DUOC
                doan = [dict(start=x["start"], end=x["end"], text=x["text"]) for x in d["doan"] if re.search(r"\w", x["text"])]; ra = str(self._ra_clip(p, c))
                v = self.MAY.them(dict(t, loai="video", kieu="khop", chu="\n".join(x["text"] for x in doan), ten=c["ten"], video=c["file"], dich=ra, dich_muon=ra, doan=doan, am_goc=p["am_goc"], nhanh=p["nhanh"], du_an=p["ma"]))
            except Exception as e:
                c["loi"] = str(getattr(e, "detail", None) or e)[:300]; return "loi"
            c.update(viec=v["ma"], khoa_viec=khoa); self._ghi(p); return "doc"
        tt = v["trang_thai"]
        if tt in ("cho", "dang_doc"):
            return "doc"
        if tt == "xong" and self._ra_clip(p, c).is_file():
            # giờ của từng câu cất cùng lời, để ghép phụ đề mà không cần bài đọc nữa
            self._ghi_loi(p, c, {**d, "gio": [[round(a, 3), round(b, 3), t] for t, (a, b) in zip(v["cau"], v["moc_gio"])]})
            c.update(xong=khoa, dai_loi=round(v["dai"], 2), luu_y=len([x for x in v.get("luu_y") or [] if "trễ" in x])); self._ghi(p); return "xong"
        if tt == "loi" and not dang_train and not c.pop("_train", None) and not c.pop("_lai", None):
            c["loi"] = v.get("loi") or "Đọc bị lỗi."; c["_lai"] = True; return "loi"
        if dang_train:          # nhường máy cho việc tạo giọng, xong thì đọc tiếp
            c["_train"] = True; return "cho"
        self.H.doc_lai(c["viec"], {}); return "doc"

    def _nghe(self, p, c):
        t, tam = xem_file(c["file"]), TAM / p["ma"] / c["id"]
        if not t["tieng"]:
            return self._ghi_loi(p, c, dict(tieng="", doan=[], sang=""))
        tam.mkdir(parents=True, exist_ok=True); wav, ra = tam / "nghe.wav", tam / "loi.json"
        if not wav.exists():
            self._ff(p, c, ["-i", c["file"], "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav", f"{wav}.tam"]); os.replace(f"{wav}.tam", wav)

        def dung():
            return not p.get("chay") or c.get("_bo") or bool(self.H.TRAIN.dang())
        self.may_nghe.nghe(dict(wav=str(wav), tam=str(tam / "khuc"), ra=str(ra)), lambda x: c.update(_phan=x), dung)
        d = self.H.doc_json(ra)
        if d is None:
            raise RuntimeError("Chưa nghe chép được video này.")
        self._ghi_loi(p, c, d); shutil.rmtree(tam, ignore_errors=True)

    def _dich(self, p, c):
        d = self._loi(p, c); ds, ma = d["doan"], T.cua(self.H.thu_muc(p["giong"]))[0]
        if d["tieng"] == ma:
            chu = [x["goc"] for x in ds]
        else:
            cau = []
            for i, x in enumerate(ds):          # số ký tự đọc kịp trước khi tới câu sau
                het = ds[i + 1]["start"] if i + 1 < len(ds) else x["end"] + 1.5
                cau.append(dict(text=x["goc"], dai=max(4, round(min(het - x["start"], x["end"] - x["start"] + 1.5) * T.CAC_TIENG[ma][1] * min(p["nhanh"], 1.15)))))
            chu = D.dich(cau, ma, lambda: not p.get("chay") or bool(c.get("_bo")), lambda a, b: c.update(_phan=a / max(1, b)))
        self._con(p, c); self._ghi_loi(p, c, {**d, "sang": ma, "doan": [{**x, "text": t} for x, t in zip(ds, chu)]}); c.pop("duyet_roi", None)

    def _tai(self, p, c, lan=0):
        TL.cai(); t = TAM / p["ma"] / c["id"] / "tai"; t.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.H.GOC).free < 5e9:
            raise RuntimeError("Ổ đĩa sắp đầy, hãy dọn bớt rồi bấm Làm lại.")
        x = subprocess.Popen(TL._lenh("--no-playlist", "--match-filters", "!is_live & !is_upcoming", "-f", "bv*[vcodec^=avc1][height<=1080]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b", "--merge-output-format", "mp4/mkv", "-N", "4", "--max-filesize", "10G",
                                      "--retries", "5", "--newline", "--no-mtime", "--progress-template", "download:PHAN %(progress._percent_str)s", "-o", str(t / "video.%(ext)s"), "--", c["url"]),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=TL._moi_truong(), cwd=W)
        c.setdefault("_tt", set()).add(x); loi = []; doc = threading.Thread(target=lambda: loi.append(x.stderr.read()), daemon=True); doc.start()
        for dong in x.stdout:
            if m := re.search(r"PHAN\s+([\d.]+)%", dong):
                c["_phan"] = float(m[1]) / 100
            if not p.get("chay") or c.get("_bo"):
                x.kill()
        x.wait(); c["_tt"].discard(x); doc.join(5); self._con(p, c)
        f = next((f for f in t.iterdir() if f.stem == "video" and f.suffix.lower() in HINH), None)
        if x.returncode or not f:
            if not lan and x.returncode:
                TL.cai(True); return self._tai(p, c, 1)
            raise TL.LoiLink(TL._ly_do(loi[0] if loi else "") if x.returncode else "Video đang phát trực tiếp hoặc quá lớn.")
        s = xem_file(f)
        if not s["hinh"]:
            raise TL.LoiLink("Link này chỉ có tiếng, không có hình.")
        (p["_k"] / "GOC").mkdir(exist_ok=True); dich = self.H.chua_trung(p["_k"] / "GOC" / f"{c['ten']}{f.suffix.lower()}"); nua = dich.with_name(dich.name + ".dang_chep")
        try:
            shutil.copyfile(f, nua); self._con(p, c); os.replace(nua, dich)
        finally:
            nua.unlink(missing_ok=True)
        c.update(file=str(dich), dai=round(s["dai"], 1)); shutil.rmtree(t, ignore_errors=True)

    def _ff(self, p, x, lenh, tong=0, bao=None):
        """ffmpeg ngắt được, có báo tiến độ. Chạy nhường máy cho việc khác."""
        self._con(p, x)
        t = subprocess.Popen(["nice", "-n", "10", "ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", *map(str, lenh)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        x.setdefault("_tt", set()).add(t); loi = []; doc = threading.Thread(target=lambda: loi.append(t.stderr.read()), daemon=True); doc.start()
        for dong in t.stdout:
            if bao and tong and (m := re.match(r"out_time_us=(\d+)", dong)):
                bao(min(1.0, int(m[1]) / 1e6 / tong))
        t.wait(); x["_tt"].discard(t); doc.join(5); self._con(p, x)
        if t.returncode:
            raise RuntimeError("ffmpeg: " + (loi[0] if loi else "").strip()[-250:])

    # ---------- Ghép ----------
    @staticmethod
    def _khuon(tt):
        """Các video khác cỡ thì theo cỡ của phần dài nhất. Trả về (rộng, cao, số hình mỗi giây)."""
        cac = {}
        for t in tt:
            h = t["hinh"]; r, c = (h["height"], h["width"]) if h["xoay"] in (90, 270) else (h["width"], h["height"])
            a, _, b = str(h.get("avg_frame_rate") or "").partition("/"); f = float(a or 0) / float(b or 1) if float(b or 1) else 0
            x = cac.setdefault((r // 2 * 2, c // 2 * 2), [0, 0, "30"]); x[0] += t["dai_hinh"]
            if t["dai_hinh"] > x[1]:
                x[1:] = [t["dai_hinh"], "60" if f > 61 else h["avg_frame_rate"] if f >= 10 else "30"]
        k = max(cac, key=lambda k: cac[k][0]); return *k, cac[k][2]

    def _ghep(self, p, ds, khoa):
        """Hình: cùng khuôn thì chép nguyên, khác thì đưa về một khuôn. Tiếng: nối ở dạng chưa nén rồi nén một lần, để chỗ nối không hở và không lệch dần."""
        tt = [xem_file(c["file"]) for c in ds]
        for c, t in zip(ds, tt):
            if not t["hinh"]:
                raise RuntimeError(f"Không đọc được hình của {c['ten']}.")
        dai = [max(t["dai_hinh"], c.get("dai_loi") or 0 if c["xong"] != "khong" else 0) for c, t in zip(ds, tt)]; tong = sum(dai)      # lời dài hơn hình thì hình cuối đứng chờ
        can = sum(Path(c["file"]).stat().st_size for c in ds) * 1.3 + 1e9
        if shutil.disk_usage(p["_k"]).free < can:
            raise RuntimeError(f"Ổ đĩa cần trống khoảng {can / 1e9:.0f} GB để ghép. Hãy dọn bớt rồi bấm Làm tiếp.")
        dang = [[h.get(k) for k in ("codec_name", "width", "height", "pix_fmt", "time_base", "extradata_hash", "sample_aspect_ratio")] for h in (t["hinh"] for t in tt)]
        nguyen = all(h["codec_name"] in CHEP_DUOC for h in (t["hinh"] for t in tt)) and (len(ds) == 1 or all(x == dang[0] for x in dang) and not any(t["hinh"]["xoay"] for t in tt))
        kho = TAM / p["ma"] / "ghep"; kho.mkdir(parents=True, exist_ok=True); hinh = [Path(c["file"]) for c in ds]
        if not nguyen:
            r, c_, fps = self._khuon(tt); giu = set(); da = 0.0
            for i, (c, t) in enumerate(zip(ds, tt)):
                f = kho / f"{self._ma([c['file'], Path(c['file']).stat().st_size, r, c_, fps])}.mp4"; giu.add(f.name); hinh[i] = f
                if not f.exists():
                    self._ff(p, p, ["-i", c["file"], "-map", "0:v:0", "-an", "-sn", "-vf", f"scale={r}:{c_}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={r}:{c_}:-1:-1,setsar=1,fps={fps},format=yuv420p",
                                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-video_track_timescale", "90000", "-f", "mp4", f"{f}.tam"], t["dai_hinh"], lambda x: p.update(_phan=(da + x * t["dai_hinh"]) / tong * 0.9)); os.replace(f"{f}.tam", f)
                da += t["dai_hinh"]
            for f in kho.glob("*.mp4"):
                if f.name not in giu:
                    f.unlink()
        am, loc = [], []
        for i, (c, t, s) in enumerate(zip(ds, tt, dai)):
            co = t["tieng"] or c["xong"] != "khong"
            am += ["-i", self._ra_clip(p, c) if c["xong"] != "khong" else c["file"]] if co else ["-f", "lavfi", "-t", f"{s:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            loc.append(f"[{i}:a:0]aresample=48000:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=0:{s:.6f},asetpts=PTS-STARTPTS[a{i}]")
        tieng = kho / "tieng.m4a"
        (kho / "loc.txt").write_text(";\n".join(loc) + ";\n" + "".join(f"[a{i}]" for i in range(len(ds))) + f"concat=n={len(ds)}:v=0:a=1[o]")
        self._ff(p, p, [*am, "-filter_complex_script", kho / "loc.txt", "-map", "[o]", "-c:a", "aac", "-b:a", "192k", "-f", "mp4", tieng], tong, lambda x: p.update(_phan=(0 if nguyen else 0.9) + x * (0.5 if nguyen else 0.05)))
        if len(ds) == 1:
            vao = ["-i", hinh[0]]
        else:
            (kho / "ds.txt").write_text("ffconcat version 1.0\n" + "".join("file '{}'\nduration {:.6f}\n".format(str(f).replace("'", "'\\''"), s) for f, s in zip(hinh, dai)))
            vao = ["-f", "concat", "-safe", "0", "-i", kho / "ds.txt"]
        ra = p["_k"] / f"{p['ten']}.mp4"; nua = ra.with_name(f"{ra.stem}.dang_ghep.mp4"); ma = tt[0]["hinh"]["codec_name"] if nguyen else "h264"
        try:
            self._ff(p, p, [*vao, "-i", tieng, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", *(["-tag:v", "hvc1"] if ma == "hevc" else []), "-movflags", "+faststart", nua], tong, lambda x: p.update(_phan=0.95 + x * 0.05))
            try:
                os.replace(nua, ra)
            except OSError:
                raise RuntimeError(f"Chưa lưu được {ra.name} vì file đang mở. Hãy đóng trình xem video rồi bấm Làm tiếp.") from None
        finally:
            nua.unlink(missing_ok=True)
        cau, moc, t0 = [], [], 0.0
        for c, s in zip(ds, dai):
            for a, b, chu in (self._loi(p, c) or {}).get("gio", []) if c["xong"] != "khong" else []:
                cau.append(chu); moc.append((t0 + a, t0 + min(b, s)))
            t0 += s
        srt = ra.with_suffix(".srt"); self.H.ghi_srt(srt, cau, moc)
        for x in (p.get("ra") or {}).values():          # đổi tên dự án: bỏ bản ghép mang tên cũ
            if Path(x) not in (ra, srt) and Path(x).parent == p["_k"]:
                Path(x).unlink(missing_ok=True)
        p.update(ra=dict(video=str(ra), srt=str(srt)), da_ghep=khoa, dai=round(tong, 1), cu=False)
        print(f"Ghep xong du an: {len(ds)} video, {tong:.1f}s, {'chep nguyen hinh' if nguyen else 'dua ve mot khuon'}", flush=True)
