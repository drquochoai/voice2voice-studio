"""Bộ đọc: giữ model trong bộ nhớ, đọc nhiều câu một lượt.
Đo trên Radeon 8060S (6 câu): bản gốc 9,2 giây, sau _tang_toc() 4,7 giây, âm thanh lệch 0,16%. Gộp quá 6 câu không nhanh thêm."""
import hashlib, json, os, re, threading, time
from collections import OrderedDict
from pathlib import Path
import numpy as np, soundfile as sf
import chay  # noqa: F401  (các bản vá phải nạp trước zipvoice)
import phong_thu
import torch
import torch.nn.functional as F
import zipvoice.models.modules.scaling as S
from vocos import Vocos
from zipvoice.models.zipvoice import ZipVoice
from zipvoice.tokenizer.tokenizer import SimpleTokenizer
from zipvoice.utils.feature import VocosFbank
from zipvoice.utils.infer import add_punctuation, load_prompt_wav, remove_silence, rms_norm
from zipvoice.vizipvoice import get_sentence_inference_params, normalize_vietnamese_text

SR, GON = 24000, 0.1            # GON: hệ số đặc trưng của ZipVoice
NHO = Path(os.environ["W"]) / "nho_cau"      # câu đã đọc; đọc lại bài cũ hay sửa vài chữ thì chỉ đọc câu mới
NHO_TOI_DA = 2_000_000_000
CAU_DAI, LUOT_CAU, LUOT_CHU = 240, 6, 1200


def _tang_toc():
    """Chỉ dùng khi đọc (không dùng khi train): bỏ các lớp chỉ có tác dụng lúc train, tính hàm kích hoạt trực tiếp."""
    def kich_hoat(lech, tru):
        return lambda self, x: F.softplus(x - lech) - 0.08 * x - tru

    def kich_hoat_nhan(self, x):
        lech, tru = (4.0, 0.035) if self.activation == "SwooshL" else (1.0, 0.313261687)
        return F.linear(F.softplus(x - lech) - 0.08 * x - tru, self.weight, self.bias)
    S.SwooshL.forward, S.SwooshR.forward = kich_hoat(4.0, 0.035), kich_hoat(1.0, 0.313261687)
    S.ActivationDropoutAndLinear.forward = kich_hoat_nhan
    for lop in (S.Balancer, S.Whiten, S.Identity):
        lop.forward = lambda self, x, *a, **k: x


def _sang_16bit(m):
    """Đổi phần nặng sang 16-bit một lần lúc nạp, thay vì để autocast đổi lại ở mỗi bước."""
    m.fm_decoder.half()
    m.fm_decoder.time_embed.register_forward_pre_hook(lambda _, a: (a[0].half(),))
    goc, h = m.solver.model.model_func, torch.float16

    def ham(t, xt, text_condition, speech_condition, padding_mask=None, guidance_scale=None):
        return goc(t=t.to(h), xt=xt.to(h), text_condition=text_condition.to(h), speech_condition=speech_condition.to(h),
                   padding_mask=padding_mask, guidance_scale=guidance_scale).float()
    m.solver.model.model_func = ham
    # bảng vị trí được tạo lại (bằng số 32-bit) mỗi khi gặp câu dài hơn trước: ép về 16-bit
    for lop in m.fm_decoder.modules():
        if hasattr(lop, "extend_pe"):
            def mo_rong(x, *a, _lop=lop, _goc=lop.extend_pe, **k):
                _goc(x, *a, **k); _lop.pe = _lop.pe.to(x.dtype)
            lop.extend_pe = mo_rong


def tach_cau(chu):
    """Văn bản -> [(câu gốc, câu đã đổi số/viết tắt thành chữ, nghỉ sau câu)]. Dòng mới nghỉ lâu hơn dấu chấm."""
    ra = []
    for dong in filter(None, map(str.strip, chu.replace("\ufeff", "").splitlines())):
        manh = []
        for c in re.split(r"(?<=[.?!…])\s+", dong):
            while len(c) > CAU_DAI:       # câu quá dài: ngắt ở dấu phẩy, không có thì ở khoảng trắng
                k = max(c.rfind(d, 60, CAU_DAI) for d in (", ", "; ", ": "))
                k = k + 1 if k > 0 else c.rfind(" ", 60, CAU_DAI)
                k = k if k > 0 else CAU_DAI
                manh.append((c[:k].strip(), 0.08)); c = c[k:].strip()
            manh.append((c, 0.18))
        manh = [(c, n) for c, n in manh if re.search(r"\w", c)]
        for i, (c, n) in enumerate(manh):
            doc = normalize_vietnamese_text(c)
            if re.search(r"\w", doc):
                ra.append((c, add_punctuation(doc), 0.45 if i == len(manh) - 1 else n))
    return ra


def _ghi_wav(f, x):
    tam = f.with_name(f"_{os.getpid()}_{threading.get_ident()}_{f.name}")
    with open(tam, "wb") as o:
        sf.write(o, x, SR, subtype="PCM_16", format="WAV"); o.flush(); os.fsync(o.fileno())
    os.replace(tam, f)


class BoDoc:
    def __init__(self, may=None):
        self.may = torch.device(may or ("cuda" if torch.cuda.is_available() else "cpu"))
        _tang_toc()
        torch.set_num_threads(8)
        self.vocos = Vocos.from_pretrained("charactr/vocos-mel-24khz").to(self.may).eval()
        self.dac_trung = VocosFbank()
        self.model, self.mau = OrderedDict(), {}
        NHO.mkdir(parents=True, exist_ok=True)

    def mo(self, thu_muc):
        """Trả về (model, bộ chữ). Giữ 3 model gần nhất (mỗi model ~0,5 GB)."""
        d = Path(thu_muc)
        f = max(d.glob("checkpoint-*.pt"), key=lambda p: int(p.stem.split("-")[1]))
        khoa = (str(f), f.stat().st_mtime_ns)
        if khoa in self.model:
            self.model.move_to_end(khoa); return self.model[khoa]
        cau_hinh = next(p for p in (d / "config.json", d / "model.json") if p.is_file())
        bo_chu = SimpleTokenizer(token_file=str(d / "tokens.txt"))
        m = ZipVoice(**json.loads(cau_hinh.read_text(encoding="utf-8"))["model"], vocab_size=bo_chu.vocab_size, pad_id=bo_chu.pad_id)
        # weights_only: giọng nhận từ người khác mà có mã lạ thì từ chối
        m.load_state_dict(torch.load(f, map_location="cpu", weights_only=True)["model"], strict=True)
        m = m.to(self.may).eval()
        if self.may.type == "cuda":
            _sang_16bit(m)
        self.model[khoa] = (m, bo_chu)
        while len(self.model) > 3:
            self.model.popitem(last=False)
        return self.model[khoa]

    def nha(self):
        """Trả bộ nhớ GPU (khi train, hoặc để không quá lâu)."""
        self.model.clear(); self.mau.clear()
        if self.may.type == "cuda":
            torch.cuda.empty_cache()

    def mo_mau(self, giong, ma=""):
        """Câu mẫu đã xử lý sẵn của một giọng. Model bắt chước câu này nên nó quyết định nhiều nhất đến cao độ, ngữ điệu, màu giọng."""
        g = Path(giong) / (f"PHONG_THU/am_mau/{ma}_mau.wav" if ma else "MODEL/mau.wav")
        w, t = g, g.with_suffix(".txt")
        if not (w.exists() and t.exists()):
            raise RuntimeError("Âm mẫu của cấu hình này đã bị xóa. Hãy mở Phòng thu và chọn âm mẫu khác.")
        dau = hashlib.md5(w.read_bytes() + t.read_bytes()).hexdigest()
        if dau not in self.mau:
            x = remove_silence(load_prompt_wav(str(w), sampling_rate=SR), SR, only_edge=False, trail_sil=200)
            x, rms = rms_norm(x, 0.1)
            dt = self.dac_trung.extract(x, sampling_rate=SR).to(self.may)[None] * GON
            self.mau[dau] = (dt, min(1.0, float(rms) / 0.1), add_punctuation(normalize_vietnamese_text(t.read_text(encoding="utf-8"))))
        return dau, self.mau[dau]

    @torch.inference_mode()
    def _luot(self, model, bo_chu, mau, cau, toc_do, buoc, hat, bam=1.0, t_shift=0.5):
        dt, am_luong, chu_mau = mau
        torch.manual_seed(hat)
        n = len(cau)
        chu = bo_chu.texts_to_token_ids(cau)
        v = torch.tensor(toc_do, device=self.may)
        x, dai, _, _ = model.sample(tokens=chu, prompt_tokens=bo_chu.texts_to_token_ids([chu_mau]) * n,
                                    prompt_features=dt.repeat(n, 1, 1), prompt_features_lens=torch.full((n,), dt.size(1), device=self.may),
                                    speed=v, t_shift=t_shift, duration="predict", num_step=buoc, guidance_scale=bam)
        if not torch.isfinite(x).all():
            raise FloatingPointError("GPU tính sai (nan)")
        x = x.permute(0, 2, 1).float() / GON
        ra = []
        for i in range(n):
            w = self.vocos.decode(x[i:i + 1, :, : int(dai[i])]).squeeze(1).clamp(-1, 1) * am_luong
            w = remove_silence(w.cpu(), SR, only_edge=True, trail_sil=0)[0].numpy().copy()
            k = min(120, len(w) // 2)      # vuốt 5 ms hai đầu cho khỏi lách tách
            if k:
                w[:k] *= np.linspace(0, 1, k); w[-k:] *= np.linspace(1, 0, k)
            ra.append(w)
        return ra

    def doc(self, giong, thu_muc, cau, toc_do=1.0, buoc=16, hat=None, bao=None, dung=None, mau="", bam=1.0, t_shift=0.5, hat_goc=666):
        """cau: danh sách câu đã chuẩn hóa. Trả về danh sách file wav, đúng thứ tự.
        hat: {vị trí: số} để đọc lại một câu theo cách khác. toc_do: một số, hoặc danh sách theo từng câu.
        bao(danh sách file, tập vị trí đã xong) sau mỗi lượt; dung() trả True thì ngừng và trả về None."""
        dau, mau = self.mo_mau(giong, mau)
        f = max(Path(thu_muc).glob("checkpoint-*.pt"), key=lambda p: int(p.stem.split("-")[1]))
        td = toc_do if isinstance(toc_do, list) else [toc_do] * len(cau)
        goc, hat = f"{dau}|{f.parent.name}|{f.stat().st_size}|{f.stat().st_mtime_ns}|{buoc}", hat or {}
        if (bam, t_shift) != (1.0, 0.5):
            goc += f"|{bam:.3f}|{t_shift:.3f}"

        def ten(*k):
            return NHO / (hashlib.md5("|".join(map(str, k)).encode()).hexdigest() + ".wav")

        def co(p):
            if p.exists() and p.stat().st_size > 44:
                os.utime(p); return True

        def gian(i):
            if ra[i] != tho[i] and not co(ra[i]):
                _ghi_wav(ra[i], phong_thu.doi_toc_do(sf.read(tho[i], dtype="float32")[0], td[i]))
        # model luôn đọc ở tốc độ tự nhiên (tho), rồi mới co giãn (ra): đổi tốc độ không phải đọc lại
        tho = [ten(goc, "1.000", hat.get(i, hat_goc), c) for i, c in enumerate(cau)]
        ra = [p if abs(v - 1) < 0.005 else ten(p.stem, f"nhanh{v:.3f}") for p, v in zip(tho, td)]
        thieu = [i for i, p in enumerate(tho) if not co(p)]; xong = set(range(len(cau))) - set(thieu)
        list(phong_thu.NHIEU.map(gian, sorted(xong)))
        if bao:
            bao(ra, xong)
        dau_bai = True      # lượt đầu chỉ 2 câu để nghe được ngay; sau đó xếp câu gần bằng nhau vào một lượt cho đỡ phí
        while thieu:
            k = 2 if dau_bai else 24
            khuc, thieu, dau_bai = sorted(thieu[:k], key=lambda i: len(cau[i])), thieu[k:], False
            while khuc:
                h, lo = hat.get(khuc[0], hat_goc), []
                for i in khuc:
                    if hat.get(i, hat_goc) == h and len(lo) < LUOT_CAU and (not lo or (len(lo) + 1) * len(cau[i]) <= LUOT_CHU):
                        lo.append(i)
                khuc = [i for i in khuc if i not in lo]
                if dung and dung():
                    return None
                model, bo_chu = self.mo(thu_muc)
                # câu 1-4 từ phải đọc chậm lại mới rõ (theo tác giả model)
                v = [get_sentence_inference_params(cau[i], buoc, 1.0)[1] for i in lo]
                for i, w in zip(lo, self._luot(model, bo_chu, mau, [cau[i] for i in lo], v, buoc, h, bam, t_shift)):
                    _ghi_wav(tho[i], w)
                list(phong_thu.NHIEU.map(gian, lo)); xong.update(lo)
                if bao:
                    bao(ra, xong)
        return ra


def don_nho():
    """Bỏ câu cũ nhất khi bộ nhớ câu vượt 2 GB."""
    ds = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in NHO.glob("*.wav")), reverse=True)
    tong = 0
    for luc, co, p in ds:
        tong += co
        if tong > NHO_TOI_DA and time.time() - luc > 86400:
            p.unlink(missing_ok=True)


def ghep(cac_wav, nghi, ra):
    """Ghép thành một file wav, trả về [(bắt đầu, kết thúc)] từng câu, tính bằng giây."""
    ra, moc, t = Path(ra), [], 0
    tam = ra.with_name(ra.name + ".tam")
    with sf.SoundFile(tam, "w", SR, 1, "PCM_16", format="WAV") as o:
        for i, (f, n) in enumerate(zip(cac_wav, nghi)):
            x = sf.read(f, dtype="float32")[0]
            o.write(x); moc.append((t / SR, (t + len(x)) / SR)); t += len(x)
            if i < len(cac_wav) - 1:
                z = int(n * SR); o.write(np.zeros(z, "float32")); t += z
    os.replace(tam, ra)
    return moc
