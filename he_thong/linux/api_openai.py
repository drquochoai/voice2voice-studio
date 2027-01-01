"""API đọc chữ theo chuẩn OpenAI, để phần mềm khác trên máy này gọi: /v1/models, /v1/audio/voices, /v1/audio/speech.
/v1/audio/config (ngoài chuẩn) tự giới thiệu: giọng, cấu hình, cách gửi nên dùng và các tùy chọn, để bên gọi tự vẽ ô chọn.
Bài gọi qua đây chen trước các bài đang xếp hàng và không lưu vào "Bài đã đọc". Đọc xong câu nào gửi câu đó, nên bên gọi nghe được ngay.
"input" là nội dung file SRT/VTT thì đọc khớp từng mốc giờ và trả về một file dài đúng bằng phụ đề (61s-short-studio gọi kiểu này).
Khóa API và lựa chọn "luôn sẵn sàng" nằm ở W/api.json (chỉ root đọc được)."""
import asyncio, hmac, json, os, queue, re, secrets, subprocess, threading, unicodedata, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, soundfile as sf
from fastapi import Body, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
import dich as D
import doi_doc
import phong_thu as P
import phu_de
import tieng as T

W = Path(os.environ.get("W", "/root/giong"))
CAI, MODEL = W / "api.json", "voice2voice"
# tên giọng có sẵn của OpenAI: phần mềm khác hay gửi sẵn các tên này, khi đó dùng giọng mặc định
GIONG_OPENAI = {"", "default", "alloy", "ash", "ballad", "cedar", "coral", "echo", "fable", "marin", "nova", "onyx", "sage", "shimmer", "verse"}
DANG = {"mp3": ("audio/mpeg", ["-b:a", "160k", "-write_xing", "0", "-f", "mp3"]), "opus": ("audio/ogg", ["-c:a", "libopus", "-b:a", "64k", "-f", "ogg"]),
        "aac": ("audio/aac", ["-c:a", "aac", "-b:a", "160k", "-f", "adts"]), "flac": ("audio/flac", ["-f", "flac"]), "wav": ("audio/wav", None), "pcm": ("audio/pcm", None)}
TOI_DA_CHU, TOI_DA_CHO = 100_000, 40
# Thêm tùy chọn mới cho /v1/audio/speech thì khai ở đây, phần mềm gọi tự hiện ra. "for": chỉ có tác dụng với kiểu gửi đó
TUY_CHON = [dict(name="speed", type="number", min=0.6, max=1.5, step=0.05, default=1.0, label="Tốc độ đọc", help="1 là tốc độ tự nhiên của giọng"),
            dict(name="max_speed", type="number", min=1.0, max=2.0, step=0.1, default=1.3, label="Đọc nhanh tối đa", help="Khi câu dài hơn chỗ trống của nó", **{"for": "srt"}),
            dict(name="merge_cues", type="boolean", default=True, label="Nối câu bị cắt giữa chừng", help="Nghe liền mạch hơn; tắt đi thì dòng nào cũng đúng mốc", **{"for": "srt"}),
            dict(name="response_format", type="select", options=list(DANG), default="wav", label="Loại file âm thanh", help="wav đúng mốc giờ nhất")]


def cai():
    try:
        return {"khoa": "", "luon": False, **json.loads(CAI.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return {"khoa": "", "luon": False}


def dung_khoa(rq):
    """Lời gọi có mang đúng khóa không. Chưa đặt khóa thì luôn là không."""
    k = cai()["khoa"]; gui = rq.headers.get("authorization", "").removeprefix("Bearer ").strip()
    return bool(k) and hmac.compare_digest(k.encode(), gui.encode())


def hong(chu, ma=400, kieu="invalid_request_error"):
    return JSONResponse({"error": {"message": str(chu), "type": kieu, "param": None, "code": None}}, ma)


def gon_ten(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower().replace("đ", "d")) if not unicodedata.combining(c)).strip()


class Api:
    def __init__(self, app, may, H):
        self.MAY, self.H, self.luong, self.dang = may, H, ThreadPoolExecutor(TOI_DA_CHO * 2 + 4), 0

        @app.get("/v1/models")
        def models():
            return {"object": "list", "data": [{"id": x, "object": "model", "created": 0, "owned_by": "local"} for x in (MODEL, "tts-1", "tts-1-hd", "gpt-4o-mini-tts")]}

        def cac_giong():
            ds = [g for g in sorted(H.CAC.glob("*")) if H.TEN.match(g.name) and (g / "MODEL/mau.txt").exists()]; md = H.gan_nhat()
            return [{"id": g.name, "name": g.name, "language": T.cua(g)[0], "default": bool(md and md.name == g.name), "presets": H.PT().ten_cau_hinh(g), "default_preset": H.PT()._mac_dinh(g)} for g in ds]

        @app.get("/v1/audio/voices")
        def voices():
            return {"voices": cac_giong()}

        @app.get("/v1/audio/config")
        def cau_hinh():
            return {"object": "audio.config", "app": "Voice2Voice Studio", "version": H.BAN, "endpoint": "/audio/speech", "inputs": ["text", "srt", "vtt"], "preset_separator": "|",
                    "recommended": {"model": MODEL, "send_mode": "srt", "response_format": "wav"}, "models": [MODEL], "voices": cac_giong(), "options": TUY_CHON}

        @app.post("/v1/audio/speech")
        async def speech(rq: Request):
            if self.dang >= TOI_DA_CHO:
                return hong("Too many requests are waiting.", 429, "rate_limit_error")
            try:
                d = await rq.json()
                if not isinstance(d, dict):
                    raise ValueError
            except ValueError:
                return hong("The request body must be a JSON object.")
            self.dang += 1
            try:
                return await self._doc(d, rq)
            except HTTPException as e:
                return hong(e.detail, e.status_code)
            finally:
                self.dang -= 1

        @app.get("/api/api")
        def xem():
            """Cho cửa sổ phần mềm xem, kèm khóa để người dùng chép."""
            c = cai(); return dict(khoa=c["khoa"], luon=c["luon"])

        @app.post("/api/api")
        def dat(d: dict = Body()):
            c = cai()
            if "co_khoa" in d:
                c["khoa"] = "v2v-" + secrets.token_urlsafe(24) if d["co_khoa"] else ""
            if "luon" in d:
                c["luon"] = bool(d["luon"])
                r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", H.win(H.GOC / "he_thong/cua_so/tu_mo.ps1"), *(["-Bat"] if c["luon"] else [])], capture_output=True, cwd="/mnt/c")
                if r.returncode:
                    H.loi("Windows không cho đặt tự mở. " + r.stdout.decode("utf-8", "ignore").strip()[-200:])
            D.ghi_kin(CAI, c); return xem()

    def _giong(self, voice):
        v = voice.get("id") if isinstance(voice, dict) else voice
        ten, _, ch = str(v or "").partition("|"); ten = ten.strip()
        cac = [g.name for g in self.H.CAC.glob("*") if self.H.TEN.match(g.name) and (g / "MODEL/mau.txt").exists()]
        if ten in cac:
            return ten, ch.strip()
        if co := [x for x in cac if gon_ten(x) == gon_ten(ten)]:        # "giong thu" vẫn hiểu là "Giọng thử"
            return co[0], ch.strip()
        if (cu := self.H.ten_cu(ten)) and cu.name in cac:          # giọng đã đổi tên, phần mềm gọi vẫn còn dùng tên cũ
            return cu.name, ch.strip()
        if ten.lower() in GIONG_OPENAI:
            return "", ch.strip()
        raise HTTPException(400, f"Unknown voice '{ten[:60]}'. Available: {', '.join(cac) or 'none'}")

    async def _doc(self, d, rq):
        chu = str(d.get("input") or "").strip(); srt = phu_de.la_phu_de(chu)
        dang = str(d.get("response_format") or ("wav" if srt else "mp3"))       # mp3 chèn thêm vài chục ms lặng ở đầu, nên phụ đề mặc định trả wav cho đúng mốc
        if not re.search(r"\w", chu):
            raise HTTPException(400, "'input' must contain text.")
        if len(chu) > TOI_DA_CHU * (4 if srt else 1):
            raise HTTPException(400, f"'input' is too long (max {TOI_DA_CHU * (4 if srt else 1)} characters).")
        if dang not in DANG:
            raise HTTPException(400, f"'response_format' must be one of: {', '.join(DANG)}.")
        if d.get("stream_format") not in (None, "audio"):
            raise HTTPException(400, "Only stream_format 'audio' is supported.")
        try:
            td = float(d.get("speed") or 1)
        except (TypeError, ValueError):
            raise HTTPException(400, "'speed' must be a number.") from None
        chay = asyncio.get_running_loop().run_in_executor
        ten, ch = self._giong(d.get("voice"))
        v = await chay(self.luong, lambda: self.H.nhan_chung(dict(giong=ten, cau_hinh=ch, toc_do=td)))
        if srt:
            return await self._srt(chu, d, v, dang, rq)
        q, dung, am, m = queue.Queue(), threading.Event(), v["ch"]["am"], v["ch"]["model"]
        g = self.H.CAC / v["giong"]; _, tm = self.H.noi_model(g, v["moc"]); nguyen = bool(am["vang"] or am["tan_so"] != P.SR)        # vang và tần số lấy mẫu phải làm trên cả bài

        def doc():
            if dung.is_set():
                return
            c = self.MAY.doi.tach([chu], T.cua(g)[0])[0]; da = 0
            if not c:
                raise HTTPException(400, "'input' has nothing to read.")
            nghi = self.MAY.nghi(dict(v, nghi=[x[2] for x in c])); nghi[-1] = 0

            def bao(ra, xong):
                nonlocal da
                while da in xong:
                    q.put((ra[da], nghi[da])); da += 1
            self.MAY.doi.doc(g, tm, [x[1] for x in c], v["toc_do"] * m["toc_do"], m["buoc"], bao=bao, dung=dung.is_set, **self.MAY._ts(m))

        def nen():
            try:
                self.MAY.goi_gap(doc, 3 * 3600); q.put(None)
            except BaseException as e:
                q.put(e)
        viec = self.luong.submit(nen)

        def lay():
            """PCM 16 bit của câu kế tiếp; b"" là hết."""
            x = q.get()
            if x is None:
                return b""
            if isinstance(x, BaseException):
                raise x
            a = sf.read(P.chinh_cac([x[0]], am)[0], dtype="float32")[0]
            return (np.clip(np.concatenate([a, np.zeros(int(x[1] * P.SR), "float32")]), -1, 1) * 32767).astype("<i2").tobytes()
        try:            # chờ câu đầu rồi mới trả lời, để lỗi nào cũng thành mã lỗi HTTP chứ không phải file cụt
            dau = await chay(self.luong, lay)
            if not dau:
                raise RuntimeError("Không đọc được câu nào.")
            loai, ts = DANG[dang]
            if nguyen or dang == "wav":
                return Response(await chay(self.luong, lambda: self._ca_bai(dau, lay, am, dang)), media_type=loai)
        except HTTPException:
            raise
        except (Exception, asyncio.CancelledError) as e:
            dung.set(); viec.cancel()
            if isinstance(e, asyncio.CancelledError):
                raise
            raise HTTPException(503 if "tạo giọng" in str(e) else 500, str(e)) from None
        return StreamingResponse(self._dong(dau, lay, ts, dung), media_type=loai)

    async def _srt(self, chu, d, v, dang, rq):
        """Đọc phụ đề đúng giờ. Thêm ngoài chuẩn OpenAI: "max_speed" (1 đến 2, mặc định 1.3) là mức đọc nhanh tối đa khi câu dài hơn chỗ trống;
        "merge_cues": false thì đọc rời từng khung, khung nào cũng đúng mốc nhưng câu bị cắt ngang nghe sẽ cụt."""
        # chỉ nối khung bị cắt ngang giữa cụm từ. Có dấu phẩy thì ngắt được, để khung sau vào đúng mốc của nó
        ds = phu_de.doc(chu.encode(), "api.srt"); doan = phu_de.gom(ds, 0 if d.get("merge_cues") is False else 220, ".?!…:;,\"”。？！，；、")
        if not doan:
            raise HTTPException(400, "The SRT in 'input' has no text to read.")
        if doan[-1]["end"] > 6 * 3600:
            raise HTTPException(400, "The SRT is longer than 6 hours. Use the subtitle tab instead.")
        try:
            nhanh = min(2.0, max(1.0, float(d.get("max_speed") or 1.3)))
        except (TypeError, ValueError):
            raise HTTPException(400, "'max_speed' must be a number.") from None
        v.update(doan=doan, nhanh=nhanh, giu_moc=True); g, m, am, dung = self.H.CAC / v["giong"], v["ch"]["model"], v["ch"]["am"], threading.Event()
        _, tm = self.H.noi_model(g, v["moc"]); tam = W / "tam" / f"api_{uuid.uuid4().hex}.wav"; tam.parent.mkdir(exist_ok=True)

        def doc():
            if dung.is_set():
                return
            c = self.MAY._tach_doan(v); v.update(cau=[x[0] for x in c], nghi=[x[2] for x in c])

            def mot(td):
                td = [x * m["toc_do"] for x in td] if isinstance(td, list) else td * m["toc_do"]
                ra = self.MAY.doi.doc(g, tm, [x[1] for x in c], td, m["buoc"], dung=dung.is_set, **self.MAY._ts(m))
                return ra and P.chinh_cac(ra, am)
            return (ra := mot(v["toc_do"])) and self.MAY._khop_gio(v, ra, mot, doan[-1]["end"], tam)

        def lam():
            try:
                r = self.MAY.goi_gap(doc, 3 * 3600)
                return r and (self._ra_dang(tam, dang), r)
            finally:
                tam.unlink(missing_ok=True)
        viec = asyncio.get_running_loop().run_in_executor(self.luong, lam)
        try:
            while not (await asyncio.wait([viec], timeout=1))[0]:
                if await rq.is_disconnected():      # bên gọi bỏ đi rồi thì thôi, trả máy cho việc khác
                    dung.set()
            r = viec.result()
        except asyncio.CancelledError:
            dung.set(); raise
        except HTTPException:
            raise
        except Exception as e:
            if dung.is_set():
                return Response(status_code=499)
            raise HTTPException(503 if "tạo giọng" in str(e) else 500, str(e)) from None
        if not r:
            return Response(status_code=499)
        am_thanh, (_, dai, tre) = r
        return Response(am_thanh, media_type=DANG[dang][0], headers={"X-Audio-Duration": f"{max(dai, doan[-1]['end']):.3f}", "X-Late-Cues": str(len(tre))})

    @staticmethod
    def _ra_dang(tam, dang):
        if dang == "wav":
            return tam.read_bytes()
        duoi = ["-f", "s16le", "-ar", str(P.SR)] if dang == "pcm" else DANG[dang][1]
        r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(tam), *duoi, "-"], capture_output=True)
        if r.returncode:
            raise RuntimeError("ffmpeg: " + r.stderr.decode("utf-8", "ignore")[-200:])
        return r.stdout

    @staticmethod
    def _ca_bai(dau, lay, am, dang):
        tam = W / "tam" / f"api_{uuid.uuid4().hex}.wav"; tam.parent.mkdir(exist_ok=True)
        try:
            with sf.SoundFile(tam, "w", P.SR, 1, "PCM_16") as o:
                while dau:
                    o.write(np.frombuffer(dau, "<i2")); dau = lay()
            P.ca_bai_file(tam, am)
            return Api._ra_dang(tam, dang)
        finally:
            tam.unlink(missing_ok=True)

    async def _dong(self, dau, lay, ts, dung):
        """Gửi dần. Bên gọi ngắt giữa chừng thì ngừng đọc luôn."""
        chay, p = asyncio.get_running_loop().run_in_executor, None
        try:
            if ts is None:
                while dau:
                    yield dau
                    dau = await chay(self.luong, lay)
                return
            p = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "s16le", "-ar", str(P.SR), "-ac", "1", "-i", "-", *ts, "-flush_packets", "1", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            loi = []

            def nap(b=dau):
                try:
                    while b:
                        p.stdin.write(b); p.stdin.flush(); b = lay()
                except Exception as e:
                    loi.append(e)
                finally:
                    try:
                        p.stdin.close()
                    except OSError:
                        pass
            self.luong.submit(nap)
            while b := await chay(self.luong, p.stdout.read1, 65536):
                yield b
            if loi and not dung.is_set():
                raise loi[0]        # đứt kết nối để bên gọi biết là file chưa trọn
        finally:
            dung.set()
            if p and p.poll() is None:
                p.kill()
            if p:
                threading.Thread(target=p.wait, daemon=True).start()
