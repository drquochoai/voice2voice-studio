"""Phòng thu, phần lưu trữ và lệnh gọi (/api/phong_thu/<giọng>/...). Tính toán âm thanh nằm ở phong_thu.py.
CAC_GIONG/<giọng>/PHONG_THU/
  cau_hinh/<tên>.json   cấu hình đã lưu      mac_dinh.txt   tên cấu hình dùng khi đọc (không có = bản gốc)
  am_mau/<mã>.wav/.json âm mẫu: file tải lên, thu âm, hoặc "luctrain" = giọng gốc lúc train
  am_mau/<mã><a|b|c>_mau.wav/.txt   đoạn 3-10 giây trong âm mẫu, dùng làm câu mẫu cho model
  tu_chinh.json         lần tự chỉnh đang làm hoặc vừa xong; mất điện thì lần mở sau làm tiếp"""
import asyncio, json, re, subprocess, sys, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
import numpy as np, soundfile as sf
from fastapi import Body, Request
from fastapi.responses import FileResponse
import phong_thu as P
import tieng as T

SR, GOC_TEN, TRAIN_MA = P.SR, "Bản gốc", "luctrain"
MA = re.compile(r"[a-z0-9]{1,20}")


def chu_thu(g):
    t = T.cua(g)[0]
    return "Xin chào các bạn. Hôm nay chúng ta cùng tìm hiểu một chủ đề rất thú vị. Các bạn có sẵn sàng chưa?" if t == "vi" else T.CAC_TIENG[t][2]


def gom(tu):
    """Các từ (bắt đầu, kết thúc, chữ) -> đoạn 3-10 giây, ưu tiên ngắt ở cuối câu và chỗ nghỉ."""
    ra, cur = [], []
    for w in tu:
        if cur and (w[0] - cur[-1][1] > 0.7 or w[1] - cur[0][0] > 10):
            ra.append(cur); cur = []
        cur.append(w)
        if w[2].strip()[-1:] in ".?!。？！" and w[1] - cur[0][0] >= 3:
            ra.append(cur); cur = []
    ra += [cur] if cur else []
    return [dict(a=max(0, g[0][0] - 0.08), b=g[-1][1] + 0.12, chu=" ".join("".join(w[2] for w in g).split())) for g in ra if g[-1][1] - g[0][0] >= 1.2]


class PhongThu:
    def __init__(self, app, may, H):
        self.MAY, self.H, self.khoa, self.viec = may, H, threading.RLock(), {}
        self.nen = ThreadPoolExecutor(1)        # nghe chép lời và tự chỉnh: làm lần lượt ở nền
        goc = "/api/phong_thu/{ten}"
        for kieu, duong, ham in (("get", "", self.xem), ("post", "/cau_hinh", self.luu), ("post", "/xoa_cau_hinh", self.xoa), ("post", "/mac_dinh", self.dat_mac_dinh),
                                 ("post", "/am_mau/{ma}/sua", self.sua_mau), ("post", "/am_mau/{ma}/xoa", self.xoa_mau), ("get", "/am_mau/{ma}/wav", self.nghe_mau),
                                 ("post", "/thu", self.thu), ("get", "/thu/{ma}", self.nghe_thu), ("post", "/tu_chinh", self.tu_chinh), ("post", "/tu_chinh/dung", self.dung)):
            getattr(app, kieu)(goc + duong)(ham)
        app.put(goc + "/am_mau/{file}")(self.them_mau)

    # ---------- Cấu hình ----------
    def _pt(self, g, *con):
        return (g / "PHONG_THU").joinpath(*con)

    def _ten(self, ten):
        ten = " ".join(str(ten or "").split())
        if not self.H.TEN.match(ten):
            self.H.loi("Tên cấu hình chỉ được có chữ, số, khoảng trắng, dấu - và _ (tối đa 40 ký tự).")
        if ten == GOC_TEN:
            self.H.loi("“Bản gốc” là cấu hình có sẵn, hãy đặt tên khác.")
        return ten

    def _mac_dinh(self, g):
        f = self._pt(g, "mac_dinh.txt"); t = f.read_text(encoding="utf-8").strip() if f.exists() else ""
        return t if t and self.H.TEN.match(t) and self._pt(g, "cau_hinh", t + ".json").exists() else GOC_TEN

    def lay(self, g, cau_hinh=None):
        """None = mặc định của giọng; tên; hoặc cả nội dung cấu hình. Trả về (tên, cấu hình)."""
        if isinstance(cau_hinh, dict):
            return "", P.chuan(cau_hinh)
        ten = str(cau_hinh or "") or self._mac_dinh(g)
        if ten == GOC_TEN:
            return ten, P.chuan({})
        d = self.H.doc_json(self._pt(g, "cau_hinh", self._ten(ten) + ".json"))
        if d is None:
            self.H.loi(f"Không có cấu hình “{ten}”.", 404)
        return ten, P.chuan(d)

    def ten_cau_hinh(self, g):
        return sorted(f.stem for f in self._pt(g, "cau_hinh").glob("*.json"))

    def xem(self, ten: str):
        g = self.H.thu_muc(ten)
        if not (g / "MODEL/mau.txt").exists():
            self.H.loi("Giọng này chưa sẵn sàng, cần tạo giọng trước.")
        self._lap_mau_train(g)
        mau = []
        for f in self._pt(g, "am_mau").glob("*.json"):
            d = self.H.doc_json(f)
            if d and MA.fullmatch(f.stem) and not d.get("xoa"):
                mau.append({**{k: d.get(k) for k in ("ten", "trang_thai", "loi", "dai", "do", "ung_vien", "luc")}, "ma": f.stem, "chu": " ".join(x["chu"] for x in d.get("doan") or [])})
        tc = self.H.doc_json(self._pt(g, "tu_chinh.json"))
        return dict(cau_hinh={t: self.lay(g, t)[1] for t in self.ten_cau_hinh(g)}, mac_dinh=self._mac_dinh(g), goc=P.GOC, khoang=P.KHOANG, eq=P.EQ, dai=P.DAI,
                    mau=sorted(mau, key=lambda d: (d["ma"] != TRAIN_MA, -(d["luc"] or 0))), tu_chinh=tc, chu_thu=chu_thu(g), moc=self.H.cac_moc(g))

    def luu(self, ten: str, d: dict = Body()):
        g, t = self.H.thu_muc(ten), self._ten(d.get("ten")); f = self._pt(g, "cau_hinh", t + ".json")
        if f.exists() and not d.get("de"):
            self.H.loi(f"Đã có cấu hình “{t}”.", 409)
        ch = P.chuan(d.get("cau_hinh")); self.H.noi_model(g, ch["model"]["moc"])
        f.parent.mkdir(parents=True, exist_ok=True); self.H.ghi_json(f, ch)
        if d.get("mac_dinh"):
            self.dat_mac_dinh(ten, {"ten": t})
        return {"ten": t}

    def xoa(self, ten: str, d: dict = Body()):
        g = self.H.thu_muc(ten); self._pt(g, "cau_hinh", self._ten(d.get("ten")) + ".json").unlink(missing_ok=True); return {}

    def dat_mac_dinh(self, ten: str, d: dict = Body()):
        g = self.H.thu_muc(ten); t = d.get("ten") or GOC_TEN; self.lay(g, t)
        self._pt(g).mkdir(exist_ok=True); tam = self._pt(g, "mac_dinh.tam"); tam.write_text(t, encoding="utf-8"); tam.replace(self._pt(g, "mac_dinh.txt")); return {}

    # ---------- Đi kèm khi xuất/nhập giọng ----------
    def de_xuat(self, g):
        ds, can = [], set()
        for t in self.ten_cau_hinh(g):
            ds.append(self._pt(g, "cau_hinh", t + ".json")); can.add(self.lay(g, t)[1]["model"]["mau"])
        ds += [self._pt(g, "am_mau", f"{m}_mau{d}") for m in can if m for d in (".wav", ".txt")]
        return [(f, f.relative_to(g).as_posix()) for f in ds + [self._pt(g, "mac_dinh.txt")] if f.exists()]

    @staticmethod
    def nhan_duoc(k):
        return re.fullmatch(r"PHONG_THU/(mac_dinh\.txt|cau_hinh/[^\W_][\w _-]{0,39}\.json|am_mau/[a-z0-9]{1,20}_mau\.(wav|txt))", k)

    # ---------- Âm mẫu ----------
    def _mau(self, g, ma):
        if not MA.fullmatch(ma or ""):
            self.H.loi("Mã không đúng.", 404)
        f = self._pt(g, "am_mau", ma + ".json"); d = self.H.doc_json(f)
        if not d or d.get("xoa"):
            self.H.loi("Không có âm mẫu này.", 404)
        return f, d

    def _nen(self, khoa, ham, *a):
        """Xếp một việc nền, không xếp trùng."""
        with self.khoa:
            if khoa in self.viec and not self.viec[khoa].done():
                return
            self.viec[khoa] = self.nen.submit(ham, *a)

    def ban(self):
        """Còn việc nền (nghe chép lời, tự chỉnh)?"""
        with self.khoa:
            return any(not v.done() for v in self.viec.values())

    def lam_do(self):
        """Việc còn dở lúc mất điện."""
        for g in self.H.CAC.glob("*"):
            for f in self._pt(g, "am_mau").glob("*.json"):
                if (self.H.doc_json(f) or {}).get("trang_thai") == "dang_nghe":
                    self._nen(f, self._nghe, g, f.stem)
            if (self.H.doc_json(self._pt(g, "tu_chinh.json")) or {}).get("trang_thai") == "dang_lam":
                self._nen((g, "tc"), self._tu_chinh, g)

    def _cat_mau(self, g, ma, x, doan):
        """Chọn tối đa 3 đoạn tiêu biểu nhất làm câu mẫu cho model."""
        k = self._pt(g, "am_mau"); do = [P.do(x[int(d["a"] * SR): int(d["b"] * SR)], T.so_tu(d["chu"])) for d in doan]
        ok = [i for i, d in enumerate(doan) if 3 <= d["b"] - d["a"] <= 10.5 and T.so_tu(d["chu"]) >= 5] or [int(np.argmax([d["b"] - d["a"] for d in doan]))]
        ok = [i for i in ok if P.gon_loi(doan[i]["chu"])] or ok
        thu, _ = P.dien_hinh([do[i] for i in ok]) if len(ok) > 2 else (range(len(ok)), 0)
        ra = []
        for c, j in zip("abc", list(thu)[:3]):
            d = doan[ok[j]]; f = k / f"{ma}{c}_mau.wav"
            P.ghi(f, x[int(d["a"] * SR): int(d["b"] * SR)]); f.with_suffix(".txt").write_text(d["chu"], encoding="utf-8"); ra.append(dict(ma=ma + c, chu=d["chu"], a=d["a"], b=d["b"]))
        return ra

    def _lap_mau_train(self, g):
        """Âm mẫu có sẵn: vài đoạn tiêu biểu nhất của giọng gốc đã đem train."""
        f = self._pt(g, "am_mau", TRAIN_MA + ".json")
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            self.H.ghi_json(f, dict(ten="Giọng gốc lúc train", trang_thai="dang_nghe", luc=time.time()))
            self._nen(f, self._nghe, g, TRAIN_MA)

    def _doc_train(self, g):
        t = g / "TIEN_DO/nghe/cau.tsv"
        ds = [l.split("\t") for l in t.read_text(encoding="utf-8").splitlines() if l.count("\t") == 1] if t.exists() else []
        ds = [(u, c) for u, c in ds if re.fullmatch(r"\w+", u) and T.so_tu(c) >= 8 and P.gon_loi(c)]
        ds = ds[:: max(1, len(ds) // 240)]

        def mo(uc):
            f = g / f"TIEN_DO/nghe/clips/{uc[0]}.wav"
            x = sf.read(f, dtype="float32")[0] if f.exists() else np.zeros(0, "float32")
            return (x, uc[1], P.do(x, T.so_tu(uc[1]))) if 3 * SR <= len(x) <= 10 * SR else None
        ds = [d for d in P.NHIEU.map(mo, ds) if d]
        if len(ds) < 6:         # giọng nhận từ người khác không kèm bản thu gốc
            x = sf.read(g / "MODEL/mau.wav", dtype="float32")[0]
            return x, [dict(a=0, b=len(x) / SR, chu=(g / "MODEL/mau.txt").read_text(encoding="utf-8"))], None
        thu, giua = P.dien_hinh([d[2] for d in ds]); khuc, doan, t = [], [], 0
        for i in thu[:15]:
            x, c, _ = ds[i]; doan.append(dict(a=t / SR, b=(t + len(x)) / SR, chu=c)); khuc += [x, np.zeros(SR // 4, "float32")]; t += len(x) + SR // 4
        return np.concatenate(khuc), doan, giua

    def _nghe(self, g, ma):
        """Chép lời âm mẫu, cắt câu mẫu, đo thông số."""
        f = self._pt(g, "am_mau", ma + ".json"); d = self.H.doc_json(f); w = f.with_suffix(".wav")
        try:
            giua = None
            if ma == TRAIN_MA:
                x, doan, giua = self._doc_train(g); P.ghi(w, x)
            else:
                x = sf.read(w, dtype="float32")[0]
                # chạy riêng một tiến trình: thư viện nghe và thư viện GPU nằm chung một tiến trình thì làm sập máy chủ
                r = subprocess.run([sys.executable, "-W", "ignore", __file__, str(w), T.cua(g)[0]], capture_output=True, timeout=900)
                if r.returncode:
                    raise RuntimeError("Phần chép lời bị lỗi, hãy gửi lại âm mẫu. " + r.stderr.decode("utf-8", "ignore").strip()[-200:])
                doan = gom(json.loads(r.stdout))
                if not doan:
                    raise RuntimeError("Không nghe ra lời nói trong đoạn này. Hãy thu lại gần micro hơn.")
            do = P.do(np.concatenate([x[int(p["a"] * SR): int(p["b"] * SR)] for p in doan]), sum(T.so_tu(p["chu"]) for p in doan))
            d.update(doan=doan, dai=round(len(x) / SR, 1), ung_vien=self._cat_mau(g, ma, x, doan) if ma != TRAIN_MA or giua is None else self._cat_mau_train(g, x, doan), do=do, trang_thai="xong")
        except Exception as e:
            d.update(trang_thai="loi", loi=str(e))
        moi = self.H.doc_json(f)            # trong lúc nghe, người dùng có thể đã đổi tên hoặc xóa
        if moi:
            self.H.ghi_json(f, {**d, "ten": moi["ten"]})
        else:
            for x in f.parent.glob(f"{ma}*_mau.*"):
                x.unlink(missing_ok=True)

    def _cat_mau_train(self, g, x, doan):       # đã xếp sẵn từ tiêu biểu nhất
        ok = [d for d in doan if d["b"] - d["a"] >= 4] or doan
        return [self._cat_mau(g, TRAIN_MA + c, x, [d])[0] for c, d in zip("xyz", ok)]

    async def them_mau(self, ten: str, file: str, rq: Request):
        g = self.H.thu_muc(ten); k = self._pt(g, "am_mau"); k.mkdir(parents=True, exist_ok=True)
        ma = uuid.uuid4().hex[:10]; tho = self.H.W / "tam" / f"mau_{ma}"; tho.parent.mkdir(exist_ok=True)
        await self.H.nhan_file(rq, tho)

        def nhan():
            tam = k / f"_{ma}.wav"
            try:
                r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(tho), "-vn", "-ac", "1", "-ar", str(SR), "-t", "90", "-c:a", "pcm_s16le", str(tam)], capture_output=True)
                x = sf.read(tam, dtype="float32")[0] if not r.returncode else np.zeros(0)
                if r.returncode or len(x) < 2.5 * SR:
                    self.H.loi("Không đọc được tiếng trong file này." if r.returncode else "Đoạn âm quá ngắn, cần ít nhất 3 giây.")
                if P.do_to(x) < -55:
                    self.H.loi("Đoạn âm này gần như không có tiếng. Hãy kiểm tra micro rồi thu lại.")
                tam.replace(k / f"{ma}.wav")
            finally:
                tho.unlink(missing_ok=True); tam.unlink(missing_ok=True)
            t = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", file)[:80] or "Âm mẫu"
            self.H.ghi_json(k / f"{ma}.json", dict(ten=t, trang_thai="dang_nghe", luc=time.time(), dai=round(len(x) / SR, 1), do=P.do(x)))
            self._nen(k / f"{ma}.json", self._nghe, g, ma)
        await asyncio.to_thread(nhan)
        return {"ma": ma}

    def sua_mau(self, ten: str, ma: str, d: dict = Body()):
        """Đổi tên, hoặc sửa lời của một đoạn mẫu khi máy chép sai chữ."""
        g = self.H.thu_muc(ten); f, m = self._mau(g, ma)
        if str(d.get("ten") or "").strip():
            m["ten"] = str(d["ten"]).strip()[:80]
        for u in m.get("ung_vien") or []:
            if u["ma"] == d.get("doan") and re.search(r"\w", str(d.get("chu") or "")):
                cu, u["chu"] = u["chu"], " ".join(str(d["chu"]).split())
                self._pt(g, "am_mau", u["ma"] + "_mau.txt").write_text(u["chu"], encoding="utf-8")
                for p in m["doan"]:
                    p["chu"] = u["chu"] if p["chu"] == cu else p["chu"]
        self.H.ghi_json(f, m); return {}

    def xoa_mau(self, ten: str, ma: str):
        g = self.H.thu_muc(ten); f, m = self._mau(g, ma)
        if ma == TRAIN_MA:
            self.H.loi("Đây là âm mẫu có sẵn, không xóa được.")
        cm = {u["ma"] for u in m.get("ung_vien") or []}
        dung = [t for t in self.ten_cau_hinh(g) if self.lay(g, t)[1]["model"]["mau"] in cm]
        if dung:
            self.H.loi("Âm mẫu này đang được dùng trong cấu hình: " + ", ".join(dung) + ". Hãy xóa hoặc đổi cấu hình đó trước.")
        for x in [f, f.with_suffix(".wav")] + [self._pt(g, "am_mau", u + "_mau" + d) for u in cm for d in (".wav", ".txt")]:
            x.unlink(missing_ok=True)
        return {}

    def nghe_mau(self, ten: str, ma: str):
        g = self.H.thu_muc(ten); p = self._pt(g, "am_mau", f"{ma}.wav")
        if not MA.fullmatch(ma) or not p.exists():
            p = self._pt(g, "am_mau", f"{ma}_mau.wav")          # một đoạn mẫu
            if not MA.fullmatch(ma) or not p.exists():
                self.H.loi("Không có âm mẫu này.", 404)
        return FileResponse(p, media_type="audio/wav")

    # ---------- Nghe thử ----------
    def _noi(self, ds, nghi):
        x = []
        for f, n in zip(ds, nghi):
            x += [sf.read(f, dtype="float32")[0], np.zeros(int(n * SR), "float32")]
        return np.concatenate(x)

    def thu(self, ten: str, d: dict = Body()):
        """Đọc thử một đoạn ngắn bằng cấu hình đang chỉnh. Trả về bản chưa chỉnh âm, bản đã chỉnh, thông số đo được và độ lệch so với âm mẫu."""
        g = self.H.thu_muc(ten); ch = P.chuan(d.get("cau_hinh")); self.H.noi_model(g, ch["model"]["moc"])
        try:
            cau = self.MAY.goi_gap(lambda: self.MAY.doi.tach([str(d.get("chu") or chu_thu(g))[:600]], T.cua(g)[0])[0])
        except RuntimeError as e:
            self.H.loi(str(e), 409)
        if not cau:
            self.H.loi("Hãy nhập câu để nghe thử.")
        try:
            tho = self.MAY.doc_gap(g, [c[1] for c in cau], ch["model"])
            sau = P.chinh_cac(tho, ch["am"])
        except RuntimeError as e:
            self.H.loi(str(e), 409)
        nghi = [{0.18: ch["model"]["nghi_cau"], 0.45: ch["model"]["nghi_doan"]}.get(c[2], c[2]) for c in cau]
        k = self.H.W / "tam/thu"; k.mkdir(parents=True, exist_ok=True)
        for f in k.glob("*.wav"):
            if time.time() - f.stat().st_mtime > 86400:
                f.unlink(missing_ok=True)
        a, b, ma = self._noi(tho, nghi), self._noi(sau, nghi), uuid.uuid4().hex[:12]
        P.ghi(k / f"{ma}t.wav", a); P.ghi(k / f"{ma}s.wav", *P.ca_bai(b, ch["am"]))
        so = sum(T.so_tu(c[1]) for c in cau); do = P.do(np.concatenate([sf.read(f, dtype="float32")[0] for f in sau]), so)
        mau = self._mau(g, d["mau"])[1].get("do") if d.get("mau") else None
        return dict(tho=ma + "t", sau=ma + "s", do=do, lech=P.lech(do, mau) if mau else None)

    def nghe_thu(self, ten: str, ma: str):
        p = self.H.W / "tam/thu" / f"{ma}.wav"
        if not re.fullmatch(r"[0-9a-f]{12}[ts]", ma) or not p.exists():
            self.H.loi("Bản nghe thử đã hết hạn.", 404)
        return FileResponse(p, media_type="audio/wav")

    # ---------- Tự chỉnh cho giống ----------
    def tu_chinh(self, ten: str, d: dict = Body()):
        g = self.H.thu_muc(ten); _, m = self._mau(g, d.get("mau"))
        if m["trang_thai"] != "xong":
            self.H.loi("Âm mẫu này chưa nghe xong, hãy chờ chút." if m["trang_thai"] == "dang_nghe" else m.get("loi") or "Âm mẫu bị lỗi.")
        if self.H.TRAIN.dang():
            self.H.loi("Máy đang tạo giọng. Hãy tạm dừng việc đó rồi thử lại.", 409)
        ch = P.chuan(d.get("cau_hinh")); self.H.noi_model(g, ch["model"]["moc"])
        self.H.ghi_json(self._pt(g, "tu_chinh.json"), dict(ma=uuid.uuid4().hex[:8], mau=d["mau"], cau_hinh=ch, trang_thai="dang_lam", xong=0, tong=6, chu="Đang chuẩn bị..."))
        self._nen((g, "tc"), self._tu_chinh, g); return {}

    def dung(self, ten: str):
        g = self.H.thu_muc(ten); f = self._pt(g, "tu_chinh.json"); d = self.H.doc_json(f)
        if d and d["trang_thai"] == "dang_lam":
            self.H.ghi_json(f, {**d, "trang_thai": "dung", "chu": "Đã dừng."})
        return {}

    def _tu_chinh(self, g):
        """Cho model đọc đúng lời của âm mẫu, so với âm mẫu, giữ thay đổi nào làm giống hơn. Câu đã đọc nằm trong nho_cau nên làm tiếp rất nhanh."""
        f = self._pt(g, "tu_chinh.json"); d = self.H.doc_json(f); ma = d["ma"]

        class Dung(Exception):
            pass

        def bao(xong, chu, **k):
            if (self.H.doc_json(f) or {}).get("ma") != ma or self.H.doc_json(f)["trang_thai"] != "dang_lam":
                raise Dung
            d.update(xong=xong, chu=chu, **k); self.H.ghi_json(f, d)
        try:
            _, m = self._mau(g, d["mau"]); x = sf.read(self._pt(g, "am_mau", d["mau"] + ".wav"), dtype="float32")[0]
            ch = P.chuan(d["cau_hinh"]); so_tu = lambda ds: sum(T.so_tu(p["chu"]) for p in ds)
            cm = {u["chu"] for u in m["ung_vien"]}
            # so bằng những đoạn KHÔNG dùng làm câu mẫu; âm mẫu ngắn quá thì đành dùng lại
            doan = [p for p in m["doan"] if p["chu"] not in cm and T.so_tu(p["chu"]) >= 4][:12]
            doan = doan if so_tu(doan) >= 12 else m["doan"][:12]
            that = [x[int(p["a"] * SR): int(p["b"] * SR)] for p in doan]; loi = self.MAY.goi_gap(lambda: self.MAY.doi.chuan([p["chu"] for p in doan], T.cua(g)[0]))
            dich = P.do(np.concatenate(that), so_tu(doan))

            def doc(model):
                return [sf.read(p, dtype="float32")[0] for p in self.MAY.doc_gap(g, loi, model)]

            def cham(ds):
                return float(np.mean([P.khac_giong(a, b) for a, b in zip(ds, that)]))       # chạy nhiều luồng lại chậm hơn 8 lần

            def diem(ds):       # màu giọng là chính, cộng thêm lệch cao độ và màu âm (kéo cao độ nhiều thì tiếng kém tự nhiên)
                e = P.lech(P.do(np.concatenate(ds)), dich); return cham(ds) + 0.5 * abs(e["cao_do"]) + 0.3 * e["pho"]

            def ket(ds):
                e = P.do(np.concatenate(ds), so_tu(doan)); return dict(khac=round(cham(ds), 2), do=e, lech=P.lech(e, dich))
            bao(0, "Đọc thử bằng cấu hình hiện tại...")
            nay = doc(ch["model"]); truoc = ket(P_chinh(nay, ch["am"])); tot = (diem(nay), ch["model"], nay)
            for i, u in enumerate(m["ung_vien"]):
                bao(1 + i, f"Thử đoạn mẫu {i + 1}/{len(m['ung_vien'])}...", truoc=truoc)
                mo = {**ch["model"], "mau": u["ma"], "toc_do": 1.0}; y = doc(mo); c = diem(y)
                if c < tot[0]:
                    tot = (c, mo, y)
            bao(4, "Chỉnh tốc độ nói...", truoc=truoc)
            _, mo, y = tot; e = P.do(np.concatenate(y), so_tu(doan))
            v = float(np.clip(mo["toc_do"] * dich["nhanh"] / max(0.1, e["nhanh"]), 0.75, 1.25))
            if abs(v - mo["toc_do"]) > 0.03:
                mo2 = {**mo, "toc_do": round(v, 2)}; y2 = doc(mo2)
                if diem(y2) < diem(y) * 1.03:       # thang điểm không tính tốc độ, nên chỉ bỏ khi nghe kém hẳn
                    mo, y = mo2, y2
            bao(5, "Chỉnh cao độ, màu âm và độ to...", truoc=truoc)
            am = P.tu_chinh(y, dich, ch["am"]); sau = P_chinh(y, am)
            if cham(sau) > cham(y):        # đổi cao độ không giúp giống hơn thì thôi
                am2 = P.tu_chinh(y, dich, ch["am"], doi_cao=False); sau2 = P_chinh(y, am2)
                am, sau = (am2, sau2) if cham(sau2) < cham(sau) else (am, sau)
            bao(6, "Xong.", truoc=truoc, sau=ket(sau), dich=dich, ket_qua={"model": mo, "am": am}, trang_thai="xong")
        except Dung:
            pass
        except Exception as e:
            import traceback
            traceback.print_exc(); self.H.ghi_json(f, {**d, "trang_thai": "loi", "chu": str(getattr(e, "detail", None) or e) or "Có lỗi khi tự chỉnh."})


def P_chinh(ds, am):
    return list(P.NHIEU.map(lambda x: P.chinh(x, am), ds))


if __name__ == "__main__":      # python am_mau.py <file wav>: chép lời, in ra [(bắt đầu, kết thúc, chữ)]
    that, sys.stdout = sys.stdout, sys.stderr       # chữ do thư viện in ra không được lẫn vào kết quả
    import nghe_gpu
    from faster_whisper import BatchedInferencePipeline
    m, lo, _ = nghe_gpu.mo_tot()
    print(json.dumps([(t.start, t.end, t.word) for s in BatchedInferencePipeline(m).transcribe(sys.argv[1], language=(sys.argv[2:] or ["vi"])[0], word_timestamps=True, batch_size=lo)[0] for t in s.words or []]), file=that)
