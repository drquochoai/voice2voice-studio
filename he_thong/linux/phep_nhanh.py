"""Các phép phụ của model gộp thành một lần chạy trên card. Cùng công thức với bản gốc, chỉ khác cách tính.
Vì sao: card tích hợp dùng chung RAM nên mỗi lần đọc rồi ghi lại cả khối số liệu đều tốn; bản gốc làm 8-10 lần cho một phép kích hoạt, nhiều hơn cả phép nhân chính.
Card hay bản PyTorch nào không dịch được đoạn mã này thì mo() trả về False và mọi thứ chạy theo cách thường."""
import torch
import torch.nn.functional as F

MA = """
#define DAU long long i = (long long)blockIdx.x * blockDim.x + threadIdx.x; if (i >= n) return;
extern "C" __global__ void xuoi_TEN(const KIEU* __restrict__ x, const KIEU* __restrict__ m, KIEU* __restrict__ y, long long n, long long buoc, long long c, double lech, double tru) {
  DAU float v = (float)x[i], d = v - (float)lech, s = (d > 0 ? d : 0.0f) + log1pf(expf(-fabsf(d)));
  s = s - 0.08f * v - (float)tru; y[i] = (KIEU)(c ? s * (float)m[i / buoc % c] : s); }
extern "C" __global__ void nguoc_TEN(const KIEU* __restrict__ x, const KIEU* __restrict__ m, const KIEU* __restrict__ g, KIEU* __restrict__ y, long long n, long long buoc, long long c, double lech) {
  DAU float s = (1.0f / (1.0f + expf((float)lech - (float)x[i])) - 0.08f) * (float)g[i]; y[i] = (KIEU)(c ? s * (float)m[i / buoc % c] : s); }
extern "C" __global__ void canbang_TEN(const float* __restrict__ h, const KIEU* __restrict__ x, const KIEU* __restrict__ g, KIEU* __restrict__ y, long long n, long long buoc, long long c) {
  DAU long long k = i / buoc % c; float v = (float)g[i]; y[i] = (KIEU)(v + fabsf(v) * (h[k] * (float)x[i] + h[c + k])); }
"""
KIEU = {torch.float16: ("f16", "_Float16"), torch.float32: ("f32", "float")}
LENH = {}


def _chay(ten, mau, *a):
    LENH[ten, mau.dtype](grid=((mau.numel() + 255) // 256, 1, 1), block=(256, 1, 1), args=list(a))


class _KichHoat(torch.autograd.Function):
    """log(1 + e^(x - lech)) - 0,08x - tru, rồi nhân mặt nạ bỏ ngẫu nhiên m (có thể không có)."""
    @staticmethod
    def forward(ctx, x, m, lech, tru):
        x = x.contiguous(); y = torch.empty_like(x)
        _chay("xuoi", x, x, x if m is None else m, y, x.numel(), 1, 0 if m is None else m.numel(), lech, tru)
        ctx.save_for_backward(x, m); ctx.lech = lech
        return y

    @staticmethod
    def backward(ctx, g):
        x, m = ctx.saved_tensors; g = g.to(x.dtype).contiguous(); y = torch.empty_like(x)
        _chay("nguoc", x, x, x if m is None else m, g, y, x.numel(), 1, 0 if m is None else m.numel(), ctx.lech)
        return y, None, None, None


def _can_bang(ctx, g):
    """Phần ngược của Balancer. Bản gốc cho máy tự tính đạo hàm trên cả khối x; đạo hàm đó luôn có dạng a*x + b theo từng kênh nên chỉ cần tính a, b."""
    x, = ctx.saved_tensors; lon_min, lon_max, rms_min, rms_max, muc, k = ctx.config
    if not (x.is_cuda and x.dtype in KIEU and g.dtype == x.dtype and x.is_contiguous()):
        return CU["can_bang"](ctx, g)
    with torch.amp.autocast("cuda", enabled=False):
        truc = [i for i in range(x.ndim) if i != k]; n = x.numel() // x.shape[k]
        tb = x.sum(truc, dtype=torch.float32) / n; bp = torch.linalg.vector_norm(x, 2, truc, dtype=torch.float32) ** 2 / n
        with torch.enable_grad():
            u, w = tb.detach().requires_grad_(), bp.detach().requires_grad_()
            m = u / (w - u * u).clamp(min=1e-20).sqrt(); r = w.clamp(min=1e-20).sqrt()
            (((m - m.clamp(lon_min, lon_max)).abs() + (r.clamp(rms_min, rms_max) / r).log().abs()).sum()).backward()
        a, b = 2 * w.grad / n, u.grad / n
        he = muc / (a * a * bp + 2 * a * b * tb + b * b).clamp(min=0).sqrt().clamp(min=1e-20)
        h = torch.cat((a * he, b * he)); g = g.contiguous(); y = torch.empty_like(g); buoc = 1
        for d in x.shape[k + 1:]:
            buoc *= d
        _chay("canbang", x, h, x, g, y, x.numel(), buoc, x.shape[k])
    return y, None, None, None, None, None, None


def _lam_trang(ctx, g):
    """Phần ngược của Whiten, đạo hàm viết sẵn: với hiệp phương sai S, d(metric)/dx = 4/(Gc) * x (S/D^2 - Q/D^3 I)."""
    x0, = ctx.saved_tensors; w = ctx.module
    with torch.amp.autocast("cuda", enabled=False):
        c = x0.shape[-1]; G = w.num_groups; k = c // G
        x = x0.reshape(-1, c).float(); x = (x - x.mean(0)).view(-1, G, k).transpose(0, 1)
        S = x.transpose(1, 2) @ x; D = S.diagonal(dim1=1, dim2=2).mean(); Q = (S * S).sum() / c; mau = D * D + 1e-20
        if Q / mau < float(w.whitening_limit):
            w.prob = w.min_prob; return g, None
        w.prob = w.max_prob
        S = S / mau; S.diagonal(dim1=1, dim2=2).sub_(Q * D / mau ** 2)
        p = (x @ S).transpose(0, 1).reshape(x0.shape)           # chỉ cần đúng hướng: độ lớn được chỉnh lại ngay dưới đây
        he = w.grad_scale * torch.linalg.vector_norm(g, dtype=torch.float32) / (torch.linalg.vector_norm(p) + 1e-20)
        return torch.add(g, p * he).to(g.dtype), None


def _chuan_lech(ctx, g):
    """Phần ngược của BiasNorm: y = x * s, với s = e^log_scale / rms(x - bias) theo từng khung."""
    x, s, bias, log = ctx.saved_tensors; k = ctx.channel_dim
    if ctx.store_output_for_backprop or k != x.ndim - 1 or x.dtype != torch.float32:
        return CU["chuan_lech"](ctx, g)
    with torch.amp.autocast("cuda", enabled=False):
        g = g.float(); tich = torch.linalg.vecdot(g, x)[..., None]                 # tổng g*x theo kênh
        he = tich * s ** 3 / ((2 * log).exp() * x.shape[-1])                       # s / (C * rms^2)
        gb = torch.einsum("...c,...->c", x, he[..., 0]) - bias * he.sum()
        gx = torch.addcmul(bias * he, x, he, value=-1).addcmul_(g, s)
        return gx, gb, (tich * s).sum().reshape(log.shape), None, None


CU = {}
HANG = {"SwooshL": (4.0, 0.035), "SwooshR": (1.0, 0.313261687)}


def kich_hoat(x, lech, tru):
    return _KichHoat.apply(x, None, lech, tru) if x.dtype in KIEU and x.numel() else F.softplus(x - lech) - 0.08 * x - tru


def _dung_duoc(x):
    return x.is_cuda and x.numel() > 0 and (x.dtype == torch.float16 or x.dtype == torch.float32 and not torch.is_autocast_enabled())


def _noi_tat(self, cu, moi):
    w = self._get_bypass_scale(moi.shape[1])
    return torch.lerp(cu, moi, w) if cu.dtype == moi.dtype == w.dtype else cu + (moi - cu) * w


def va(S):
    """Thay các phép trong zipvoice.models.modules.scaling. Gọi sau khi mo() trả về True."""
    cu = S.ActivationDropoutAndLinear.forward

    def nhan(self, x):
        if not _dung_duoc(x):
            return cu(self, x)
        p, m = float(self.dropout_p) if self.training else 0.0, None
        if p > 0:
            hinh = list(x.shape); k = self.dropout_shared_dim
            if k is not None:
                hinh[k] = 1
            m = (torch.rand(hinh, device=x.device) > p).to(x.dtype).div_(1 - p)
            if k not in (None, 0):          # mặt nạ phải lặp đúng theo thứ tự trong bộ nhớ
                m = m.expand(x.shape).contiguous()
        return F.linear(_KichHoat.apply(x, m, *HANG[self.activation]), self.weight, self.bias)
    S.ActivationDropoutAndLinear.forward = nhan
    for lop in ("SwooshL", "SwooshR"):
        def kich_hoat(self, x, _cu=getattr(S, lop).forward, _h=HANG[lop]):
            return _KichHoat.apply(x, None, *_h) if _dung_duoc(x) else _cu(self, x)
        getattr(S, lop).forward = kich_hoat
    import zipvoice.models.modules.zipformer as Z
    Z.BypassModule.forward = _noi_tat
    CU["chuan_lech"] = S.BiasNormFunction.backward; S.BiasNormFunction.backward = staticmethod(_chuan_lech)
    CU["can_bang"] = S.BalancerFunction.backward
    S.BalancerFunction.backward = staticmethod(_can_bang)
    S.WhiteningPenaltyFunction.backward = staticmethod(_lam_trang)


def mo():
    """Dịch mã cho card đang có và so thử với cách tính thường. Không dùng được thì False."""
    try:
        if not torch.cuda.is_available():
            return False
        for kieu, (ten, c) in KIEU.items():
            for l in ("xuoi", "nguoc", "canbang"):
                LENH[l, kieu] = torch.cuda._compile_kernel(MA.replace("TEN", ten).replace("KIEU", c), f"{l}_{ten}")
            x = torch.linspace(-30, 30, 1001, device="cuda", dtype=kieu, requires_grad=True); y = _KichHoat.apply(x, None, 4.0, 0.035); y.sum().backward()
            z = x.detach().float(); dung = F.softplus(z - 4) - 0.08 * z - 0.035, torch.sigmoid(z - 4) - 0.08
            if max((a.float() - b).abs().max().item() for a, b in zip((y.detach(), x.grad), dung)) > 0.02:
                return False
        return True
    except Exception as e:
        print("Khong gop duoc phep tinh tren card, chay theo cach thuong:", str(e)[:200], flush=True)
        return False
