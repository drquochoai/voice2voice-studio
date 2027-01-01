"""Chép lời video để lồng tiếng, chạy ở tiến trình riêng (du_an.py mở): thư viện nghe và thư viện GPU nằm chung trong máy chủ thì làm sập máy chủ.
Mỗi dòng vào là một việc {"wav", "tam", "ra"}; mô hình chỉ nạp một lần cho mọi video. Trả lời từng dòng: PHAN <0..1>, XONG, hoặc LOI <lý do>. Hết dòng vào thì tự thoát, trả lại bộ nhớ.
Nghe theo khúc ~5 phút, xong khúc nào cất khúc đó vào `tam`, ngắt giữa chừng thì làm tiếp được."""
import json, os, sys, traceback
from pathlib import Path
import numpy as np, soundfile as sf

SR, KHUC = 16000, float(os.environ.get("KHUC", 300))
TIN_CAY = 0.35          # câu máy nghe quá không chắc thường là tiếng nhạc, tiếng ồn bị nghe thành chữ

# Cho máy xem trước một câu có dấu câu, nếu không có lúc nó chép cả đoạn liền một mạch, không biết câu nào hết ở đâu
MOI = dict(zh="以下是普通话的句子，带标点符号。", en="Hello, and welcome back. Today, we have a lot to do.", ja="こんにちは。今日は、よろしくお願いします。", ko="안녕하세요. 오늘은, 잘 부탁드립니다.", vi="Xin chào các bạn. Hôm nay, chúng ta bắt đầu nhé.",
           es="Hola, bienvenidos. Hoy, vamos a empezar.", fr="Bonjour, et bienvenue. Aujourd'hui, nous commençons.", de="Hallo, und willkommen. Heute, fangen wir an.", ru="Здравствуйте, друзья. Сегодня, мы начинаем.", pt="Olá, bem-vindos. Hoje, vamos começar.")


def che(g):
    """Câu dài quá 7 giây: tách ở chỗ người nói nghỉ lâu nhất, để lời đọc không chạy trước hình."""
    if g[-1][1] - g[0][0] > 7:
        nghi = [(g[i][0] - g[i - 1][1], i) for i in range(1, len(g)) if g[i - 1][1] - g[0][0] >= 1.5 and g[-1][1] - g[i][0] >= 1.5]
        if nghi and max(nghi)[0] >= 0.3:
            i = max(nghi)[1]; return che(g[:i]) + che(g[i:])
    return [g]


def gom(tu):
    """[(bắt đầu, kết thúc, chữ, độ chắc)] -> các câu để dịch và đọc: ngắt ở cuối câu, chỗ nghỉ, hoặc dấu phẩy khi đã dài."""
    ra, nay = [], []
    for w in tu:
        if nay and (w[0] - nay[-1][1] > 0.8 or w[1] - nay[0][0] > 14):
            ra.append(nay); nay = []
        nay.append(w); dai, cuoi = w[1] - nay[0][0], w[2].strip()[-1:]
        if cuoi and (cuoi in ".?!…。？！" and dai >= 1.2 or cuoi in ",;:，、；：" and dai >= 8):
            ra.append(nay); nay = []
    ra += [nay] if nay else []
    kq = []
    for g in [y for x in ra for y in che(x)]:
        c = " ".join("".join(w[2] for w in g).split())
        if sum(w[3] for w in g) / len(g) >= TIN_CAY and any(k.isalnum() for k in c):
            kq.append(dict(start=round(g[0][0], 2), end=round(max(g[-1][1], g[0][0] + 0.2), 2), goc=c))
    return kq


def chia_khuc(wav, dai):
    """Cắt ở chỗ im nhất trong 1/5 cuối mỗi khúc, để không cắt ngang chữ."""
    moc, f = [0.0], int(0.3 * SR)
    while dai - moc[-1] > KHUC * 1.1:
        a = moc[-1] + KHUC * 0.8
        x, _ = sf.read(wav, start=int(a * SR), stop=int((moc[-1] + KHUC) * SR), dtype="float32")
        moc.append(a + (int(np.argmin((x[: len(x) // f * f].reshape(-1, f) ** 2).mean(1))) + 0.5) * 0.3)
    return list(zip(moc, moc[1:] + [dai]))


def sot(x, tu, a):
    """Những chỗ có tiếng nói từ 1,2 giây trở lên mà không có chữ nào."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    ra, tu = [], sorted(w[:2] for w in tu)
    for s in get_speech_timestamps(x, VadOptions(min_silence_duration_ms=300, speech_pad_ms=100)):
        c, d = a + s["start"] / SR, a + s["end"] / SR
        for w0, w1 in tu + [(d, d)]:
            if w1 <= c:
                continue
            if min(w0, d) - c >= 0.4:
                if ra and c - ra[-1][1] < 1 and not any(ra[-1][1] <= w[0] < c for w in tu):        # cùng một câu, chỉ nghỉ lấy hơi
                    ra[-1] = (ra[-1][0], min(w0, d))
                else:
                    ra.append((c, min(w0, d)))
            c = max(c, w1)
            if c >= d:
                break
    return [x for x in ra if x[1] - x[0] >= 1.2]


def luu(p, d):
    tam = f"{p}.tam"
    with open(tam, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(tam, p)


def doc_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class Nghe:
    def __init__(self):
        import nghe_gpu
        from faster_whisper import BatchedInferencePipeline
        self.g = nghe_gpu; self.m, self.lo, _ = nghe_gpu.mo_tot(); self.ong = BatchedInferencePipeline(self.m)

    def _diem_tieng(self, x):
        """{mã tiếng: điểm} của tối đa 30 giây tiếng nói."""
        if not isinstance(self.m.model, self.g.Whisper):
            return dict(self.m.detect_language(x)[2])
        import torch
        from faster_whisper.audio import pad_or_trim
        w = self.m.model
        with torch.inference_mode():
            h, _ = w._giai(torch.tensor([[50258]], device=w.may), 0, w._nho_cheo(w.encode(pad_or_trim(self.m.feature_extractor(x)[..., :-1]))))
            d = w._diem_chu(h[0, -1])[50259:50359].softmax(-1).tolist()
        return {self.m.hf_tokenizer.id_to_token(50259 + i).strip("<|>"): s for i, s in enumerate(d)}

    def tieng(self, wav, khuc):
        """Nghe thử vài chỗ có lời ở đầu, giữa, cuối video rồi mới kết luận: nhiều video mở đầu bằng nhạc hoặc lời chào tiếng khác."""
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        tong = {}
        for a, b in {khuc[0], khuc[len(khuc) // 2], khuc[-1]}:
            x, _ = sf.read(wav, start=int(a * SR), stop=int(b * SR), dtype="float32"); ds = get_speech_timestamps(x, VadOptions())
            if not ds:
                continue
            y = np.concatenate([x[d["start"]:d["end"]] for d in ds])
            for k in {0, max(0, len(y) // 2 - 15 * SR)}:
                for t, s in self._diem_tieng(y[k:k + 30 * SR]).items():
                    tong[t] = tong.get(t, 0) + s
        return max(tong, key=tong.get) if tong else ""

    def _chep(self, x, t, a, bao=lambda g: None):
        """Các chữ trong đoạn tiếng x, bắt đầu ở giây a của video."""
        tu = []
        for s in self.ong.transcribe(x, language=t, word_timestamps=True, batch_size=self.lo, initial_prompt=MOI.get(t))[0]:
            tu += [(a + float(w.start), a + float(w.end), w.word, float(w.probability)) for w in s.words or []]; bao(a + s.end)
        return tu

    def lam(self, d):
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        wav, kho = d["wav"], Path(d["tam"]); kho.mkdir(parents=True, exist_ok=True)
        dai = sf.info(wav).duration; khuc = chia_khuc(wav, dai); t = doc_json(kho / "tieng.json")
        if t is None:
            t = self.tieng(wav, khuc); luu(kho / "tieng.json", t)
        doan = []
        for i, (a, b) in enumerate(khuc if t else []):
            p = kho / f"khuc_{i:03d}.json"; ds = doc_json(p)
            if ds is None:
                x, _ = sf.read(wav, start=int(a * SR), stop=int(b * SR), dtype="float32"); tu = []
                if get_speech_timestamps(x, VadOptions()):
                    tu = self._chep(x, t, a, lambda g: noi(f"PHAN {min(b, g) / dai:.3f}"))
                    # máy hay ngừng chép sau một câu nghe như lời kết: chỗ có tiếng nói mà chưa có chữ thì nghe lại riêng chỗ đó
                    for c, d_ in sot(x, tu, a):
                        tu += self._chep(x[int((c - a) * SR):int((d_ - a) * SR)], t, c)
                    tu.sort(key=lambda w: w[0])
                ds = gom(tu); luu(p, ds)
            doan += ds; noi(f"PHAN {b / dai:.3f}")
        luu(d["ra"], dict(tieng=t, doan=doan, sang=""))


def noi(chu):
    that.write(chu + "\n"); that.flush()


if __name__ == "__main__":
    that, sys.stdout = sys.stdout, sys.stderr       # chữ do thư viện in ra không được lẫn vào câu trả lời
    may = None
    for dong in sys.stdin:
        try:
            if may is None:
                may = Nghe()
            may.lam(json.loads(dong)); noi("XONG")
        except Exception as e:
            traceback.print_exc(); noi("LOI " + " ".join(str(e).split())[:300])
            if may is None or "memory" in str(e).lower():
                sys.exit(1)
