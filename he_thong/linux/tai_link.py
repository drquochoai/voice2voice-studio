"""Lấy tiếng từ link (YouTube, TikTok, Facebook, Vimeo, SoundCloud) bỏ vào CAC_GIONG/<giọng>/VIDEO để tạo giọng. Chỉ tải phần tiếng nên nhanh.
Công cụ tải là yt-dlp, chỉ cài khi người dùng dùng lần đầu, vào W/yt, tách khỏi thư viện của phần mềm. Không khóa phiên bản: YouTube đổi luôn, bản cũ vài tháng là hỏng.
Danh sách đang tải nằm ở TIEN_DO/link.json, tắt máy giữa chừng thì lần mở sau tải tiếp."""
import json, os, re, shutil, subprocess, sys, threading, time, traceback, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fastapi import Body
from tien_do import CO_TIENG

W = Path(os.environ.get("W", "/root/giong"))
YT, TAM = W / "yt", W / "tam" / "link"
TRANG = ("youtube.com", "youtu.be", "tiktok.com", "facebook.com", "fb.watch", "vimeo.com", "soundcloud.com")
TOI_DA, CU = 200, 7 * 86400        # số video lấy trong một kênh; công cụ cũ hơn ngần này thì cập nhật trước khi tải


class LoiLink(RuntimeError):
    pass


def sach_link(u):
    """Chỉ nhận link của các trang đã biết: link lạ có thể trỏ vào máy này hoặc mạng nội bộ."""
    u = str(u or "").strip()
    if re.fullmatch(r"@[\w.-]{2,60}", u):        # chỉ gõ tên kênh
        u = "https://www.youtube.com/" + u
    u = u if "://" in u else "https://" + u
    try:
        p = urllib.parse.urlsplit(u); may = (p.hostname or "").lower(); cong = p.port
    except ValueError:
        may = ""
    if not may or p.scheme not in ("http", "https") or p.username or cong or len(u) > 2000 or re.search(r"[\s\x00-\x1f]", u) or not any(may == t or may.endswith("." + t) for t in TRANG):
        raise LoiLink(f"Không nhận link này: {u[:80]}. Hãy dùng link YouTube, TikTok, Facebook, Vimeo hoặc SoundCloud.")
    duong, hoi = p.path.rstrip("/"), urllib.parse.parse_qs(p.query)
    if may.endswith("youtube.com"):
        if duong == "/watch" and hoi.get("v"):        # link đang xem trong một danh sách: chỉ lấy video đó
            return "https://www.youtube.com/watch?v=" + urllib.parse.quote(hoi["v"][0], safe="-_")
        if re.fullmatch(r"/(@[^/]+|(channel|c|user)/[^/]+)(/featured)?", duong):
            return "https://www.youtube.com" + duong.removesuffix("/featured") + "/videos"
    return urllib.parse.urlunsplit(("https", p.netloc, p.path, p.query, ""))


def _moi_truong():
    return {**os.environ, "PYTHONPATH": str(YT), "PATH": f"{YT / 'bin'}:{os.environ.get('PATH', '')}", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}


_khoa_cai = threading.Lock()


def cai(moi=False):
    """Cài hoặc cập nhật yt-dlp. Cập nhật không được thì cứ dùng bản đang có."""
    with _khoa_cai:
        dau = YT / ".xong"; co = dau.exists()
        if co and not moi and time.time() - dau.stat().st_mtime < CU or co and time.time() - dau.stat().st_mtime < 600:
            return
        t = W / "yt.moi"; shutil.rmtree(t, ignore_errors=True)
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-cache-dir", "--target", str(t), "yt-dlp[default,deno]"], capture_output=True, text=True)
        if r.returncode:
            shutil.rmtree(t, ignore_errors=True); print("Cai yt-dlp loi:", r.stderr[-500:], flush=True)
            if co:
                return
            raise LoiLink("Chưa cài được công cụ tải. Hãy kiểm tra mạng rồi thử lại.")
        (t / ".xong").touch(); shutil.rmtree(YT, ignore_errors=True); os.replace(t, YT)


def _lenh(*a):
    return [sys.executable, "-P", "-W", "ignore", "-m", "yt_dlp", "--ignore-config", "--no-cache-dir", "--ies", "default,-generic", "--socket-timeout", "20", "--no-warnings", "--color", "never", *a]


def _ly_do(chu):
    d = [x for x in chu.splitlines() if x.startswith("ERROR")]; c = d[-1] if d else chu.strip()[-200:]
    for mau, noi in (("private video|members-only|join this channel", "Video riêng tư hoặc chỉ dành cho hội viên."), ("confirm your age|age-restricted", "Video giới hạn tuổi nên không tải được."),
                     ("not a bot|HTTP Error 429", "YouTube đang chặn vì tải nhiều. Hãy chờ vài giờ rồi thử lại."), ("unavailable|removed|does not exist|HTTP Error 404", "Video không còn hoặc không xem được ở nước này."),
                     ("unable to download|timed out|resolve|urlopen", "Không kết nối được. Hãy kiểm tra mạng.")):
        if re.search(mau, c, re.I):
            return noi
    return re.sub(r"^ERROR:\s*(\[[^\]]*\]\s*)?", "", c)[:200] or "Không tải được."


def xem(cac):
    """Liệt kê video trong các link. Trả về [{id, url, ten, dai (giây, None là không rõ), kenh}]."""
    cac = list(dict.fromkeys(sach_link(u) for u in cac))[:30]
    if not cac:
        raise LoiLink("Hãy dán ít nhất một link.")
    cai()

    def mot(u, lan=0):
        try:
            r = subprocess.run(_lenh("--flat-playlist", "--playlist-end", str(TOI_DA), "-J", "--", u), capture_output=True, text=True, env=_moi_truong(), cwd=W, timeout=180)
        except subprocess.TimeoutExpired:
            return LoiLink("Trang này trả lời quá lâu. Hãy thử lại.")
        if r.returncode:
            if not lan:         # hay hỏng vì công cụ đã cũ: cập nhật rồi thử lại
                cai(True); return mot(u, 1)
            return LoiLink(_ly_do(r.stderr))
        d, ra = json.loads(r.stdout), []
        for x in d["entries"] if "entries" in d else [d]:
            if not x or x.get("live_status") in ("is_live", "is_upcoming") or x.get("availability") in ("private", "subscriber_only", "premium_only"):
                continue
            try:
                ra.append(dict(id=str(x["id"]), url=sach_link(x.get("webpage_url") or x.get("url")), ten=str(x.get("title") or x["id"])[:200], dai=x.get("duration"), kenh=str(x.get("channel") or x.get("uploader") or d.get("channel") or d.get("title") or "")[:80]))
            except (LoiLink, KeyError):
                pass
        return ra
    with ThreadPoolExecutor(4) as nhom:
        kq = list(nhom.map(mot, cac))
    ra, hong = {}, [str(x) for x in kq if isinstance(x, Exception)]
    for ds in kq:
        for x in ds if isinstance(ds, list) else []:
            ra.setdefault(x["id"], x)
    if not ra:
        raise LoiLink(hong[0] if hong else "Không thấy video nào trong link này.")
    return dict(ds=list(ra.values()), loi=list(dict.fromkeys(hong)))


class TaiLink:
    def __init__(self, app, H):
        self.H, self.viec, self.khoa, self.nhom = H, {}, threading.RLock(), ThreadPoolExecutor(4)

        def goi(f, *a):
            try:
                return f(*a)
            except LoiLink as e:
                H.loi(str(e))

        @app.post("/api/link/xem")
        def xem_link(d: dict = Body()):
            return goi(xem, [x for x in re.split(r"[\s,]+", str(d.get("link") or "")[:20000]) if x])

        @app.post("/api/giong/{ten}/link")
        def them(ten: str, d: dict = Body()):
            """{"ds": [{id, url, ten, dai}], "dong_y": true, "tu_train": bool}"""
            g = H.thu_muc(ten)
            if d.get("dong_y") is not True:
                H.loi("Hãy xác nhận đây là giọng của bạn, hoặc người nói đã đồng ý.")
            if (g / "TIEN_DO/train/train.tsv").exists():
                H.loi("Giọng này đã chốt dữ liệu. Muốn dùng file khác thì tạo giọng mới.")
            if shutil.disk_usage(H.GOC).free < 5e9:
                H.loi("Ổ đĩa sắp đầy, hãy dọn bớt rồi tải.")
            ds = [dict(id=re.sub(r"[^\w-]", "_", str(x.get("id")), flags=re.A)[:64], url=goi(sach_link, x.get("url")), ten=str(x.get("ten") or "")[:200], dai=x.get("dai"), tt="cho") for x in (d.get("ds") or [])[:500] if isinstance(x, dict)]
            if not ds:
                H.loi("Hãy chọn ít nhất một video.")
            with self.khoa:
                cu = self._doc(g); co = {x["id"] for x in cu["ds"] if x["tt"] in ("cho", "dang")}
                cu.update(ds=[x for x in cu["ds"] if x["tt"] in ("cho", "dang")] + [x for x in ds if x["id"] not in co], dung=False, tu_train=bool(d.get("tu_train")))
                self._chay(g, cu)
            return {}

        @app.post("/api/giong/{ten}/link/dung")
        def dung(ten: str):
            v = self._doc(H.thu_muc(ten)); v["dung"] = True
            for p in list(v.get("tien_trinh", ())):        # ngắt ngay, không đợi nó in dòng kế tiếp
                p.kill()
            self._ghi(H.CAC / ten, v); return {}

        @app.post("/api/giong/{ten}/link/tiep")
        def tiep(ten: str):
            g = H.thu_muc(ten)
            with self.khoa:
                v = self._doc(g); v["dung"] = False
                for x in v["ds"]:
                    if x["tt"] == "loi":
                        x.update(tt="cho", loi="")
                self._chay(g, v)
            return {}

    def _doc(self, g):
        if g.name not in self.viec:
            self.viec[g.name] = self.H.doc_json(g / "TIEN_DO/link.json") or dict(ds=[], dung=False, tu_train=False)
        return self.viec[g.name]

    def _ghi(self, g, v):
        with self.khoa:
            d = json.loads(json.dumps({k: v[k] for k in ("ds", "dung", "tu_train")}))         # chụp lại một lần, vì các luồng tải vẫn đang sửa
            (g / "TIEN_DO").mkdir(exist_ok=True); self.H.ghi_json(g / "TIEN_DO/link.json", d)

    def _chay(self, g, v):
        """Mỗi giọng một luồng điều phối; đang có thì nó tự thấy video mới."""
        self._ghi(g, v)
        if not v.get("chay"):
            v["chay"] = True; threading.Thread(target=self._lam, args=(g, v), daemon=True).start()

    def lam_do(self):
        """Lúc mở phần mềm: tải tiếp phần dở."""
        for p in self.H.CAC.glob("*/TIEN_DO/link.json"):
            g = p.parents[1]; v = self._doc(g)
            if not v["dung"] and any(x["tt"] in ("cho", "dang") for x in v["ds"]):
                for x in v["ds"]:
                    x["tt"] = "cho" if x["tt"] == "dang" else x["tt"]
                with self.khoa:
                    self._chay(g, v)

    def dang(self, ten):
        return bool((self.viec.get(ten) or {}).get("chay"))

    def ban(self):
        return any(v.get("chay") for v in list(self.viec.values()))

    def tom(self, g):
        """Cho giao diện: None nếu không có gì để nói."""
        v = self._doc(g); ds = v["ds"]; cho = [x for x in ds if x["tt"] in ("cho", "dang")]; hong = [x for x in ds if x["tt"] == "loi"]
        if not cho and not hong:
            return None
        xong = len(ds) - len(cho)
        return dict(dang=bool(v.get("chay")), xong=xong, tong=len(ds), phan=round((xong + sum(x.get("phan", 0) for x in cho)) / len(ds), 3), tu_train=v["tu_train"],
                    loi=[f"{x['ten'] or x['id']}: {x.get('loi')}" for x in hong][:20])

    def _lam(self, g, v):
        from concurrent.futures import FIRST_COMPLETED, wait
        chay = set()
        while True:
            try:
                with self.khoa:
                    while len(chay) < 3 and not v["dung"] and (x := next((x for x in v["ds"] if x["tt"] == "cho"), None)):
                        x["tt"] = "dang"; chay.add(self.nhom.submit(self._tai, g, v, x))
                    if not chay:
                        v["chay"] = False; break
                xong, chay = wait(chay, timeout=2, return_when=FIRST_COMPLETED)
                if xong:
                    self._ghi(g, v)
            except Exception:
                traceback.print_exc(); v["chay"] = False; return
        if v["tu_train"] and not v["dung"] and any(x["tt"] == "xong" for x in v["ds"]):
            v["tu_train"] = False; self._ghi(g, v)
            try:
                self.H.train(g.name)
            except Exception as e:
                print("Chua tu tao giong duoc:", getattr(e, "detail", e), flush=True)
        self._ghi(g, v)

    def _tai(self, g, v, x):
        try:
            self._tai_mot(g, v, x)
        except Exception as e:
            if not isinstance(e, LoiLink):
                traceback.print_exc()
            x.update(tt="loi", loi=str(e)[:300])
        x.pop("phan", None)

    def _tai_mot(self, g, v, x, lan=0):
        kho = g / "VIDEO"; kho.mkdir(exist_ok=True); dau = f"[{x['id']}]"
        if any(dau in f.name and f.suffix.lower() in CO_TIENG for f in kho.iterdir()):        # đã có từ lần trước
            x["tt"] = "xong"; return
        cai(); t = TAM / re.sub(r"[^\w-]", "_", f"{g.name}_{x['id']}"); t.mkdir(parents=True, exist_ok=True)
        p = subprocess.Popen(_lenh("--no-playlist", "--match-filters", "!is_live & !is_upcoming", "-f", "bestaudio[ext=m4a]/bestaudio/best", "-N", "4", "--max-filesize", "3G", "--retries", "5", "--newline", "--no-mtime",
                                   "--progress-template", "download:PHAN %(progress._percent_str)s", "-o", str(t / "tieng.%(ext)s"), "--", x["url"]),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=_moi_truong(), cwd=W)
        v.setdefault("tien_trinh", set()).add(p)
        loi = []; doc = threading.Thread(target=lambda: loi.append(p.stderr.read()), daemon=True); doc.start()
        for d in p.stdout:
            if m := re.search(r"PHAN\s+([\d.]+)%", d):
                x["phan"] = float(m[1]) / 100
            if v["dung"]:
                p.kill()
        p.wait(); v["tien_trinh"].discard(p); doc.join(5)
        if v["dung"]:           # phần tải dở còn trong thư mục tạm, tải tiếp được
            x["tt"] = "cho"; return
        f = next((f for f in t.iterdir() if f.stem == "tieng" and f.suffix != ".part"), None)
        if p.returncode or not f:
            if not lan and p.returncode:
                cai(True); return self._tai_mot(g, v, x, 1)
            raise LoiLink(_ly_do(loi[0]) if p.returncode else "Video đang phát trực tiếp hoặc quá lớn.")
        duoi = f.suffix.lower() if f.suffix.lower() in CO_TIENG else ".mkv"
        dich = kho / f"{self.H.ten_sach(x['ten'], 80) or 'video'} {dau}{duoi}"; nua = dich.with_name(dich.name + ".dang_chep")
        try:
            shutil.copyfile(f, nua); os.replace(nua, dich)
        finally:
            nua.unlink(missing_ok=True)
        shutil.rmtree(t, ignore_errors=True); x["tt"] = "xong"
