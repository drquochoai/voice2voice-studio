"""VIDEO/ -> TIEN_DO/nghe/clips/*.wav + cau.tsv, và chọn giọng mẫu MODEL/mau.wav + mau.txt.
Video được cắt thành khúc ~5 phút; xong khúc nào lưu khúc đó (nghe/khuc), xong cả video thì ghi nghe/parts."""
import hashlib, json, os, shutil, subprocess, sys, time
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


def main():
    files = sorted(p for p in (G / "VIDEO").iterdir() if p.suffix.lower() in CO_TIENG)
    if not files:
        sys.exit(10)
    dai = {f: do_dai(f) for f in files}
    tong, xong, moi, t0, model, rows = sum(dai.values()), 0.0, 0.0, time.time(), None, []

    def co_giong():
        return sum(r[2] for r in rows) + sum(r[2] for r in got or [])

    got = []

    def bao(i, them=0.0):
        con = tong - xong - them
        if co_giong() > 0:      # sẽ dừng khi đủ giọng, không cần nghe hết video
            con = min(con, max(0, DU - co_giong()) * (xong + them) / co_giong())
        eta = f", còn khoảng {con_lai((time.time() - t0) / moi * con)}" if moi > 60 else ""
        ghi(2, (xong + them) / 60, tong / 60, f"Đang nghe file {i + 1}/{len(files)}, đã có {co_giong() / 60:.0f}/{DU / 60:.0f} phút giọng rõ{eta}")

    for i, f in enumerate(files):
        key = hashlib.md5(f"{f.name}|{f.stat().st_size}".encode()).hexdigest()[:10]
        part = N / "parts" / f"{key}.json"
        got = doc_json(part)
        if got is None and co_giong() >= DU:
            print(f"[{i+1}/{len(files)}] {f.name}: đã đủ giọng, không cần nghe", flush=True); continue
        if got is None:
            bao(i); print(f"[{i+1}/{len(files)}] {f.name}", flush=True)
            tam = W / "tam"; tam.mkdir(exist_ok=True)
            w24, w16 = tam / "24.wav", tam / "16.wav"
            r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(f),
                                "-vn", "-ac", "1", "-ar", str(SR), str(w24), "-vn", "-ac", "1", "-ar", "16000", str(w16)])
            if r.returncode:
                print(f"  Bỏ qua, không đọc được tiếng trong {f.name}", flush=True); xong += dai[f]; continue
            got, du, khuc = [], False, chia_khuc(w16, sf.info(w16).duration)
            for k, (a, b) in enumerate(khuc):
                kf = N / "khuc" / f"{key}_{k:03d}.json"
                ds = doc_json(kf)
                if ds is None:
                    if model is None:
                        from faster_whisper import WhisperModel
                        model = WhisperModel("large-v3", device="cpu", compute_type="int8",
                                             cpu_threads=max(4, (os.cpu_count() or 8) // 2))
                    x, _ = sf.read(w16, start=int(a * 16000), stop=int(b * 16000), dtype="float32")
                    segs, _ = model.transcribe(x, language=TIENG, initial_prompt="以下是普通话的句子，带标点符号。" if TIENG == "zh" else None, word_timestamps=True, vad_filter=True)
                    y, _ = sf.read(w24, start=int(a * SR), stop=int(b * SR), dtype="float32")
                    ds = []
                    for j, g in enumerate(group([w for s in segs for w in (s.words or [])])):
                        conf = sum(w.probability for w in g) / len(g)
                        if conf < TIN_CAY:
                            continue
                        s, e = max(0, g[0].start - 0.1), g[-1].end + 0.15
                        uid = f"{key}_{k:03d}_{j:04d}"
                        sf.write(N / "clips" / f"{uid}.wav", y[int(s * SR):int(e * SR)], SR)
                        ds.append([uid, " ".join("".join(w.word for w in g).split()), e - s, conf])
                    luu(kf, ds); moi += b - a
                    print(f"  khúc {k+1}/{len(khuc)}: {len(ds)} câu", flush=True)
                else:
                    print(f"  khúc {k+1}/{len(khuc)}: đã có, bỏ qua", flush=True)
                got += ds; bao(i, b)
                if co_giong() >= DU and k + 1 < len(khuc):
                    du = True; break
            if not du:          # nghe dở vì đã đủ giọng thì không đánh dấu là xong cả video
                luu(part, got)
            w24.unlink(); w16.unlink()
        xong += dai[f]; rows += got; got = []
        phut = sum(r[2] for r in rows) / 60
        print(f"[{i+1}/{len(files)}] {f.name}: cộng dồn {len(rows)} câu, {phut:.1f} phút giọng dùng được", flush=True)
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
