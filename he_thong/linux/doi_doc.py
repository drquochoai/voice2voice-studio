"""Đội đọc: gọi các bộ đọc (bo_doc.py) chạy ở tiến trình riêng. Không cần đọc thì không có tiến trình nào; gỡ là máy lấy lại hết RAM và bộ nhớ card.
Bình thường chỉ một bộ đọc. Việc dài mà người dùng cho phép thì tự thử thêm từng bản, chỉ giữ khi nhanh hơn thật (DoNhanh).
Câu nào đọc xong nằm ngay trong nho_cau, nên ngắt lúc nào cũng làm tiếp được từ câu đó. File này không dùng torch để máy chủ nhẹ."""
import hashlib, json, os, subprocess, sys, threading, time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
import numpy as np, soundfile as sf
import phong_thu
import tieng as T

MA, W, SR = Path(__file__).resolve().parent, Path(os.environ["W"]), 24000
NHO = W / "nho_cau"         # câu đã đọc; đọc lại bài cũ hay sửa vài chữ thì chỉ đọc câu mới
GIU = W / "giu"             # <mã bài>.txt: các câu của bài chưa xong, cấm dọn
NHO_TOI_DA = 2_000_000_000
LUOT_CAU, LUOT_CHU, TOI_DA = 6, 1200, 8
WAV_TOI_DA = 4_000_000_000  # file wav thường không ghi quá được 4 GB


class MatTho(RuntimeError):
    """Bộ đọc bị ngắt giữa chừng (thiếu bộ nhớ, card lỗi, bị tắt)."""


class HetNho(RuntimeError):
    pass


def file_model(d):
    """File trọng số trong một thư mục mô hình: checkpoint-<số>.pt mới nhất, hoặc model.pt."""
    ds = sorted(Path(d).glob("checkpoint-*.pt"), key=lambda p: int(p.stem.split("-")[1]))
    return ds[-1] if ds else Path(d) / "model.pt"


class Tho:
    """Một tiến trình bo_doc.py. Mỗi lúc làm một việc."""
    def __init__(self, cpu=False, san=""):
        self.khoa, self.da_nap = threading.Lock(), False
        self.p = subprocess.Popen([sys.executable, "-W", "ignore", str(MA / "bo_doc.py"), "cpu" if cpu else "gpu"] + [san] * bool(san), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})

    def song(self):
        return self.p.poll() is None

    def goi(self, **d):
        with self.khoa:
            try:
                self.p.stdin.write(json.dumps(d, ensure_ascii=False) + "\n"); self.p.stdin.flush(); dong = self.p.stdout.readline()
            except (OSError, ValueError):
                dong = ""
            if not dong:
                self.tat(); raise MatTho("Bộ đọc bị ngắt giữa chừng, có thể do thiếu bộ nhớ. Hãy tắt bớt ứng dụng rồi đọc tiếp, phần đã đọc vẫn còn.")
        r = json.loads(dong)
        if r.get("loi"):
            raise (HetNho if r.get("het_nho") else RuntimeError)(r["loi"])
        return r

    def tat(self):
        try:
            self.p.kill(); self.p.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            pass


class DoNhanh:
    """Tìm số bản chạy cùng lúc nhanh nhất trên chính máy này: chạy từng mức đủ lâu, mức mới phải nhanh hơn 15% mới giữ."""
    def __init__(self, giay=None):
        self.giay = giay or float(os.environ.get("DO_NHANH", 60)); self.n, self.diem, self.xong, self.ly_do = 1, {}, False, ""
        self._lai()

    def _lai(self):
        self.tu, self.am, self.co = None, 0.0, set()

    def them(self, tho, giay_am, con_cho):
        """Gọi sau mỗi lượt đọc. con_cho(): '' nếu còn chỗ cho một bản nữa, không thì lý do."""
        if self.xong:
            return
        t = time.monotonic()
        if self.tu is None:         # bản mới nạp xong và đọc được một lượt rồi mới bắt đầu đo
            self.co.add(tho)
            if len(self.co) >= self.n:
                self.tu = t
            return
        self.am += giay_am
        if t - self.tu < self.giay:
            return
        self.diem[self.n] = self.am / (t - self.tu)
        if self.n > 1 and self.diem[self.n] < 1.15 * self.diem[self.n - 1]:
            self.n -= 1; return self.dung("")
        ly = "đã tới mức tối đa" if self.n >= TOI_DA else con_cho()
        if ly:
            return self.dung(ly)
        self.n += 1; self._lai()

    def dung(self, ly_do):
        self.xong, self.ly_do = True, ly_do

    def lui(self, ly_do):
        """Thiếu bộ nhớ, rút phích sạc: về ít bản hơn và thôi thử."""
        self.n = max(1, self.n - 1); self.dung(ly_do)


class Doi:
    def __init__(self, cpu=False, pin=lambda: False):
        self.tho, self.khoa, self.cpu, self.pin = [], threading.RLock(), cpu, pin
        self.loai, self.do, self.vram, self.trong, self.tong, self.dang_nap = "", None, 0, 0, 0, False
        self.toc, self.gan = 0.0, deque(maxlen=20)      # số giây âm thanh đọc được mỗi giây, tính trên các lượt gần nhất
        self.cu = self.san = ""               # file trọng số sắp cần, để bộ đọc mới mở đọc sẵn
        self.nhanh = False          # người dùng cho thử nhiều bản
        self.hang = ThreadPoolExecutor(TOI_DA + 1)
        NHO.mkdir(parents=True, exist_ok=True); GIU.mkdir(exist_ok=True)

    def _tho(self, i=0):
        with self.khoa:
            self.tho = [t for t in self.tho if t.song()]
            while len(self.tho) <= i:
                self.tho.append(Tho(self.cpu, self.san))
            return self.tho[i]

    def con(self, n):
        """Chỉ giữ n bộ đọc đầu."""
        with self.khoa:
            bo, self.tho = self.tho[n:], self.tho[:n]
        for t in bo:
            t.tat()

    def nha(self):
        self.con(0); self.do = None; self.trong = 0

    def da_nap(self):
        return any(t.da_nap and t.song() for t in self.tho)

    def tach(self, ds, tieng=""):
        """Mỗi văn bản -> [(câu gốc, câu để đọc, nghỉ sau câu)]"""
        return [[tuple(c) for c in x] for x in self._tho().goi(lenh="tach", ds=ds, tieng=tieng)["ds"]]

    def chuan(self, ds, tieng=""):
        return self._tho().goi(lenh="chuan", ds=ds, tieng=tieng)["ds"]

    def _luot(self, tho, viec):
        """Đọc một lượt câu bằng một bộ đọc. Hỏng giữa chừng thì thay bộ mới rồi thử lại; card không dùng được thì chuyển sang CPU."""
        for lan in range(3):
            try:
                self.dang_nap = not tho.da_nap
                r = tho.goi(lenh="doc", **viec)
                tho.da_nap = True; self.loai, self.trong, self.tong = r["may"], r["trong"], r["tong"]; self.vram = max(self.vram, r["vram"])
                return r
            except HetNho:
                raise
            except RuntimeError:
                if lan == 2 or self.do and self.do.n > 1:
                    raise
                if tho.song() and not tho.da_nap and not self.cpu:       # chưa đọc được câu nào đã lỗi: card không dùng được
                    print("GPU khong dung duoc, chuyen sang CPU", flush=True); self.cpu = True
                elif tho.song():
                    raise
                tho.tat(); tho = self._tho()
            finally:
                self.dang_nap = False

    def _con_cho(self):
        """Còn đủ bộ nhớ và điện cho thêm một bản? Luôn chừa phần cho Windows và ứng dụng khác."""
        if self.pin():
            return "máy đang chạy pin"
        if self.loai != "cuda":
            return "máy không có card phù hợp"
        if self.trong < self.vram * 1.3 + max(1.5e9, self.tong * 0.1):
            return "bộ nhớ card không còn chỗ"
        with open("/proc/meminfo") as f:
            ram = next(int(d.split()[1]) * 1024 for d in f if d.startswith("MemAvailable"))
        return "" if ram > 5e9 else "RAM không còn chỗ"

    def doc(self, giong, thu_muc, cau, toc_do=1.0, buoc=16, hat=None, bao=None, dung=None, mau="", bam=1.0, t_shift=0.5, hat_goc=666, ma="", dai=False):
        """cau: danh sách câu đã chuẩn hóa. Trả về danh sách file wav, đúng thứ tự.
        hat: {vị trí: số} để đọc lại một câu theo cách khác. toc_do: một số, hoặc danh sách theo từng câu.
        bao(danh sách file, tập vị trí đã xong) sau mỗi lượt; dung() trả True thì ngừng và trả về None.
        ma: mã bài, để giữ các câu của bài này tới khi bài xong. dai: việc dài, được phép thử nhiều bản."""
        w = Path(giong) / (f"PHONG_THU/am_mau/{mau}_mau.wav" if mau else "MODEL/mau.wav")
        if not (w.exists() and w.with_suffix(".txt").exists()):
            raise RuntimeError("Âm mẫu của cấu hình này đã bị xóa. Hãy mở Phòng thu và chọn âm mẫu khác.")
        dau, f = hashlib.md5(w.read_bytes() + w.with_suffix(".txt").read_bytes()).hexdigest(), file_model(thu_muc)
        if self.cu != str(f):
            self.cu, self.vram = str(f), 0          # đổi mô hình thì đo lại
        self.san, tieng, nang = str(f), T.cua(giong)[0], T.nang(giong)
        td = toc_do if isinstance(toc_do, list) else [toc_do] * len(cau)
        goc, hat = f"{dau}|{f.parent.name}|{f.stat().st_size}|{f.stat().st_mtime_ns}|{buoc}", hat or {}
        if (bam, t_shift) != (1.0, 0.5):
            goc += f"|{bam:.3f}|{t_shift:.3f}"

        def ten(*k):
            return NHO / (hashlib.md5("|".join(map(str, k)).encode()).hexdigest() + ".wav")

        def co(p):
            try:
                if p.stat().st_size > 44:
                    os.utime(p); return True
            except FileNotFoundError:
                pass

        def gian(i):
            if ra[i] != tho[i] and not co(ra[i]):
                phong_thu.ghi(ra[i], phong_thu.doi_toc_do(sf.read(tho[i], dtype="float32")[0], td[i]))
        # model luôn đọc ở tốc độ tự nhiên (tho), rồi mới co giãn (ra): đổi tốc độ không phải đọc lại
        tho = [ten(goc, "1.000", hat.get(i, hat_goc), c) for i, c in enumerate(cau)]
        ra = [p if abs(v - 1) < 0.005 else ten(p.stem, f"nhanh{v:.3f}") for p, v in zip(tho, td)]
        if ma:
            (GIU / f"{ma}.txt").write_text("\n".join(p.name for p in tho))
        thieu = [i for i, p in enumerate(tho) if not co(p)]; xong = set(range(len(cau))) - set(thieu)
        list(phong_thu.NHIEU.map(gian, sorted(xong)))
        if bao:
            bao(ra, xong)

        def chia():
            vt, k = 0, 2        # lượt đầu chỉ 2 câu để nghe được ngay; sau đó xếp câu gần bằng nhau vào một lượt cho đỡ phí
            while vt < len(thieu):
                khuc = sorted(thieu[vt:vt + k], key=lambda i: len(cau[i])); vt += k; k = 24
                while khuc:
                    h, lo = hat.get(khuc[0], hat_goc), []
                    for i in khuc:
                        if hat.get(i, hat_goc) == h and len(lo) < LUOT_CAU and (not lo or (len(lo) + 1) * len(cau[i]) * nang <= LUOT_CHU):
                            lo.append(i)
                    khuc = [i for i in khuc if i not in lo]; yield h, lo
        self.gan.clear(); luot, lai, chay, het, ngung = chia(), [], {}, False, False
        while True:
            do = None       # bài ngắn chen ngang thì chạy một bản, mức đã tìm được cho việc dài vẫn giữ
            if self.nhanh and dai:
                do = self.do = self.do or DoNhanh()
            elif not self.nhanh:
                self.do = None
            if do and do.n > 1 and self.pin():
                do.n = 1; do.dung("máy đang chạy pin")
            n = do.n if do else 1
            while len(chay) < n and not het and not ngung:
                if dung and dung():
                    ngung = True; break
                viec = lai.pop() if lai else next(luot, None)
                if not viec:
                    het = True; break
                ban = {t for t, _ in chay.values()}; t = next(t for t in (self._tho(i) for i in range(TOI_DA + 1)) if t not in ban)
                chay[self.hang.submit(self._luot, t, dict(model=str(thu_muc), mau=str(w), cau=[cau[i] for i in viec[1]], buoc=buoc, hat=viec[0], bam=bam, t_shift=t_shift,
                                                          tieng=tieng, ra=[str(tho[i]) for i in viec[1]]))] = (t, viec)
            if not chay:
                break
            for f in wait(chay, return_when=FIRST_COMPLETED)[0]:
                t, viec = chay.pop(f)
                try:
                    r = f.result()
                except (HetNho, MatTho) as e:
                    if not do or do.n == 1 and not chay:        # chỉ một bản mà vẫn thiếu bộ nhớ thì đúng là lỗi
                        for g in list(chay):
                            g.exception()
                        raise
                    print("Bo bot mot ban:", e, flush=True)
                    t.tat(); do.lui("bộ nhớ card không còn chỗ"); lai.append(viec); het = False; continue
                list(phong_thu.NHIEU.map(gian, viec[1])); xong.update(viec[1])
                self.gan.append((time.monotonic(), sum(r["dai"])))
                if len(self.gan) > 3:
                    self.toc = sum(x[1] for x in list(self.gan)[1:]) / max(0.1, self.gan[-1][0] - self.gan[0][0])
                if do:
                    do.them(t, sum(r["dai"]), self._con_cho)
                if bao:
                    bao(ra, xong)
            if len(self.tho) > max(n := self.do.n if self.do else 1, len(chay)):
                self._bot(n, {t for t, _ in chay.values()})
        return None if ngung else ra

    def _bot(self, n, ban):
        """Tắt bớt bộ đọc rảnh cho còn n."""
        with self.khoa:
            for t in [t for t in self.tho if t not in ban][::-1]:
                if len(self.tho) <= n:
                    break
                self.tho.remove(t); t.tat()


def bo_giu(ma):
    (GIU / f"{ma}.txt").unlink(missing_ok=True)


def don_nho():
    """Bỏ câu cũ nhất khi bộ nhớ câu vượt 2 GB. Câu của bài chưa xong thì không bao giờ bỏ, dù bao nhiêu và bao lâu."""
    giu = {x for f in GIU.glob("*.txt") for x in f.read_text().split()}; tong, ds = 0, []
    for p in os.scandir(NHO):
        s = p.stat()
        if p.name.startswith("_") and time.time() - s.st_mtime > 86400:      # file ghi dở lúc mất điện
            os.unlink(p.path)
        elif p.name not in giu:
            ds.append((s.st_mtime, s.st_size, p.path))
    for luc, co, p in sorted(ds, reverse=True):
        tong += co
        if tong > NHO_TOI_DA and time.time() - luc > 86400:
            Path(p).unlink(missing_ok=True)


def dang_wav(mau):
    """Định dạng cho ngần ấy mẫu 16-bit: quá 4 GB thì phải dùng RF64."""
    return "RF64" if mau * 2 > WAV_TOI_DA else "WAV"


def ghep(cac_wav, nghi, ra):
    """Ghép thành một file wav, trả về [(bắt đầu, kết thúc)] từng câu, tính bằng giây."""
    ra, moc, t = Path(ra), [], 0
    tam = ra.with_name(ra.name + ".tam"); tong = sum(os.path.getsize(f) for f in cac_wav) / 2 + sum(nghi) * SR
    with sf.SoundFile(tam, "w", SR, 1, "PCM_16", format=dang_wav(tong)) as o:
        for i, (f, n) in enumerate(zip(cac_wav, nghi)):
            x = sf.read(f, dtype="float32")[0]
            o.write(x); moc.append((t / SR, (t + len(x)) / SR)); t += len(x)
            if i < len(cac_wav) - 1:
                z = int(n * SR); o.write(np.zeros(z, "float32")); t += z
    os.replace(tam, ra)
    return moc
