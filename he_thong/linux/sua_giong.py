"""Sửa thông tin một giọng sau khi đã tạo: tên, ghi chú, ngôn ngữ, số bước train, file ghi âm; tạo bản mới từ cùng file; xóa giọng.
Không xóa hẳn thứ gì của người dùng: mọi thứ bỏ đi được chuyển vào DA_XOA/ ở thư mục phần mềm, muốn lấy lại thì kéo về chỗ cũ.
Tên giọng chính là tên thư mục CAC_GIONG/<tên>. Ghi chú và các tên cũ nằm ở thong_tin.json; phần mềm khác còn gọi bằng tên cũ vẫn chạy."""
import hashlib, os, re, shutil, time
from pathlib import Path
from fastapi import Body
import tieng as T


def thong_tin(H, g):
    d = H.doc_json(g / "thong_tin.json")
    return d if isinstance(d, dict) else {}


def theo_ten_cu(H, ten):
    """Giọng từng mang tên này, hoặc None."""
    ten = str(ten or "").strip().lower()
    return next((p.parent for p in sorted(H.CAC.glob("*/thong_tin.json")) if H.TEN.match(p.parent.name) and ten in [str(x).lower() for x in thong_tin(H, p.parent).get("ten_cu") or []]), None) if ten else None


class SuaGiong:
    def __init__(self, app, H):
        self.H = H
        for duong, ham in (("sua", self.sua), ("bo_file", self.bo_file), ("mo_chot", self.mo_chot), ("ban_moi", self.ban_moi), ("xoa", self.xoa)):
            app.post("/api/giong/{ten}/" + duong)(ham)

    # ---------- Kiểm tra ----------
    def _ranh(self, g):
        """Không đụng vào giọng khi còn việc đang dùng nó."""
        H = self.H
        if H.TRAIN.dang() in (g.name, "?"):
            H.loi("Giọng này đang được tạo. Hãy bấm Tạm dừng trước rồi sửa.", 409)
        if H.TAI().dang(g.name):
            H.loi("Đang tải video cho giọng này. Hãy bấm Dừng tải trước rồi sửa.", 409)
        if any(v["giong"] == g.name for v in H.MAY.dang_doc()):
            H.loi("Giọng này đang đọc bài. Hãy chờ đọc xong hoặc bấm Dừng rồi sửa.", 409)
        if H.PT().ban():
            H.loi("Phòng thu đang nghe hoặc tự chỉnh âm mẫu. Hãy chờ xong rồi sửa.", 409)

    def _chua_xong(self, g):
        if (g / "MODEL/chon.txt").exists():
            self.H.loi("Giọng này đã tạo xong. Muốn đổi file, ngôn ngữ hoặc mức train, hãy bấm “Tạo bản mới từ giọng này”.")

    def _chua_chot(self, g):
        self._chua_xong(g)
        if (g / "TIEN_DO/train/train.tsv").exists():
            self.H.loi("Giọng này đã sang phần train. Hãy bấm “Làm lại từ khâu chọn file” trước.")

    # ---------- Chuyển vào DA_XOA ----------
    def _bo(self, g, ds, nhan=""):
        """Chuyển các file/thư mục của giọng g vào DA_XOA/<tên giọng> <giờ>/, giữ nguyên đường dẫn bên trong."""
        kho = self.H.chua_trung(self.H.GOC / "DA_XOA" / f"{g.name} {time.strftime('%d-%m-%Y %Hh%M')}{nhan}")
        for p in ds:
            if p.exists():
                d = kho / p.relative_to(g); d.parent.mkdir(parents=True, exist_ok=True); self._chuyen(p, d)
        return kho

    def _chuyen(self, a, b):
        try:
            os.rename(a, b)
        except OSError as e:
            print("Khong chuyen duoc", a, e, flush=True)
            self.H.loi(f"Windows đang mở “{a.name}” nên chưa đổi được. Hãy đóng thư mục hoặc chương trình đang mở nó rồi thử lại.", 409)

    # ---------- Lệnh ----------
    def sua(self, ten: str, d: dict = Body()):
        """{ten, ghi_chu, buoc, tieng}: chỉ gửi mục nào muốn đổi. Ghi chú thì lúc nào cũng sửa được."""
        H, g = self.H, self.H.thu_muc(ten)
        moi = " ".join(str(d.get("ten") or g.name).split()); tieng = d.get("tieng"); buoc = d.get("buoc")
        doi_ten, cu_ma, cu_m = moi != g.name, *T.cua(g)
        doi_tieng = tieng is not None and str(tieng) != (f"{cu_ma}|{cu_m}" if cu_m else "")
        doi_buoc = buoc is not None and buoc != H.thong_so(g)["buoc"]
        # kiểm hết rồi mới sửa, để không có chuyện sửa được một nửa
        if doi_ten or doi_tieng or doi_buoc:
            self._ranh(g)
        if doi_ten:
            H.ten_moi(moi, g)
        if doi_buoc:
            self._chua_xong(g)
            if buoc not in H.BUOC:
                H.loi("Số bước train không đúng.")
            t = H.doc_json(g / "TIEN_DO/tien_do_train.json", {})
            if (g / "TIEN_DO/train/train.tsv").exists() and t.get("buoc") == 4 and buoc < t.get("xong", 0):
                H.loi(f"Giọng này đã train tới bước {t['xong']:.0f}, hãy chọn số bước lớn hơn.")
        if doi_tieng:
            self._chua_chot(g); ma, _, m = str(tieng).partition("|")
            if ma and not any(x["ten"] == m and ma in x["tieng"] for x in T.cac_mo_hinh()):
                H.loi("Không dùng được mô hình này. Hãy xem lại mục Cài đặt.")
        if "ghi_chu" in d:
            H.ghi_json(g / "thong_tin.json", {**thong_tin(H, g), "ghi_chu": str(d["ghi_chu"] or "").strip()[:2000]})
        if doi_buoc:
            (g / "TIEN_DO/train").mkdir(parents=True, exist_ok=True)
            H.ghi_json(g / "TIEN_DO/train/thong_so.json", {**H.thong_so(g), "buoc": buoc})
        if doi_tieng:           # lời đã chép theo tiếng cũ không dùng được nữa
            self._bo(g, [g / "TIEN_DO/nghe", g / "NGHE_THU", g / "MODEL/tieng.json", g / "MODEL/mau.wav", g / "MODEL/mau.txt"], " (lời chép cũ)")
            (g / "TIEN_DO/tien_do_train.json").unlink(missing_ok=True)
            if ma:
                H.ghi_json(g / "MODEL/tieng.json", dict(ma=ma, mo_hinh=m))
        if doi_ten:
            g = self._doi_ten(g, moi)
        return {"ten": g.name}

    def _doi_ten(self, g, moi):
        H, cu = self.H, g.name
        tt = thong_tin(H, g); ds = [x for x in tt.get("ten_cu") or [] if x.lower() != moi.lower()]
        H.ghi_json(g / "thong_tin.json", {**tt, "ten_cu": (ds + ([cu] if cu.lower() != moi.lower() else []))[-20:], "dang_doi": cu})
        g2 = g.with_name(moi)
        try:
            self._chuyen(g, g2)
        except Exception:
            H.ghi_json(g / "thong_tin.json", tt); raise
        H.quen(cu); self.xong_doi(g2)
        return g2

    def xong_doi(self, g):
        """Phần sau khi đã đổi tên thư mục: kết quả và các bài đã đọc. Mất điện giữa chừng thì lần mở sau làm tiếp."""
        H = self.H; tt = thong_tin(H, g); cu = tt.get("dang_doi")
        if not cu:
            return
        if cu == g.name:        # mất điện trước khi kịp đổi tên thư mục: coi như chưa đổi
            H.ghi_json(g / "thong_tin.json", {k: v for k, v in tt.items() if k != "dang_doi"}); return
        a, b = H.KQ / cu, H.KQ / g.name
        if a.is_dir() and (not b.exists() or cu.lower() == g.name.lower()) and not (H.CAC / cu).is_dir() or cu.lower() == g.name.lower() and a.is_dir():
            try:
                os.rename(a, b)
            except OSError as e:        # đang mở: kết quả cũ cứ nằm chỗ cũ, vẫn nghe được
                print("Chua doi ten duoc thu muc ket qua:", e, flush=True)
        for p in (g / "TIEN_DO/doc").glob("*.json"):
            v = H.doc_json(p)
            if not isinstance(v, dict):
                continue
            ra = {k: str(b / Path(x).relative_to(a)) if Path(x).is_relative_to(a) and (not Path(x).exists() or cu.lower() == g.name.lower()) else x for k, x in (v.get("ra") or {}).items()}
            if ra != (v.get("ra") or {}) or v.get("giong") != g.name:
                H.ghi_json(p, {**v, "ra": ra, "giong": g.name})
        f = H.CAC / "dang_chay.txt"     # việc tạo giọng dở dang ghi theo tên
        if f.exists() and f.read_text(encoding="utf-8-sig").strip() == f"train|{cu}":
            f.write_text(f"train|{g.name}", encoding="utf-8")
        H.ghi_json(g / "thong_tin.json", {k: v for k, v in thong_tin(H, g).items() if k != "dang_doi"})

    def lam_do(self):
        for p in self.H.CAC.glob("*/thong_tin.json"):
            if self.H.TEN.match(p.parent.name):
                self.xong_doi(p.parent)

    def bo_file(self, ten: str, d: dict = Body()):
        g = self.H.thu_muc(ten); self._ranh(g); self._chua_chot(g)
        f = g / "VIDEO" / Path(str(d.get("file") or "").replace("\\", "/")).name
        if not d.get("file") or not f.is_file():
            self.H.loi("Không thấy file này.", 404)
        s = f.stat(); ma = hashlib.md5(f"{f.name}|{s.st_size}".encode()).hexdigest()[:10]       # cùng cách đặt mã với nghe.py
        bo = [f]; m = g / "MODEL/mau.wav"
        if m.exists() and any(c.stat().st_size == m.stat().st_size and c.read_bytes() == m.read_bytes() for c in (g / "TIEN_DO/nghe/clips").glob(f"{ma}_*.wav")):
            bo += [m, m.with_suffix(".txt"), g / "NGHE_THU/0_chua_train.wav"]        # câu mẫu lấy từ file này: để máy chọn lại câu khác
        self._bo(g, bo); return {}

    def mo_chot(self, ten: str):
        """Giọng đang train dở: bỏ phần train, quay về khâu chọn file. Lời đã chép vẫn giữ nên không phải nghe lại."""
        g = self.H.thu_muc(ten); self._ranh(g); self._chua_xong(g)
        t = g / "TIEN_DO/train"
        self._bo(g, [t / "train.tsv", t / "dev.tsv", t / "exp/log", *(x for x in (g / "MODEL").glob("*") if x.name.isdigit()), *(g / "NGHE_THU").glob("1_*.wav")], " (phần train cũ)")
        shutil.rmtree(t / "exp", ignore_errors=True); (t / "an_toan").unlink(missing_ok=True)       # trạng thái train, khoảng 6 GB, giữ lại cũng không dùng được
        (g / "TIEN_DO/tien_do_train.json").unlink(missing_ok=True); return {}

    def ban_moi(self, ten: str, d: dict = Body()):
        """Giọng mới từ cùng các file ghi âm. Giọng cũ giữ nguyên. Lời đã chép dùng lại nên khỏi nghe lần nữa."""
        H, g = self.H, self.H.thu_muc(ten); self._ranh(g)
        if not any(f.suffix.lower() in H.CO_TIENG for f in (g / "VIDEO").glob("*")):
            H.loi("Giọng này không còn file ghi âm gốc nên không tạo bản mới được.")
        nguon = [p for k in ("VIDEO", "TIEN_DO/nghe/clips", "TIEN_DO/nghe/khuc", "TIEN_DO/nghe/parts") for p in (g / k).glob("*") if p.is_file() and p.suffix not in (".tam", ".dang_chep")]
        m = H.tao_thu_muc(d.get("ten")); chep = None
        try:
            for p in nguon:
                q = m / p.relative_to(g); q.parent.mkdir(parents=True, exist_ok=True)
                try:            # cùng một ổ thì hai giọng dùng chung file, không tốn thêm chỗ
                    os.link(p, q)
                except OSError:
                    if chep is None:
                        chep = sum(x.stat().st_size for x in nguon)
                        if shutil.disk_usage(H.GOC).free < chep + 5e9:
                            H.loi("Ổ đĩa không đủ chỗ để chép file ghi âm.")
                    shutil.copyfile(p, q)
            if (g / "MODEL/tieng.json").exists():
                shutil.copyfile(g / "MODEL/tieng.json", m / "MODEL/tieng.json")
        except BaseException:
            shutil.rmtree(m, ignore_errors=True); raise         # chỉ là bản chép vừa tạo, bản gốc còn nguyên
        return {"ten": m.name}

    def xoa(self, ten: str, d: dict = Body()):
        """Phải gửi kèm đúng tên giọng để khỏi xóa nhầm. Các bài đã đọc trong KET_QUA không bị đụng tới."""
        g = self.H.thu_muc(ten)
        if d.get("ten") != g.name:
            self.H.loi("Tên giọng không khớp nên chưa xóa.")
        self._ranh(g)
        kho = self.H.GOC / "DA_XOA"; kho.mkdir(exist_ok=True)
        self._chuyen(g, self.H.chua_trung(kho / f"{g.name} {time.strftime('%d-%m-%Y %Hh%M')}")); self.H.quen(g.name); return {}
