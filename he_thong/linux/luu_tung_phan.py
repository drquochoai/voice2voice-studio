"""Lưu train từng phần để mất điện vẫn chạy tiếp được.
- Cứ SAVE bước ghi một file trạng thái (ghi ra file tạm rồi mới đổi tên, nên không bao giờ có file hỏng nửa chừng).
- Cứ MOC bước xuất ngay một bản giọng dùng được vào MODEL/<mốc>/.
- Chỉ giữ 2 trạng thái mới nhất + mốc gần nhất, để không đầy ổ.
Dòng lệnh: luu_tung_phan.py tim  -> in "<vòng kế tiếp>\t<file>" ; luu_tung_phan.py chot -> xuất nốt mốc và chọn mốc tốt nhất
"""
import glob, os, re, shutil, sys, time
from pathlib import Path
import chay  # noqa: F401
import torch
import zipvoice.utils.checkpoint as C
from tien_do import con_lai, ghi

EXP, MODEL = Path(os.environ["TD"]) / "train/exp", Path(os.environ["GIONG"]) / "MODEL"
ITERS, SAVE, MOC = (int(os.environ[k]) for k in ("ITERS", "SAVE", "MOC"))


GHI = torch.save


def luu(obj, path):
    tam = f"{path}.tam"
    with open(tam, "wb") as f:
        GHI(obj, f); f.flush(); os.fsync(f.fileno())
    os.replace(tam, path)


def buoc(p):
    return int(re.search(r"checkpoint-(\d+)\.pt$", str(p)).group(1))


def chot():
    co = {buoc(p): p for p in C.find_checkpoints(EXP)}
    for i in sorted(co):
        d = MODEL / str(i)
        if i % MOC or i - MOC not in co or (d / f"checkpoint-{i}.pt").exists():
            continue
        tb = C.average_checkpoints_with_averaged_model(co[i - MOC], co[i])
        d.mkdir(parents=True, exist_ok=True)
        for t in ("model.json", "tokens.txt"):
            shutil.copyfile(EXP / t, d / t)
        luu({"model": {k: v.half() if v.is_floating_point() else v for k, v in tb.items()}}, d / f"checkpoint-{i}.pt")
        print(f"Da xuat giong moc {i}", flush=True)


def don(out_dir, topk=0, rank=0):
    chot()
    ck = C.find_checkpoints(EXP)
    giu = set(ck[:2]) | set([p for p in ck if buoc(p) % MOC == 0][:1])
    for p in ck:
        if p not in giu:
            os.remove(p)


def tim():
    for t in EXP.glob("*.tam"):
        t.unlink()
    for p in C.find_checkpoints(EXP):
        try:
            return torch.load(p, map_location="cpu", weights_only=False, mmap=True)["cur_epoch"] + 1, p
        except Exception as e:
            print("Bo qua file hong:", p, e, file=sys.stderr); os.rename(p, f"{p}.hong")
    return 1, ""


def nap(params, model, model_avg, model_ema=None):
    s = C.load_checkpoint(Path(os.environ["TIEP_TUC"]), model=model, model_avg=model_avg, strict=True)
    for k in ("best_train_epoch", "best_valid_epoch", "batch_idx_train", "best_train_loss", "best_valid_loss"):
        params[k] = s[k]
    print("TRAIN TIEP TU BUOC", s["batch_idx_train"], flush=True)
    return s


def va():
    """Thay cách lưu/nạp của ViZipvoice bằng cách trên."""
    goc = C.save_checkpoint

    def save_checkpoint(filename, *a, **k):
        if not Path(filename).name.startswith("checkpoint-"):
            Path(filename).touch(); return      # bản gốc ghi ~2 GB mỗi vòng dữ liệu, không cần
        that = torch.save
        torch.save = luu
        try:
            goc(filename, *a, **k)
        finally:
            torch.save = that
    C.save_checkpoint, C.remove_checkpoints, C.resume_checkpoint = save_checkpoint, don, nap

    from zipvoice.utils.lr_scheduler import FixedLRScheduler
    cu, dau = FixedLRScheduler.step_batch, []

    def step_batch(self, batch=None, *a, **k):
        cu(self, batch, *a, **k)
        if not dau:
            dau.extend((batch, time.time()))
        if batch % 5 == 0:
            n = batch - dau[0]
            eta = f", còn khoảng {con_lai((time.time() - dau[1]) / n * (ITERS - batch))}" if n >= 10 else ""
            ghi(4, min(batch, ITERS), ITERS, f"Đang train: bước {min(batch, ITERS)}/{ITERS}{eta}")
    FixedLRScheduler.step_batch = step_batch


def chon():
    loss = {}
    for f in sorted(glob.glob(f"{glob.escape(str(EXP))}/log/*")):
        for a, b in re.findall(r"global_batch_idx: (\d+), validation: loss=([\d.]+)", open(f, errors="ignore").read()):
            loss[int(a)] = float(b)
    co = sorted(int(d.name) for d in MODEL.iterdir() if d.name.isdigit() and list(d.glob("checkpoint-*.pt")))
    c = {k: loss[k] for k in co if k in loss}
    tot = min(c, key=c.get) if c else co[-1]
    print("Sai so tung moc:", c, "-> chon", tot, flush=True)
    (MODEL / "chon.txt").write_text(str(tot))


if __name__ == "__main__":
    if sys.argv[1] == "tim":
        print("%d\t%s" % tim())
    else:
        chot(); chon()
