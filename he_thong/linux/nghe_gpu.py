"""Whisper chạy bằng card đồ họa. faster-whisper chỉ biết card NVIDIA, trên card AMD nó phải nghe bằng CPU nên rất lâu.
Ở đây chỉ thay phần tính nặng (encode, generate, align) bằng PyTorch, đọc thẳng file model.bin mà faster-whisper đã tải; cắt đoạn, gom từ vẫn do faster-whisper làm.
mo(ten) -> WhisperModel dùng như thường với BatchedInferencePipeline."""
import json, mmap, os, struct
from pathlib import Path
from types import SimpleNamespace as NS
import faster_whisper  # noqa: F401  phải nạp trước torch: nạp sau thì mở Whisper bằng CPU là sập cả tiến trình
import numpy as np
import torch
import torch.nn.functional as F

KIEU = {0: np.float32, 1: np.int8, 2: np.int16, 3: np.int32, 4: np.float16}


def doc_trong_so(p):
    """File model.bin của CTranslate2 -> {tên: mảng numpy, chưa chép vào bộ nhớ}."""
    with open(p, "rb") as f:
        b = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    o = 0

    def so(c):
        nonlocal o
        v = struct.unpack_from("<" + c, b, o)[0]; o += struct.calcsize("<" + c); return v

    def chu():
        nonlocal o
        n = so("H"); v = b[o:o + n - 1].decode(); o += n; return v
    so("I"); chu(); so("I"); ra = {}
    for _ in range(so("I")):
        ten = chu(); dang = [so("I") for _ in range(so("B"))]; kieu, n = so("B"), so("I")
        if dang and kieu in KIEU:
            ra[ten] = np.frombuffer(b, KIEU[kieu], int(np.prod(dang)), o).reshape(dang)
        o += n
    return ra


def duong_khop(x, dai):
    """DTW cho cả lô cùng lúc, đi theo đường chéo. x: (lô, chữ, khung) là chi phí; dai: [(số chữ, số khung)] thật của từng câu -> [(chỉ số chữ, chỉ số khung)]."""
    B, N, M = x.shape
    i = np.arange(N)
    nghieng = np.full((B, N + M - 1, N), np.inf, np.float32)      # [lô, đường chéo d, chữ i], khung j = d - i
    for k in range(N):
        nghieng[:, k:k + M, k] = x[:, k]
    vet = np.empty((B, N + M - 1, N), np.uint8)
    truoc2, truoc = np.full((B, N + 1), np.inf, np.float32), np.full((B, N + 1), np.inf, np.float32)     # cột 0 là biên
    truoc2[:, 0] = 0
    for d in range(N + M - 1):
        cheo, len_, trai = truoc2[:, :-1], truoc[:, :-1], truoc[:, 1:]
        v = np.where((cheo < len_) & (cheo < trai), 0, np.where((len_ < cheo) & (len_ < trai), 1, 2))
        vet[:, d] = v
        moi = np.full((B, N + 1), np.inf, np.float32)
        moi[:, 1:] = nghieng[:, d] + np.minimum(np.minimum(cheo, len_), trai)
        truoc2, truoc = truoc, moi
    vet[:, i, i] = np.where(i == 0, 2, 1)          # khung đầu: chỉ đi lên được
    ra = []
    for b, (n, m) in enumerate(dai):
        a, j, duong = n - 1, m - 1, []
        while a >= 0 and j >= 0:
            duong.append((a, j))
            v = vet[b, a + j, a] if a else 2
            if v != 2:
                a -= 1
            if v != 1:
                j -= 1
        ra.append(duong[::-1])
    return ra


class Whisper:
    is_multilingual, device, device_index = True, "cuda", [0]

    def __init__(self, thu_muc, may="cuda", kieu=torch.float16):
        self.may, self.kieu = torch.device(may), kieu
        self.w = {k: torch.from_numpy(np.array(v)).to(self.may, kieu) for k, v in doc_trong_so(Path(thu_muc) / "model.bin").items()}
        self.ch = json.loads((Path(thu_muc) / "config.json").read_text())
        self.n_mels = self.w["encoder/conv1/weight"].shape[1]
        self.rong = self.w["decoder/embeddings/weight"].shape[1]; self.dau = self.rong // 64
        self.tang = {p: sum(k.startswith(p + "/layer_") and k.endswith("/self_attention/linear_0/weight") for k in self.w) for p in ("encoder", "decoder")}

    def _tt(self, ten, x):
        return F.linear(x, self.w[ten + "/weight"], self.w[ten + "/bias"])

    def _chuan(self, ten, x):
        return F.layer_norm(x, (self.rong,), self.w[ten + "/layer_norm/gamma"], self.w[ten + "/layer_norm/beta"])

    def _chia(self, x):
        return x.unflatten(-1, (self.dau, 64)).transpose(1, 2)

    def _ffn(self, t, x):
        return x + self._tt(f"{t}/ffn/linear_1", F.gelu(self._tt(f"{t}/ffn/linear_0", self._chuan(f"{t}/ffn", x))))

    @torch.inference_mode()
    def encode(self, mel, to_cpu=False):
        x = torch.as_tensor(np.asarray(mel)).to(self.may, self.kieu); x = x[None] if x.ndim == 2 else x
        x = F.gelu(F.conv1d(x, self.w["encoder/conv1/weight"], self.w["encoder/conv1/bias"], padding=1))
        x = F.gelu(F.conv1d(x, self.w["encoder/conv2/weight"], self.w["encoder/conv2/bias"], stride=2, padding=1)).transpose(1, 2)
        x = x + self.w["encoder/position_encodings/encodings"][: x.shape[1]]
        for i in range(self.tang["encoder"]):
            t = f"encoder/layer_{i}"
            q, k, v = map(self._chia, self._tt(f"{t}/self_attention/linear_0", self._chuan(f"{t}/self_attention", x)).chunk(3, -1))
            x = self._ffn(t, x + self._tt(f"{t}/self_attention/linear_1", F.scaled_dot_product_attention(q, k, v).transpose(1, 2).flatten(2)))
        return self._chuan("encoder", x)

    def _nho_cheo(self, enc):
        """Khóa và giá trị của phần nghe: tính một lần cho cả đoạn."""
        return [tuple(map(self._chia, self._tt(f"decoder/layer_{i}/attention/linear_1", enc).chunk(2, -1))) for i in range(self.tang["decoder"])]

    def _giai(self, chu, vi_tri, cheo, nho=None, lay=None):
        """chu: (lô*nhánh, số chữ). cheo có `lô` dòng; các nhánh của cùng một đoạn dùng chung. lay: [(tầng, đầu)] cần lấy điểm chú ý."""
        n, t = chu.shape; lo = cheo[0][0].shape[0]
        x = self.w["decoder/embeddings/weight"][chu] + self.w["decoder/position_encodings/encodings"][vi_tri:vi_tri + t]
        diem, che = {}, None
        if nho is not None and t == 1:          # chỉ nhìn các chữ đã có, phần sau của bộ nhớ đệm còn trống
            che = (torch.arange(nho[0].shape[3], device=self.may) <= vi_tri)[None, None, None]
        for i in range(self.tang["decoder"]):
            p = f"decoder/layer_{i}"
            q, k, v = map(self._chia, self._tt(f"{p}/self_attention/linear_0", self._chuan(f"{p}/self_attention", x)).chunk(3, -1))
            if nho is not None:
                nho[0][i, :, :, vi_tri:vi_tri + t], nho[1][i, :, :, vi_tri:vi_tri + t] = k, v
                if che is not None:
                    k, v = nho[0][i], nho[1][i]
            x = x + self._tt(f"{p}/self_attention/linear_1", F.scaled_dot_product_attention(q, k, v, attn_mask=che, is_causal=t > 1).transpose(1, 2).flatten(2))
            q = self._tt(f"{p}/attention/linear_0", self._chuan(f"{p}/attention", x)).reshape(lo, -1, self.dau, 64).transpose(1, 2)
            k, v = cheo[i]
            for a, h in lay or ():
                if a == i:
                    diem[a, h] = q[:, h].float() @ k[:, h].float().transpose(1, 2) / 8
            x = x + self._tt(f"{p}/attention/linear_2", F.scaled_dot_product_attention(q, k, v).transpose(1, 2).reshape(n, t, self.rong))
            x = self._ffn(p, x)
        return self._chuan("decoder", x), diem

    def _diem_chu(self, x):
        return F.linear(x, self.w["decoder/embeddings/weight"]).float()

    @torch.inference_mode()
    def generate(self, enc, prompts, beam_size=5, max_length=448, suppress_blank=True, suppress_tokens=None, length_penalty=1.0, **_):
        """Tìm theo `beam_size` nhánh. Mọi đoạn trong lô có câu mồi dài bằng nhau."""
        B, K, P = len(prompts), beam_size, len(prompts[0])
        eot, toi_da = 50257, min(max_length, 448) - P
        cam = torch.tensor(sorted({x for x in suppress_tokens or [] if x >= 0} | set(range(eot + 1, self.w["decoder/embeddings/weight"].shape[0]))), device=self.may)
        cheo = self._nho_cheo(enc)
        moi = torch.tensor(prompts, device=self.may).repeat_interleave(K, 0)
        # Bộ nhớ đệm dài thêm theo nấc 64 chữ. Nếu mỗi bước một cỡ khác nhau thì PyTorch giữ lại mọi khối cũ: thật ra dùng 8 GB mà chiếm tới 44 GB, rồi card đứng hẳn.
        NAC = 64
        nho = [torch.zeros((self.tang["decoder"], B * K, self.dau, NAC * (P // NAC + 1), 64), device=self.may, dtype=self.kieu) for _ in range(2)]
        x, _ = self._giai(moi, 0, cheo, nho)
        sot = prompts[0].index(50258)
        im = self._diem_chu(x[::K, sot]).softmax(-1)[:, self.ch.get("no_speech_id", 50363)].tolist()
        goc = (torch.arange(B, device=self.may) * K)[:, None]
        diem = torch.full((B, K), -torch.inf, device=self.may); diem[:, 0] = 0
        chuoi, xong = np.zeros((B, K, toi_da), np.int64), [[] for _ in range(B)]
        for b in range(toi_da):
            lg = self._diem_chu(x[:, -1]); lg[:, cam] = -torch.inf
            if b == 0 and suppress_blank:
                lg[:, [220, eot]] = -torch.inf
            tong = (lg.log_softmax(-1).view(B, K, -1) + diem[:, :, None]).flatten(1)
            s, c = tong.topk(2 * K)
            nhanh, chu = c // lg.shape[-1], c % lg.shape[-1]
            # K nhánh tốt nhất chưa hết câu đi tiếp; nhánh hết câu nằm trong K hạng đầu thì cất lại
            s2 = s.masked_fill(chu == eot, -torch.inf); thu = s2.topk(K)[1].sort(1)[0]
            diem, nhanh2, chu2 = s2.gather(1, thu), nhanh.gather(1, thu), chu.gather(1, thu)
            S, N_, C, n2, c2 = (v.cpu().numpy() for v in (s, nhanh, chu, nhanh2, chu2))
            for i in range(B):
                if len(xong[i]) < K:
                    for h in np.flatnonzero(C[i, :K] == eot):
                        if np.isfinite(S[i, h]):
                            xong[i].append((S[i, h] / (b + 1) ** length_penalty, chuoi[i, N_[i, h], :b].tolist()))
            chuoi = np.take_along_axis(chuoi, n2[:, :, None], 1); chuoi[:, :, b] = c2
            if all(len(x) >= K for x in xong) or b == toi_da - 1:
                break
            if K > 1 and (n2 != np.arange(K)).any():
                thu_tu = (goc + nhanh2).flatten()
                for t in nho:
                    for lop in t:           # từng tầng một, để khối tạm nhỏ và cỡ không đổi
                        lop.copy_(lop.index_select(0, thu_tu))
            if P + b >= nho[0].shape[3]:
                nho = [F.pad(t, (0, 0, 0, NAC)) for t in nho]
            x, _ = self._giai(chu2.flatten()[:, None], P + b, cheo, nho)
        cuoi = diem.cpu().numpy()
        ra = []
        for i in range(B):
            s, t = max(xong[i]) if xong[i] else (cuoi[i, 0] / (b + 1) ** length_penalty, chuoi[i, 0, :b + 1].tolist())
            ra.append(NS(sequences_ids=[t], scores=[float(s)], no_speech_prob=im[i]))
        return ra

    @torch.inference_mode()
    def align(self, enc, start_sequence, text_tokens, num_frames, median_filter_width=7, **_):
        """Thời điểm của từng chữ, theo điểm chú ý của các đầu đã biết là bám sát âm thanh."""
        B, d = len(text_tokens), list(start_sequence)
        khung = [num_frames] * B if isinstance(num_frames, int) else list(num_frames)
        dong = [d + [50364] + list(t) + [50257] for t in text_tokens]; dai = max(map(len, dong))
        lay = [tuple(x) for x in self.ch["alignment_heads"]]
        x, diem = self._giai(torch.tensor([r + [50257] * (dai - len(r)) for r in dong], device=self.may), 0, self._nho_cheo(enc), lay=lay)
        M = enc.shape[1]; m = [max(1, min(M, k // 2)) for k in khung]
        thua_khung = torch.arange(M, device=self.may)[None] >= torch.tensor(m, device=self.may)[:, None]
        co_chu = (torch.arange(dai, device=self.may)[None] < torch.tensor([len(r) for r in dong], device=self.may)[:, None])[:, :, None]
        tong, r = 0, median_filter_width // 2
        for h in lay:
            q = F.pad(diem.pop(h), (r, r), mode="reflect").unfold(-1, median_filter_width, 1).median(-1)[0]
            q = q.masked_fill(thua_khung[:, None], -torch.inf).softmax(-1) * co_chu
            tong = tong + q / q.norm(dim=1, keepdim=True).clamp_min(1e-9)
        phi = (-tong / len(lay))[:, len(d):-1].cpu().numpy()
        cap = duong_khop(phi, [(len(t) + 1, m[i]) for i, t in enumerate(text_tokens)])
        ra = []
        for i, t in enumerate(text_tokens):
            p = []
            if t:
                p = self._diem_chu(x[i, len(d):len(d) + len(t)])[:, :50257].softmax(-1).gather(1, torch.tensor(t, device=self.may)[:, None])[:, 0].tolist()
            ra.append(NS(alignments=cap[i], text_token_probs=p))
        return ra


def mo(ten="large-v3", may="cuda", kieu=torch.float16):
    import faster_whisper.transcribe as FT
    if torch.version.hip:
        torch.backends.cudnn.enabled = False        # MIOpen trên WSL2 hay lỗi, xem chay.py
    goc = FT.ctranslate2.models
    FT.ctranslate2.models = NS(Whisper=lambda d, **k: Whisper(d, may, kieu))      # để faster-whisper không nạp thêm bản CPU
    try:
        m = FT.WhisperModel(ten)
    finally:
        FT.ctranslate2.models = goc
    m.encode = m.model.encode
    return m


def mo_tot(tho_cpu=1):
    """Dùng card nếu có và còn đủ bộ nhớ, không thì CPU. Trả về (model, số đoạn nghe gộp một lúc, số lượt chạy song song)."""
    try:
        trong = torch.cuda.mem_get_info()[0] / 1e9 if torch.cuda.is_available() else 0
        if trong > 7:           # model 3,1 GB, mỗi đoạn 30 giây khoảng 0,7 GB. Đo được: gộp 8 đoạn là nhanh nhất, 24 đoạn chậm hơn một phần tư
            return mo(), int(min(8, max(4, (trong - 3.5) / 0.75))), 1
    except Exception as e:
        print("Khong nghe bang card duoc, chuyen sang CPU:", str(e)[:300], flush=True); torch.cuda.empty_cache()
    return mo_cpu(tho_cpu)


def mo_cpu(tho=1):
    from faster_whisper import WhisperModel
    nhan = os.cpu_count() or 8; tho = max(1, min(tho, nhan // 8))
    return WhisperModel("large-v3", device="cpu", compute_type="int8", cpu_threads=max(4, nhan // 2 // tho), num_workers=tho), 4, tho
