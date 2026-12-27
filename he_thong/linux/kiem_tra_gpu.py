import torch
print("PyTorch:", torch.__version__)
if not torch.cuda.is_available():
    raise SystemExit("CHUA THAY GPU")
print("GPU:", torch.cuda.get_device_name(0))
if torch.version.hip:
    torch.backends.cudnn.enabled = False      # giống chay.py: MIOpen lỗi trên WSL2
m = torch.nn.Linear(512, 512).cuda()          # thử cả chiều train, không chỉ chiều chạy
c = torch.nn.Conv1d(64, 64, 31, padding=15, groups=64).cuda()
for _ in range(20):
    m(torch.randn(64, 512, device="cuda")).pow(2).mean().backward()
c(torch.randn(4, 64, 500, device="cuda")).pow(2).mean().backward()
if not all(torch.isfinite(p.grad).all().item() for p in (m.weight, c.weight)):
    raise SystemExit("GPU tinh SAI (nan)")
print("GPU OK")
