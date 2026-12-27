"""Phòng thu: đo âm thanh, chỉnh âm (cao độ, độ dày, EQ, nén, vang, độ to) và tự chỉnh cho giống một âm mẫu.
Cấu hình = {"model": thông số lúc đọc, "am": chỉnh âm sau khi đọc}. Chỉnh "am" không phải đọc lại. Mọi bước giữ nguyên độ dài nên phụ đề không lệch.
Phần lưu trữ, âm mẫu và lệnh gọi từ giao diện nằm ở am_mau.py."""
import hashlib, json, os, re, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import signal

SR = 24000
EQ = (60, 125, 250, 500, 1000, 2000, 4000, 6000, 8000, 11000)                      # 10 cần EQ
DAI = [round(80 * 2 ** (i / 3)) for i in range(22)]                                 # 80 Hz .. 10 kHz, mỗi dải 1/3 quãng tám
GOC = {"model": dict(moc="", mau="", buoc=16, bam=1.0, t_shift=0.5, hat=666, toc_do=1.0, nghi_cau=0.18, nghi_doan=0.45),
       "am": dict(cao_do=0.0, day=0.0, cat_tram=0, eq=[0.0] * 10, bu=[0.0] * 22, bu_muc=100, xi=0, nen_ti_le=1.0, nen_nguong=-24, nen_nhanh=10,
                  nen_cham=150, am_ap=0, vang=0, to=None, dinh=-1.0, tan_so=24000)}
KHOANG = dict(buoc=(4, 48), bam=(0, 4), t_shift=(0.1, 1), hat=(0, 999999), toc_do=(0.6, 1.5), nghi_cau=(0, 2), nghi_doan=(0, 4), cao_do=(-8, 8), day=(-5, 5),
              cat_tram=(0, 200), bu_muc=(0, 150), xi=(0, 100), nen_ti_le=(1, 8), nen_nguong=(-50, -5), nen_nhanh=(1, 100), nen_cham=(20, 1000),
              am_ap=(0, 100), vang=(0, 100), dinh=(-6, -0.1))


def chuan(ch):
    """Điền chỗ thiếu, ép về khoảng cho phép, bỏ mọi thứ lạ (cấu hình có thể nhận từ người khác)."""
    ra = {}
    for nhom, md in GOC.items():
        d, ra[nhom] = (ch or {}).get(nhom) or {}, {}
        for k, m in md.items():
            v = d.get(k, m)
            try:
                if k in ("moc", "mau"):
                    v = str(v or "") if str(v or "").isalnum() else ""
                elif k in ("eq", "bu"):
                    v = [float(np.clip(float(x), -18, 18)) for x in v]
                    v = v if len(v) == len(m) and np.isfinite(v).all() else m
                elif k == "to":
                    v = None if v in (None, "") else float(np.clip(float(v), -36, -8))
                elif k == "tan_so":
                    v = int(v) if int(v) in (24000, 44100, 48000) else m
                else:
                    v = type(m)(np.clip(float(v), *KHOANG[k]))
            except (TypeError, ValueError, OverflowError):
                v = m
            ra[nhom][k] = v
    return ra


# ---------- Đo ----------
def _loc_k(x, sr):
    """Bộ lọc K của chuẩn đo độ to BS.1770."""
    def bac2(f0, q, g, cao):
        k = np.tan(np.pi * f0 / sr)
        a0 = 1 + k / q + k * k
        if cao:      # tăng dải cao
            vh = 10 ** (g / 20); vb = vh ** 0.4996667741545416
            b = [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0]
        else:
            b = [1.0, -2.0, 1.0]
        return b, [1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    for t in ((1681.974450955533, 0.7071752369554196, 3.999843853973347, True), (38.13547087602444, 0.5003270373238773, 0, False)):
        x = signal.lfilter(*bac2(*t), x)
    return x


def do_to(x, sr=SR):
    """Độ to, đơn vị LUFS."""
    n, b = int(0.4 * sr), int(0.1 * sr)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    c = np.concatenate([[0], np.cumsum(_loc_k(x.astype("float64"), sr) ** 2)])
    p = (c[n::b] - c[:-n:b][: len(c[n::b])]) / n
    p = p[p > 10 ** ((-70 + 0.691) / 10)]
    if not len(p):
        return -70.0
    p = p[p > p.mean() * 0.1]
    return float(-0.691 + 10 * np.log10(p.mean()))


def _khung(x, dai, buoc):
    if len(x) < dai:
        x = np.pad(x, (0, dai - len(x)))
    return np.lib.stride_tricks.sliding_window_view(x, dai)[::buoc]


def cao_do(x, sr=SR):
    """Cao độ (Hz) của từng khung 10 ms có tiếng ngân, bằng tự tương quan chuẩn hóa."""
    y, r = signal.resample_poly(signal.sosfilt(signal.butter(4, [55, 900], "band", fs=sr, output="sos"), x), 1, sr // 8000), 8000
    k = _khung(y, 400, 80) * np.hanning(400)
    to = np.sqrt((k ** 2).mean(1))
    k = k[to > max(1e-5, to.max() * 0.06)]
    if not len(k):
        return np.array([])
    w = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(400), 1024)) ** 2)[:150]
    a = np.fft.irfft(np.abs(np.fft.rfft(k, 1024, axis=1)) ** 2, axis=1)[:, :150]
    a = a / (a[:, :1] + 1e-12) / (w / w[0])
    lo, hi = r // 420, r // 60
    v = a[:, lo:hi]
    dinh = v.max(1)
    # đỉnh đầu tiên gần bằng đỉnh cao nhất: tránh nhầm xuống một quãng tám
    cuc = np.zeros_like(v, bool); cuc[:, 1:-1] = (v[:, 1:-1] >= v[:, :-2]) & (v[:, 1:-1] >= v[:, 2:]) & (v[:, 1:-1] > 0.88 * dinh[:, None])
    i = np.where(cuc.any(1), cuc.argmax(1), v.argmax(1)) + lo
    ok = (dinh > 0.6) & (i > lo) & (i < hi - 1); j = np.arange(len(a))[ok]; i = i[ok]
    p, q, s = a[j, i - 1], a[j, i], a[j, i + 1]
    f = r / (i + 0.5 * (p - s) / (p - 2 * q + s - 1e-12))
    return f[np.abs(12 * np.log2(f / np.median(f))) < 11] if len(f) else f


def do(x, so_tu=0, sr=SR):
    """Các thông số của một đoạn giọng nói (mảng float, 24 kHz)."""
    k = _khung(x, 1200, 600)
    muc = 10 * np.log10((k ** 2).mean(1) + 1e-12)
    noi = muc > max(np.percentile(muc, 95) - 30, -65)
    f = cao_do(x, sr)
    p = (np.abs(np.fft.rfft(k[noi] * np.hanning(1200), 4096, axis=1)) ** 2).mean(0) + 1e-16 if noi.any() else np.full(2049, 1e-16)
    hz = np.fft.rfftfreq(4096, 1 / sr)
    pho = np.array([10 * np.log10(p[(hz >= d / 2 ** (1 / 6)) & (hz < d * 2 ** (1 / 6))].mean()) for d in DAI])
    return dict(cao_do=round(float(np.median(f)), 1) if len(f) else 0.0,
                len_xuong=round(float(12 * np.log2(np.percentile(f, 90) / np.percentile(f, 10))), 1) if len(f) else 0.0,
                to=round(do_to(x, sr), 1), dong=round(float(np.percentile(muc[noi], 95) - np.percentile(muc[noi], 25)), 1) if noi.any() else 0.0,
                nhanh=round(so_tu / (noi.sum() * 600 / sr), 2) if so_tu and noi.any() else 0.0,
                nen=round(float(np.percentile(muc, 3)), 1), pho=[round(float(v), 2) for v in pho - _tb(pho)])


def _tb(pho):
    return float(np.mean(pho[3:18]))      # 160 Hz - 4 kHz: phần chính của giọng nói


# ---------- Chỉnh ----------
def _ff(x, loc, sr_ra=SR):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0", "-af", loc,
                        "-f", "f32le", "-ar", str(sr_ra), "-ac", "1", "pipe:1"],
                       input=np.asarray(x, "float32").tobytes(), capture_output=True)
    if r.returncode:
        raise RuntimeError("Chỉnh âm bị lỗi: " + r.stderr.decode("utf-8", "ignore")[-300:])
    return np.frombuffer(r.stdout, "float32").copy()


def _vua(y, n):
    return y[:n] if len(y) >= n else np.pad(y, (0, n - len(y)))


def doi_toc_do(x, v):
    """Nói nhanh gấp v lần, giữ nguyên cao độ. Phải làm sau model: bảo model đọc chậm thì nó chỉ thêm khoảng lặng ở cuối câu."""
    if abs(v - 1) < 0.005 or not len(x):
        return x
    dem, dai = SR // 4, round(len(x) / v); du = np.pad(x, (dem, dem))
    y = _ff(du, f"rubberband=tempo={v:.6f}:pitchq=quality:window=short"); n = round(len(du) / v); y = _vua(y, n)
    # bù độ trễ của bộ co giãn: so đường bao âm lượng
    a, b = (np.sqrt(np.convolve(k ** 2, np.ones(120) / 120, "same")) for k in (du, y)); b = b[::24]
    a = np.interp(np.arange(len(b)) * 24 * v, np.arange(len(a)), a)
    c = signal.correlate(b - b.mean(), a - a.mean(), "full", method="fft"); g = len(a) - 1; r = min(150, g)
    dau = max(0, round(dem / v) + (int(np.argmax(c[g - r: g + r + 1])) - r) * 24)
    y = _vua(y[dau:], dai)
    to = np.sqrt(np.mean(x ** 2) / (np.mean(y ** 2) + 1e-12))        # bộ co giãn làm tiếng nhỏ đi 1-2 dB
    return y * min(to, 0.99 / (np.abs(y).max() + 1e-9))


def _doi_cao_do(x, nua_cung, giu_day):
    """Đổi cao độ, giữ độ dài. giu_day: giữ độ dày (formant) của giọng."""
    dem = SR // 4
    y = _ff(np.pad(x, (dem, dem)), f"rubberband=pitch={2 ** (nua_cung / 12):.6f}:formant={'preserved' if giu_day else 'shifted'}:pitchq=quality:window=short")
    # bù độ trễ của bộ đổi cao độ: so đường bao âm lượng trước và sau
    a, b = (np.sqrt(np.convolve(v[: SR * 20] ** 2, np.ones(120) / 120, "same"))[::24] for v in (np.pad(x, (dem, dem)), _vua(y, len(x) + 2 * dem)))
    c = signal.correlate(b - b.mean(), a - a.mean(), "full", method="fft"); g = len(a) - 1
    tre = (int(np.argmax(c[g - 150: g + 151])) - 150) * 24
    return _vua(y[max(0, dem + tre):], len(x))


def _duong_cong(am):
    """EQ 10 cần + đường bù tự động -> danh sách (Hz, dB) cho bộ lọc FIR."""
    hz = np.array(sorted(set(DAI) | set(EQ) | {20, 12000}))
    return hz, np.interp(np.log(hz), np.log(EQ), am["eq"]) + np.interp(np.log(hz), np.log(DAI), am["bu"]) * am["bu_muc"] / 100


def trung_tinh(am):
    return all(am[k] == v for k, v in GOC["am"].items() if k not in ("bu_muc", "nen_nguong", "nen_nhanh", "nen_cham", "dinh", "vang", "tan_so"))


def chinh(x, am):
    """Chỉnh một câu (24 kHz), độ dài không đổi. Độ vang và tần số lấy mẫu làm sau cho cả bài, xem ca_bai()."""
    if trung_tinh(am) or not len(x):
        return x
    n = len(x); x = np.asarray(x, "float32")
    if abs(am["day"]) > 0.01:                    # dịch cả cao độ lẫn độ dày, rồi trả cao độ về chỗ mong muốn
        x = _doi_cao_do(x, am["day"], False)
    if abs(am["cao_do"] - am["day"]) > 0.01:
        x = _doi_cao_do(x, am["cao_do"] - am["day"], True)
    if am["cat_tram"] >= 20:
        x = signal.sosfilt(signal.butter(4, am["cat_tram"], "high", fs=SR, output="sos"), x).astype("float32")
    hz, db = _duong_cong(am)
    if np.abs(db).max() > 0.05:                  # bộ lọc đối xứng, bù đúng nửa độ dài nên tiếng không bị trễ
        f = np.linspace(0, SR / 2, 1025)
        x = signal.fftconvolve(x, signal.firwin2(2049, f, 10 ** (np.interp(np.log(np.maximum(f, 20)), np.log(hz), db) / 20), fs=SR), "same").astype("float32")
    loc = []
    if am["xi"]:
        loc.append(f"deesser=i={am['xi'] / 100:.2f}:m=0.6:f=0.5")
    if am["nen_ti_le"] > 1.01:
        # ngưỡng tính theo giọng đã đưa về -20 LUFS, nên cùng một số dùng được cho giọng to lẫn nhỏ
        g = 10 ** ((-20 - do_to(x)) / 20)
        loc += [f"volume={g:.6f}", f"acompressor=threshold={10 ** (am['nen_nguong'] / 20):.6f}:ratio={am['nen_ti_le']}:attack={am['nen_nhanh']}:release={am['nen_cham']}:knee=6", f"volume={1 / g:.6f}"]
    y = _vua(_ff(x, ",".join(loc)), n) if loc else x
    if am["am_ap"]:                              # bão hòa nhẹ, thêm họa âm như đèn điện tử
        d = 1 + am["am_ap"] / 25; dinh = max(1e-4, float(np.percentile(np.abs(y), 99.9)))
        z = np.tanh(d * y / dinh + 0.15) - np.tanh(0.15)
        y = z * (np.sqrt((y ** 2).mean()) / (np.sqrt((z ** 2).mean()) + 1e-9))
    y = np.asarray(y, "float32")
    y = y * 10 ** (((do_to(x) if am["to"] is None else am["to"]) - do_to(y)) / 20)      # các bước trên không làm đổi độ to
    tran = 10 ** (am["dinh"] / 20)
    if np.abs(y).max() > tran:
        y = _vua(_ff(y, f"alimiter=limit={tran:.4f}:level=0:attack=3:release=60:latency=1"), n)
    return np.clip(y, -1, 1)


def _duoi_vang(am):
    m = int((0.25 + am["vang"] / 200) * SR); r = np.random.default_rng(1).standard_normal(m) * np.exp(-6.9 * np.arange(m) / m)
    r[: int(0.012 * SR)] = 0; r = signal.sosfilt(signal.butter(2, [250, 5000], "band", fs=SR, output="sos"), r); r /= np.sqrt((r ** 2).sum())
    return am["vang"] / 200, r


def ca_bai(x, am):
    """Độ vang (phòng nhỏ: đuôi nhiễu tắt dần) và tần số lấy mẫu. Trả về (mảng, tần số)."""
    if am["vang"] and len(x):
        w, r = _duoi_vang(am)
        x = np.clip((x + w * signal.oaconvolve(x, r.astype("float32"))[: len(x)]) / np.sqrt(1 + w * w), -1, 1).astype("float32")
    return (_ff(x, "aresample=filter_size=64", am["tan_so"]), am["tan_so"]) if am["tan_so"] != SR else (x, SR)


def ca_bai_file(f, am, khuc=600, dai=3600):
    """Như ca_bai nhưng sửa thẳng file wav. Bài dài thì làm từng khúc, vì cả trăm giờ âm thanh không nằm vừa trong RAM."""
    if not am["vang"] and am["tan_so"] == SR:
        return
    n = sf.info(f).frames
    if n <= dai * SR:
        return ghi(f, *ca_bai(sf.read(f, dtype="float32")[0], am))
    a, b, lon = Path(f"{f}.1.tam"), Path(f"{f}.2.tam"), "RF64" if n * 2 * max(1, am["tan_so"] / SR) > 4e9 else "WAV"
    try:
        if am["vang"]:
            w, r = _duoi_vang(am); du = np.zeros(len(r) - 1)
            with sf.SoundFile(a, "w", SR, 1, "PCM_16", format=lon) as o:
                for x in sf.blocks(f, khuc * SR, dtype="float32"):
                    y = signal.oaconvolve(x, r.astype("float32")).astype("float64"); y[: len(du)] += du[: len(y)]
                    o.write(np.clip((x + w * y[: len(x)]) / np.sqrt(1 + w * w), -1, 1).astype("float32")); du = y[len(x):]
            os.replace(a, f)
        if am["tan_so"] != SR:
            r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(f), "-af", "aresample=filter_size=64", "-ar", str(am["tan_so"]), "-c:a", "pcm_s16le",
                                "-rf64", "auto", "-f", "wav", str(b)], capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError("Chỉnh âm bị lỗi: " + r.stderr[-300:])
            os.replace(b, f)
    finally:
        a.unlink(missing_ok=True); b.unlink(missing_ok=True)


def ghi(f, x, sr=SR):
    f = Path(f); tam = f.with_name(f"_{os.getpid()}_{threading.get_ident()}_{f.name}")
    with open(tam, "wb") as o:
        sf.write(o, x, sr, subtype="PCM_16", format="WAV"); o.flush(); os.fsync(o.fileno())
    os.replace(tam, f)


def chinh_file(f, am):
    """Bản đã chỉnh của một câu trong nho_cau; đã có thì dùng lại."""
    f = Path(f)
    if trung_tinh(am):
        return f
    khoa = json.dumps({**am, "vang": 0, "tan_so": SR}, sort_keys=True)
    ra = f.with_name(hashlib.md5(f"am1|{f.name}|{khoa}".encode()).hexdigest() + ".wav")
    if ra.exists() and ra.stat().st_size > 44:
        os.utime(ra)
    else:
        ghi(ra, chinh(sf.read(f, dtype="float32")[0], am))
    return ra


NHIEU = ThreadPoolExecutor(8)


def chinh_cac(ds, am):
    return list(NHIEU.map(lambda f: chinh_file(f, am), ds))


def gon_loi(chu):
    """Lời làm câu mẫu tốt: không nói lắp, không có chữ số (máy dễ đọc lệch)."""
    t = re.findall(r"\w+", chu.lower())
    return not re.search(r"\d", chu) and all(a != b for a, b in zip(t, t[1:]))


def dien_hinh(ds):
    """Xếp các đoạn (kết quả đo) từ tiêu biểu nhất đến lạ nhất so với mức giữa của cả nhóm. Trả về (thứ tự, mức giữa)."""
    giua = {k: float(np.median([d[k] for d in ds])) for k in ("cao_do", "len_xuong", "to", "dong", "nhanh", "nen")}
    giua["pho"] = [float(v) for v in np.median([d["pho"] for d in ds], axis=0)]

    def xa(d):
        e = lech(d, giua)
        return abs(e["cao_do"]) / 2 + e["pho"] / 2 + abs(e["len_xuong"]) / 6 + abs(e["dong"]) / 8 + abs(e["nhanh"] - 1) * 2 + max(0, -e["to"]) / 6
    return sorted(range(len(ds)), key=lambda i: xa(ds[i])), giua


# ---------- So và tự chỉnh ----------
def lech(a, b):
    """Độ lệch giữa hai kết quả đo: a so với âm mẫu b."""
    return dict(cao_do=round(12 * float(np.log2(a["cao_do"] / b["cao_do"])), 2) if a["cao_do"] and b["cao_do"] else 0.0,
                pho=round(float(np.mean(np.abs(np.array(a["pho"][1:21]) - b["pho"][1:21]))), 2), to=round(a["to"] - b["to"], 1),
                len_xuong=round(a["len_xuong"] - b["len_xuong"], 1), dong=round(a["dong"] - b["dong"], 1),
                nhanh=round(a["nhanh"] / b["nhanh"], 2) if a["nhanh"] and b["nhanh"] else 1.0)


def tu_chinh(tho, mau, am, doi_cao=True):
    """tho: các câu model vừa đọc (chưa chỉnh), mau: kết quả đo âm mẫu đọc cùng lời. Trả về phần "am" mới (từ đầu, chỉ giữ độ đỉnh và tần số lấy mẫu)."""
    def thu_do(a):
        return do(np.concatenate(list(NHIEU.map(lambda x: chinh(x, a), tho))))
    am = {**chuan({})["am"], "dinh": am["dinh"], "tan_so": am["tan_so"]}
    d = do(np.concatenate(tho))
    c = 12 * np.log2(mau["cao_do"] / d["cao_do"]) if doi_cao and mau["cao_do"] and d["cao_do"] else 0
    am["cao_do"] = round(float(np.clip(c, -8, 8)), 2) if abs(c) >= 0.2 else 0.0      # dưới 0,2 nửa cung tai không nghe ra
    am["to"] = round(float(np.clip(mau["to"], -20, -16)), 1)      # bản thu quá nhỏ vẫn đưa về mức dễ nghe
    for _ in range(3):              # đo lại sau mỗi lần bù, vì các bước ảnh hưởng nhau
        sai = np.array(mau["pho"]) - thu_do(am)["pho"]
        sai = np.convolve(np.pad(sai, 1, "edge"), [0.2, 0.6, 0.2], "valid")
        am["bu"] = [round(float(v), 2) for v in np.clip(np.array(am["bu"]) + 0.8 * sai, -12, 12)]
    return am


def _ceps(x):
    k = _khung(np.append(x[0], x[1:] - 0.97 * x[:-1]), 1024, 240) * np.hanning(1024)
    p = np.abs(np.fft.rfft(k, axis=1)) ** 2
    mel = np.linspace(0, 2595 * np.log10(1 + 11000 / 700), 42); hz = 700 * (10 ** (mel / 2595) - 1); f = np.fft.rfftfreq(1024, 1 / SR)
    fb = np.maximum(0, np.minimum((f - hz[:-2, None]) / (hz[1:-1] - hz[:-2])[:, None], (hz[2:, None] - f) / (hz[2:] - hz[1:-1])[:, None]))
    from scipy.fft import dct
    l = np.log(p @ fb.T + 1e-8); to = l.mean(1); l = l[to > to.max() - 9]
    return dct(l, norm="ortho", axis=1)[:, 1:14]


def khac_giong(a, b):
    """Khoảng cách màu giọng (mel-cepstral, căn thời gian bằng DTW) giữa hai đoạn đọc cùng lời. Càng nhỏ càng giống."""
    A, B = _ceps(a), _ceps(b)
    d = np.sqrt(np.maximum(0, (A ** 2).sum(1)[:, None] + (B ** 2).sum(1)[None] - 2 * A @ B.T))
    n, m = d.shape; D = np.full((n + 1, m + 1), np.inf); L = np.zeros((n + 1, m + 1)); D[0, 0] = 0
    for s in range(2, n + m + 1):           # đi theo đường chéo để tính cả hàng một lúc
        i = np.arange(max(1, s - m), min(n, s - 1) + 1); j = s - i
        c = np.stack([D[i - 1, j - 1], D[i - 1, j], D[i, j - 1]]); q = c.argmin(0)
        D[i, j] = c[q, np.arange(len(i))] + d[i - 1, j - 1]
        L[i, j] = np.stack([L[i - 1, j - 1], L[i - 1, j], L[i, j - 1]])[q, np.arange(len(i))] + 1
    return float(D[n, m] / L[n, m])
