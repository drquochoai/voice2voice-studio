"""Bộ đọc: một tiến trình riêng, giữ một model trong bộ nhớ, đọc nhiều câu một lượt. doi_doc.py mở nó, gửi việc qua stdin (mỗi dòng một JSON) và nhận trả lời qua stdout.
Đo trên Radeon 8060S (6 câu): bản gốc 9,2 giây, sau _tang_toc() 4,7 giây, âm thanh lệch 0,16%. Gộp quá 6 câu không nhanh thêm."""
import hashlib, io, json, os, re, sys, threading, traceback
from pathlib import Path
SAN = {}        # file trọng số được đọc sẵn trong lúc nạp thư viện (tham số thứ hai), đỡ chờ vài giây ở lần đọc đầu


def _doc_san(f):
    try:
        SAN[f] = Path(f).read_bytes()
    except OSError:
        pass


if __name__ == "__main__" and len(sys.argv) > 2:
    LUONG = threading.Thread(target=_doc_san, args=sys.argv[2:3]); LUONG.start()
import numpy as np
import chay  # noqa: F401  (các bản vá phải nạp trước zipvoice)
import phep_nhanh
import phong_thu
import tieng as T
from doi_doc import file_model
import torch
import torch.nn.functional as F
import zipvoice.models.modules.scaling as S
from vocos import Vocos
from zipvoice.models.zipvoice import ZipVoice
from zipvoice.tokenizer.tokenizer import EmiliaTokenizer, SimpleTokenizer
from zipvoice.utils.feature import VocosFbank
from zipvoice.utils.infer import add_punctuation, load_prompt_wav, remove_silence, rms_norm
from zipvoice.vizipvoice import get_sentence_inference_params, normalize_vietnamese_text

SR, GON = 24000, 0.1            # GON: hệ số đặc trưng của ZipVoice
CAU_DAI = 240


def _tang_toc(card=False):
    """Chỉ dùng khi đọc (không dùng khi train): bỏ các lớp chỉ có tác dụng lúc train, tính hàm kích hoạt trực tiếp."""
    gop = card and phep_nhanh.mo()

    def tinh(x, lech, tru):
        return phep_nhanh.kich_hoat(x, lech, tru) if gop and x.is_cuda else F.softplus(x - lech) - 0.08 * x - tru

    def kich_hoat(lech, tru):
        return lambda self, x: tinh(x, lech, tru)

    def kich_hoat_nhan(self, x):
        lech, tru = (4.0, 0.035) if self.activation == "SwooshL" else (1.0, 0.313261687)
        return F.linear(tinh(x, lech, tru), self.weight, self.bias)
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


def chuan_chu(c, tieng=""):
    """Chữ đưa cho model. Tiếng Việt: đổi số, chữ viết tắt thành chữ. Tiếng khác: bộ chữ của mô hình tự lo phần đó."""
    if tieng in ("", "vi"):
        return add_punctuation(normalize_vietnamese_text(c))
    c = " ".join(c.split())
    return c + ("。" if tieng == "zh" else ".") if re.search(r"\w$", c) else c


def tach_cau(chu, tieng=""):
    """Văn bản -> [(câu gốc, câu đã đổi số/viết tắt thành chữ, nghỉ sau câu)]. Dòng mới nghỉ lâu hơn dấu chấm."""
    zh = tieng == "zh"; dai, dau = (55, "，、；：,;:") if zh else (CAU_DAI, (", ", "; ", ": "))
    ra = []
    for dong in filter(None, map(str.strip, chu.replace("\ufeff", "").splitlines())):
        manh = []
        for c in re.split(r"(?<=[。！？])(?![。！？”’」』）])\s*|(?<=[.?!…])\s+" if zh else r"(?<=[.?!…])\s+", dong):
            while len(c) > dai:       # câu quá dài: ngắt ở dấu phẩy, không có thì ở khoảng trắng
                k = max(c.rfind(d, dai // 4, dai) for d in dau)
                k = k + 1 if k > 0 else c.rfind(" ", dai // 4, dai)
                k = k if k > 0 else dai
                manh.append((c[:k].strip(), 0.08)); c = c[k:].strip()
            manh.append((c, 0.18))
        manh = [(c, n) for c, n in manh if re.search(r"\w", c)]
        for i, (c, n) in enumerate(manh):
            doc = chuan_chu(c, tieng) if re.search(r"\w", c) else ""
            if re.search(r"\w", doc):
                ra.append((c, doc, 0.45 if i == len(manh) - 1 else n))
    return ra


class BoDoc:
    def __init__(self, may=None):
        self.may = torch.device(may or ("cuda" if torch.cuda.is_available() else "cpu"))
        _tang_toc(self.may.type == "cuda")
        torch.set_num_threads(8)
        self.vocos = Vocos.from_pretrained("charactr/vocos-mel-24khz").to(self.may).eval()
        self.dac_trung = VocosFbank()
        self.model, self.mau = {}, {}

    def mo(self, thu_muc):
        """Trả về (model, bộ chữ). Mỗi lúc chỉ giữ một model."""
        d = Path(thu_muc)
        f = file_model(d)
        khoa = (str(f), f.stat().st_mtime_ns)
        if khoa in self.model:
            return self.model[khoa]
        self.model.clear()
        if self.may.type == "cuda":
            torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
        cau_hinh = next(p for p in (d / "config.json", d / "model.json") if p.is_file())
        bo_chu = (EmiliaTokenizer if T.la_emilia(d) else SimpleTokenizer)(token_file=str(d / "tokens.txt"))
        m = ZipVoice(**json.loads(cau_hinh.read_text(encoding="utf-8"))["model"], vocab_size=bo_chu.vocab_size, pad_id=bo_chu.pad_id)
        if len(sys.argv) > 2 and sys.argv[2] == str(f):
            LUONG.join()
        nguon = SAN.pop(str(f), None); SAN.clear()
        # weights_only: giọng nhận từ người khác mà có mã lạ thì từ chối
        m.load_state_dict(torch.load(io.BytesIO(nguon) if nguon else f, map_location="cpu", weights_only=True)["model"], strict=True)
        m = m.to(self.may).eval()
        if self.may.type == "cuda":
            _sang_16bit(m)
        self.model[khoa] = (m, bo_chu)
        return self.model[khoa]

    def mo_mau(self, w, tieng=""):
        """Câu mẫu đã xử lý sẵn của một giọng. Model bắt chước câu này nên nó quyết định nhiều nhất đến cao độ, ngữ điệu, màu giọng."""
        w = Path(w); t = w.with_suffix(".txt")
        dau = hashlib.md5(w.read_bytes() + t.read_bytes()).hexdigest()
        if dau not in self.mau:
            x = remove_silence(load_prompt_wav(str(w), sampling_rate=SR), SR, only_edge=False, trail_sil=200)
            x, rms = rms_norm(x, 0.1)
            dt = self.dac_trung.extract(x, sampling_rate=SR).to(self.may)[None] * GON
            self.mau[dau] = (dt, min(1.0, float(rms) / 0.1), chuan_chu(t.read_text(encoding="utf-8"), tieng))
        return self.mau[dau]

    @torch.inference_mode()
    def _luot(self, model, bo_chu, mau, cau, toc_do, buoc, hat, bam=1.0, t_shift=0.5):
        dt, am_luong, chu_mau = mau
        torch.manual_seed(hat)
        n = len(cau)
        chu = bo_chu.texts_to_token_ids(list(cau))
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

    def lam(self, d):
        """Đọc một lượt câu rồi ghi ra các file d["ra"]."""
        mau = self.mo_mau(d["mau"], d.get("tieng", "")); model, bo_chu = self.mo(d["model"])
        # câu 1-4 từ phải đọc chậm lại mới rõ (theo tác giả model)
        v = [get_sentence_inference_params(c, d["buoc"], 1.0)[1] if d.get("tieng", "") in ("", "vi") else 1.0 for c in d["cau"]]
        ds = self._luot(model, bo_chu, mau, d["cau"], v, d["buoc"], d["hat"], d["bam"], d["t_shift"])
        for f, w in zip(d["ra"], ds):
            phong_thu.ghi(f, w)
        trong, tong = torch.cuda.mem_get_info() if self.may.type == "cuda" else (0, 0)
        return dict(dai=[len(w) / SR for w in ds], may=self.may.type, vram=torch.cuda.max_memory_reserved() if tong else 0, trong=trong, tong=tong)


def main():
    ra = os.fdopen(os.dup(1), "w", encoding="utf-8"); os.dup2(2, 1)      # chữ do thư viện in ra không được lẫn vào đường trả lời
    B, cpu = None, sys.argv[1:2] == ["cpu"]
    for dong in sys.stdin:
        d = json.loads(dong)
        try:
            if d["lenh"] == "tach":
                kq = dict(ds=[tach_cau(x, d.get("tieng", "")) for x in d["ds"]])
            elif d["lenh"] == "chuan":
                kq = dict(ds=[chuan_chu(x, d.get("tieng", "")) for x in d["ds"]])
            else:
                B = B or BoDoc("cpu" if cpu else None); kq = B.lam(d)
        except Exception as e:
            traceback.print_exc(); kq = dict(loi=str(e) or type(e).__name__, het_nho=isinstance(e, torch.OutOfMemoryError))
        print(json.dumps(kq, ensure_ascii=False), file=ra, flush=True)


if __name__ == "__main__":
    main()
