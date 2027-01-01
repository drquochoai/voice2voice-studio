"""VIDEO/ -> TIEN_DO/nghe/clips/*.wav + cau.tsv, và chọn giọng mẫu MODEL/mau.wav + mau.txt.
Video được cắt thành khúc ~5 phút; xong khúc nào lưu khúc đó (nghe/khuc), xong cả video thì ghi nghe/parts.
Mọi khâu chạy gối nhau: vài file được tách tiếng một lúc, vài khúc được tìm chỗ có tiếng nói một lúc, còn card (hoặc CPU) lúc nào cũng có sẵn việc để nghe chép."""
import hashlib, json, os, shutil, subprocess, sys, threading, time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
import numpy as np, soundfile as sf
import phong_thu
import tieng as T
from tien_do import CO_TIENG, con_lai, ghi

G, N, W = Path(os.environ["GIONG"]), Path(os.environ["TD"]) / "nghe", Path(os.environ["W"])
SR, MIN, MAX = 24000, 2.0, 12.0
DU = float(os.environ.get("DU", 60)) * 60    # đủ 60 phút giọng sạch thì thôi nghe thêm (phần đã nghe sẵn vẫn dùng hết)
TIN_CAY = 0.75       # bỏ câu mà máy nghe không chắc chữ
TIENG = T.cua(G)[0]
KHUC = float(os.environ.get("KHUC", 300))


def group(words):
    """Gom từ thành câu: ngắt khi hết câu, nghỉ > 0,6 giây, hoặc sắp quá dài."""
    out, cur = [], []
    for w in words:
        if cur and (w.start - cur[-1].end > 0.6 or w.end - cur[0].start > MAX):
            out.append(cur); cur = []
        cur.append(w)
        if w.word.strip()[-1:] in ".?!。？！" and w.end - cur[0].start >= 3:
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return [g for g in out if MIN <= g[-1].end - g[0].start <= MAX]


def chia_khuc(wav, dai):
    """Cắt ở chỗ im nhất trong 1/5 cuối mỗi khúc, để không cắt ngang chữ."""
    moc, f = [0.0], int(0.3 * 16000)
    while dai - moc[-1] > KHUC * 1.1:
        a = moc[-1] + KHUC * 0.8
        x, _ = sf.read(wav, start=int(a * 16000), stop=int((moc[-1] + KHUC) * 16000), dtype="float32")
        e = (x[: len(x) // f * f].reshape(-1, f) ** 2).mean(1)
        moc.append(a + (int(np.argmin(e)) + 0.5) * 0.3)
    return list(zip(moc, moc[1:] + [dai]))


def luu(p, d):
    tam = f"{p}.tam"
    with open(tam, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(tam, p)


def doc_json(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def do_dai(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True).stdout.strip()
    try:
        return float(r)
    except ValueError:
        return 0.0


def khoa_file(f):
    return hashlib.md5(f"{f.name}|{f.stat().st_size}".encode()).hexdigest()[:10]


class Khuc:
    """Một khúc ~5 phút của một file, chia tiếp thành các đoạn có tiếng nói, mỗi đoạn tối đa 30 giây."""
    def __init__(self, file, so, a, b):
        self.file, self.so, self.a, self.b, self.kq = file, so, a, b, {}
        self.luu = N / "khuc" / f"{file.key}_{so:03d}.json"

    def chuan_bi(self):
        from faster_whisper.vad import VadOptions, collect_chunks, get_speech_timestamps
        x, _ = sf.read(self.file.w16, start=int(self.a * 16000), stop=int(self.b * 16000), dtype="float32")
        self.co_tieng = get_speech_timestamps(x, VadOptions(max_speech_duration_s=30, min_silence_duration_ms=160))
        am, self.doan = collect_chunks(x, self.co_tieng, max_duration=30) if self.co_tieng else ([], [])
        self.mel = [MAY.mel(y) for y in am]
        return self

    def chot(self):
        """Nghe xong mọi đoạn: gom từ thành câu, cắt file âm thanh, lưu lại."""
        from faster_whisper.transcribe import Segment, Word, restore_speech_timestamps
        segs = [Segment(id=0, seek=0, start=d["start"], end=d["end"], text="", tokens=[], avg_logprob=0, compression_ratio=0, no_speech_prob=0, temperature=0, words=[Word(**w) for w in d["words"]])
                for i in range(len(self.doan)) for d in self.kq[i] if d.get("words")]
        words = [w for s in restore_speech_timestamps(segs, self.co_tieng, 16000) for w in s.words] if segs else []
        y, _ = sf.read(self.file.w24, start=int(self.a * SR), stop=int(self.b * SR), dtype="float32")
        ds = []
        for j, g in enumerate(group(words)):
            conf = sum(w.probability for w in g) / len(g)
            if conf < TIN_CAY:
                continue
            s, e = max(0, g[0].start - 0.1), g[-1].end + 0.15
            uid = f"{self.file.key}_{self.so:03d}_{j:04d}"
            sf.write(N / "clips" / f"{uid}.wav", y[int(s * SR):int(e * SR)], SR)
            ds.append([uid, " ".join("".join(w.word for w in g).split()), e - s, float(conf)])
        luu(self.luu, ds); self.mel = self.kq = None
        return self, ds


class File:
    def __init__(self, p, so):
        self.p, self.so, self.key, self.khuc, self.loi, self.dai, self.chay = p, so, khoa_file(p), [], False, 0.0, None
        self.part, self.w24, self.w16 = N / "parts" / f"{self.key}.json", W / "tam/nghe" / f"{self.key}_24.wav", W / "tam/nghe" / f"{self.key}_16.wav"

    def tach_tieng(self):
        self.chay = subprocess.Popen(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(self.p), "-vn", "-ac", "1", "-ar", str(SR), str(self.w24), "-vn", "-ac", "1", "-ar", "16000", str(self.w16)])
        self.loi = self.chay.wait() != 0 or not self.w16.exists()
        if not self.loi:
            self.khuc = [Khuc(self, k, a, b) for k, (a, b) in enumerate(chia_khuc(self.w16, sf.info(self.w16).duration))]
        return self

    def don(self):
        self.w24.unlink(missing_ok=True); self.w16.unlink(missing_ok=True)


class MayNghe:
    """Giữ mô hình nghe chép. Nạp ở luồng riêng trong lúc các file đang được tách tiếng."""
    def __init__(self):
        from faster_whisper.feature_extractor import FeatureExtractor
        self.mel_ = FeatureExtractor(feature_size=128); self.lo, self.song_song, self.khoa = 4, 1, threading.Lock()

    def mel(self, y):
        from faster_whisper.audio import pad_or_trim
        return pad_or_trim(self.mel_(y)[..., :-1])

    def nap(self, cpu=False):
        import nghe_gpu
        from faster_whisper import BatchedInferencePipeline
        from faster_whisper.tokenizer import Tokenizer
        m, self.lo, self.song_song = nghe_gpu.mo_cpu(3) if cpu else nghe_gpu.mo_tot(3)
        self.cpu, ong = isinstance(m.model, nghe_gpu.Whisper) is False, BatchedInferencePipeline(m)
        # lấy bộ tùy chọn mặc định của faster-whisper; chưa nghe gì ở dòng này
        self.tuy = ong.transcribe(np.zeros(16000, np.float32), language=TIENG, initial_prompt="以下是普通话的句子，带标点符号。" if TIENG == "zh" else None, word_timestamps=True, clip_timestamps=[{"start": 0, "end": 1}])[1].transcription_options
        self.chu, self.m = Tokenizer(m.hf_tokenizer, True, task="transcribe", language=TIENG), m
        print(f"Nghe bang {'CPU' if self.cpu else 'card do hoa'}, gop {self.lo} doan", flush=True)
        return self

    def nghe(self, lo):
        """lo: [(khúc, số thứ tự đoạn)]. Hết bộ nhớ thì chia đôi, lỗi khác thì chuyển hẳn sang CPU."""
        from faster_whisper import BatchedInferencePipeline
        m = self.m
        try:
            ra = BatchedInferencePipeline(m).forward(np.stack([k.mel[i] for k, i in lo]), self.chu, [k.doan[i] for k, i in lo], self.tuy)
        except RuntimeError as e:
            het_nho = "out of memory" in str(e).lower()
            if self.cpu and m is self.m:
                raise
            if het_nho and len(lo) > 1:
                import torch
                torch.cuda.empty_cache(); self.lo = max(1, min(self.lo, len(lo) // 2)); n = len(lo) // 2
                return self.nghe(lo[:n]) + self.nghe(lo[n:])
            with self.khoa:
                if not self.cpu:
                    print("Card bi loi, nghe tiep bang CPU:", str(e)[:300], flush=True); self.nap(cpu=True)
            return [x for i in range(0, len(lo), 4) for x in self.nghe(lo[i:i + 4])]
        return list(zip(lo, ra))


MAY = None


def main():
    global MAY
    files = [File(p, i) for i, p in enumerate(sorted(p for p in (G / "VIDEO").iterdir() if p.suffix.lower() in CO_TIENG))]
    if not files:
        sys.exit(10)
    for x in ("clips", "khuc", "parts"):
        (N / x).mkdir(parents=True, exist_ok=True)
    shutil.rmtree(W / "tam/nghe", ignore_errors=True); (W / "tam/nghe").mkdir(parents=True)
    with ThreadPoolExecutor(8) as nhom:
        for f, d in zip(files, nhom.map(do_dai, [f.p for f in files])):
            f.dai = d
    dai = sum(f.dai for f in files)
    co = {}         # khóa khúc hoặc file -> danh sách câu
    for f in files:
        xong = doc_json(f.part)
        if xong is not None:
            co[f.key] = xong; f.xong = True; continue
        f.xong = False
        for p in sorted((N / "khuc").glob(f"{f.key}_*.json")):
            if (ds := doc_json(p)) is not None:
                co[p.stem] = ds

    def co_giong():
        return sum(r[2] for ds in co.values() for r in ds)
    t0, nghe_roi, gui_di = time.time(), 0.0, 0.0        # số giây ghi âm đã nghe xong, đã gửi đi nghe trong lần chạy này

    def bao(so):
        can = max(0, DU - co_giong()); ti = ti_le()
        con = min(can / ti, max(0, dai - nghe_roi))
        eta = f", còn khoảng {con_lai((time.time() - t0) / nghe_roi * con)}" if nghe_roi > 60 else ""
        ghi(2, min(co_giong(), DU) / 60, DU / 60, f"Đang nghe file {so + 1}/{len(files)}, đã có {co_giong() / 60:.0f}/{DU / 60:.0f} phút giọng rõ{eta}")

    def ti_le():
        """Bao nhiêu phần ghi âm là giọng rõ: 0,6 cho tới khi đo được."""
        return max(0.05, moi_co / nghe_roi) if nghe_roi > 250 else 0.6
    moi_co = 0.0
    cho = deque(f for f in files if not f.xong)
    if cho and co_giong() < DU:
        bao(cho[0].so); MAY = MayNghe()
        nhom_file, nhom_khuc, nhom_luu, nhom_nap = ThreadPoolExecutor(3), ThreadPoolExecutor(6), ThreadPoolExecutor(3), ThreadPoolExecutor(1)
        nap = nhom_nap.submit(MAY.nap)
        dang_tach, dang_cb, doan, dang_nghe, dang_luu = deque(), deque(), deque(), set(), set()
        khuc_cho, con_khuc, da_tach = deque(), {}, 0
        nhom_nghe = None
        while True:
            thieu = co_giong() + (gui_di - nghe_roi) * ti_le() < DU        # kể cả phần đang nghe mà vẫn chưa đủ thì mới gửi thêm
            while cho and len(dang_tach) < 3 and co_giong() + (gui_di - nghe_roi + sum(k.b - k.a for k in khuc_cho) + sum(f.dai for f, _ in dang_tach)) * ti_le() < DU:
                f = cho.popleft(); dang_tach.append((f, nhom_file.submit(f.tach_tieng)))
            while dang_tach and dang_tach[0][1].done():
                f = dang_tach.popleft()[1].result()
                if f.loi:
                    print(f"[{f.so+1}/{len(files)}] Bỏ qua, không đọc được tiếng trong {f.p.name}", flush=True); f.don(); continue
                moi = [k for k in f.khuc if k.luu.stem not in co]; con_khuc[f.key] = len(moi); khuc_cho.extend(moi)
                print(f"[{f.so+1}/{len(files)}] {f.p.name}: {len(f.khuc)} khúc, {len(f.khuc)-len(moi)} khúc đã nghe từ trước", flush=True)
                if not moi:
                    luu(f.part, [r for k in f.khuc for r in co[k.luu.stem]]); f.don()
            while thieu and khuc_cho and len(dang_cb) < 8 and len(doan) < 3 * MAY.lo:        # đừng chuẩn bị quá xa: đủ giọng thì phần đó bỏ phí
                k = khuc_cho.popleft(); gui_di += k.b - k.a; dang_cb.append(nhom_khuc.submit(k.chuan_bi))
                thieu = co_giong() + (gui_di - nghe_roi) * ti_le() < DU
            while dang_cb and dang_cb[0].done():
                k = dang_cb.popleft().result()
                if k.doan:
                    doan.extend((k, i) for i in range(len(k.doan)))
                else:
                    dang_luu.add(nhom_luu.submit(k.chot))
            if co_giong() >= DU:        # đủ rồi: bỏ phần chưa bắt đầu nghe
                doan.clear(); khuc_cho.clear(); cho.clear()
            if nap.done():
                nap.result(); nhom_nghe = nhom_nghe or ThreadPoolExecutor(MAY.song_song)
                # gửi đi khi đủ một lô, hoặc khi không còn gì sắp tới để chờ thêm
                while doan and len(dang_nghe) < MAY.song_song + 1 and (len(doan) >= MAY.lo or not dang_cb and not dang_nghe):
                    dang_nghe.add(nhom_nghe.submit(MAY.nghe, [doan.popleft() for _ in range(min(MAY.lo, len(doan)))]))
            for x in [x for x in dang_nghe if x.done()]:
                dang_nghe.discard(x)
                for (k, i), kq in x.result():
                    k.kq[i] = kq
                    if len(k.kq) == len(k.doan):
                        dang_luu.add(nhom_luu.submit(k.chot))
            for x in [x for x in dang_luu if x.done()]:
                dang_luu.discard(x); k, ds = x.result(); f = k.file
                co[k.luu.stem] = ds; nghe_roi += k.b - k.a; moi_co += sum(r[2] for r in ds); con_khuc[f.key] -= 1
                print(f"  [{f.so+1}] khúc {k.so+1}/{len(f.khuc)}: {len(ds)} câu, cộng dồn {co_giong() / 60:.1f} phút", flush=True); bao(f.so)
                if not con_khuc[f.key]:
                    luu(f.part, [r for q in f.khuc for r in co[q.luu.stem]]); f.don()
            viec = [*dang_nghe, *dang_luu, *[x for _, x in list(dang_tach)[:1]], *list(dang_cb)[:1], *([] if nap.done() else [nap])]
            if not dang_nghe and not dang_luu and (co_giong() >= DU or not dang_cb and not doan and not dang_tach and not khuc_cho and not cho):
                break
            if viec and not any(x.done() for x in viec):
                wait(viec, return_when=FIRST_COMPLETED)
        for f, _ in dang_tach:          # đủ giọng rồi: thôi không tách tiếng các file sau nữa
            if f.chay:
                f.chay.kill()
        for n in (nhom_file, nhom_khuc, nhom_luu, nhom_nap, nhom_nghe):
            if n:
                n.shutdown(wait=True, cancel_futures=True)
        print(f"Nghe {nghe_roi / 60:.0f} phut ghi am trong {time.time() - t0:.0f} giay", flush=True)
    shutil.rmtree(W / "tam/nghe", ignore_errors=True)
    rows = [r for f in files for khoa in ([f.key] if f.xong else sorted(k for k in co if k.startswith(f.key + "_"))) for r in co[khoa]]
    print(f"Cộng dồn {len(rows)} câu, {sum(r[2] for r in rows) / 60:.1f} phút giọng dùng được", flush=True)
    if not rows:
        raise SystemExit("Không lấy được câu nào rõ tiếng. Hãy dùng video hoặc file âm thanh chỉ có một người nói, không nhạc nền.")
    (N / "cau.tsv").write_text("".join(f"{r[0]}\t{r[1]}\n" for r in rows), encoding="utf-8")
    if not (G / "MODEL/mau.txt").exists():      # câu mẫu: câu 4-8 giây tiêu biểu nhất cho giọng này (cao độ, ngữ điệu, màu âm); model bắt chước nó mỗi lần đọc
        chon = sorted([r for r in rows if 4 <= r[2] <= 8 and T.so_tu(r[1]) >= 8 and phong_thu.gon_loi(r[1])] or rows, key=lambda r: -r[3])[:200]
        do = list(phong_thu.NHIEU.map(lambda r: phong_thu.do(sf.read(N / "clips" / f"{r[0]}.wav", dtype="float32")[0], T.so_tu(r[1])), chon))
        best = chon[phong_thu.dien_hinh(do)[0][0]]
        shutil.copyfile(N / "clips" / f"{best[0]}.wav", G / "MODEL/mau.wav")
        (G / "MODEL/mau.txt").write_text(best[1], encoding="utf-8")


if __name__ == "__main__":
    main()
