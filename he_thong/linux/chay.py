"""Chạy một module zipvoice với các bản vá: python chay.py <module> [tham số...]
1. Đọc/ghi âm thanh bằng soundfile (torchaudio mới đòi thêm torchcodec).
2. Thay phần của k2 (k2 chỉ có bản GPU cho NVIDIA) bằng PyTorch thuần, giữ dropout khi train.
"""
import os, runpy, sys
sys.path.insert(0, os.environ["W"] + "/ViZipvoice")
import soundfile as sf, torch, torchaudio
import torch.nn.functional as F


def load(path, *a, **k):
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return torch.from_numpy(x.T.copy()), sr


def save(path, wav, sample_rate, *a, **k):
    sf.write(str(path), wav.detach().cpu().float().numpy().T, sample_rate)


torchaudio.load, torchaudio.save = load, save

# 4. MIOpen đo thời gian sai trên WSL2 nên mọi phép tích chập đều lỗi. Tắt nó, dùng cách tính sẵn của PyTorch.
if torch.version.hip:
    torch.backends.cudnn.enabled = False

# 3. lhotse 1.x còn gọi Sampler(data_source=None), PyTorch mới đã bỏ tham số này.
torch.utils.data.Sampler.__init__ = lambda self, data_source=None: None

import zipvoice.models.modules.scaling as S  # noqa: E402


def _forward(self, x):
    shift, const = (4.0, 0.035) if self.activation == "SwooshL" else (1.0, 0.313261687)
    with torch.amp.autocast(x.device.type, enabled=False):
        x = x.float()
        x = F.softplus(x - shift) - 0.08 * x - const
        p = float(self.dropout_p)
        if self.training and p > 0:
            shape = list(x.shape)
            if self.dropout_shared_dim is not None:
                shape[self.dropout_shared_dim] = 1
            x = x * (torch.rand(shape, device=x.device) > p) / (1 - p)
    return F.linear(x, self.weight, self.bias)


if "k2" not in sys.modules:
    S.ActivationDropoutAndLinear.forward = _forward

# 5. Bản gốc hỏi GPU độ dài TỪNG chữ một (hàng nghìn lần chờ). Mọi chữ trong câu dài bằng nhau nên hỏi một lần là đủ.
import zipvoice.models.zipvoice as Z  # noqa: E402
_vi_tri = Z.get_tokens_index
Z.get_tokens_index = lambda dai, n: _vi_tri([[int(d[0])] * len(d) if d else [] for d in dai], n)

# 6. Thư viện đổi số và chữ viết tắt nạp lại mọi từ điển cho TỪNG câu (0,09 giây một câu, phụ đề 100 tiếng chờ hơn 2 giờ mới đọc). Nạp một lần rồi dùng lại, kết quả y hệt.
import soe_vinorm  # noqa: E402
_CHUAN = []


def _chuan_chu(chu):
    if not _CHUAN:
        _CHUAN.append(soe_vinorm.SoeNormalizer())
    return _CHUAN[0].normalize(chu)


soe_vinorm.normalize_text = _chuan_chu

if __name__ == "__main__":
    module = sys.argv[1]
    sys.argv = sys.argv[1:]
    if module.endswith("train_zipvoice"):
        import luu_tung_phan, phep_nhanh
        luu_tung_phan.va()
        if phep_nhanh.mo():
            phep_nhanh.va(S)
    runpy.run_module(module, run_name="__main__", alter_sys=True)
