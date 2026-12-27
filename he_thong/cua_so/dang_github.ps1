# Đăng lên GitHub. Mỗi lần đăng tăng đúng 1 phiên bản: 1, 2, 3...
# dang_github.ps1 [-LoiNhan "Có gì mới"] [-ChiKiem]     -ChiKiem: chỉ kiểm tra, không đăng
param([string]$LoiNhan = "", [string]$KyTen = "", [switch]$ChiKiem)      # KyTen: dòng cuối của lời ghi commit, ví dụ Co-Authored-By
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Goc = Split-Path -Parent (Split-Path -Parent $PSScriptRoot); Set-Location $Goc
$Kho = "drquochoai/voice2voice-studio"
function Hong($chu) { Write-Host "DỪNG: $chu" -ForegroundColor Red; exit 1 }
foreach ($x in "git", "gh") { if (-not (Get-Command $x -ErrorAction SilentlyContinue)) { Hong "Máy chưa có $x." } }
gh auth status *> $null; if ($LASTEXITCODE) { Hong "Chưa đăng nhập GitHub. Gõ: gh auth login" }
if ((git branch --show-current) -ne "main") { Hong "Không ở nhánh main." }

# Số tiếp theo lấy từ GitHub, không lấy từ máy, nên không bao giờ trùng hay nhảy số
$the = @(git ls-remote --tags origin); if ($LASTEXITCODE) { Hong "Không vào được GitHub. Kiểm tra mạng." }
$lon = 0; foreach ($d in $the) { if ($d -match "refs/tags/v(\d+)$") { $lon = [Math]::Max($lon, [int]$Matches[1]) } }
git fetch -q origin 2>$null
if ($lon -gt 0) { git merge-base --is-ancestor origin/main HEAD; if ($LASTEXITCODE) { Hong "Trên GitHub có thay đổi mà máy này chưa có. Cần gộp trước (git pull)." } }

# Lần trước đứt mạng sau khi đẩy mã nhưng chưa có trang tải về: làm nốt số đó, không tăng
function Tao-TrangTai($n, $chu) {
    $z = Join-Path $env:TEMP "voice2voice-studio-v$n.zip"
    git archive --format=zip --prefix="Voice2Voice Studio/" -o $z "v$n"; if ($LASTEXITCODE) { Hong "Không đóng gói được." }
    $f = [IO.Path]::GetTempFileName(); [IO.File]::WriteAllText($f, "$chu`n`nTải file **voice2voice-studio-v$n.zip** bên dưới, giải nén, rồi bấm đúp **BAM_VAO_DAY.bat**.")
    gh release create "v$n" $z -R $Kho --title "Phiên bản $n" --notes-file $f --verify-tag; $m = $LASTEXITCODE
    Remove-Item $z, $f; if ($m) { Hong "Mã đã lên GitHub nhưng chưa tạo được trang tải về. Chạy lại file này là được." }
    Write-Host "Xong phiên bản $n`: https://github.com/$Kho/releases/tag/v$n" -ForegroundColor Green
}
if ($lon -gt 0 -and -not $ChiKiem) {
    $co = @(gh release list -R $Kho --limit 100 --json tagName -q ".[].tagName")
    if ($LASTEXITCODE -eq 0 -and $co -notcontains "v$lon") { git fetch -q origin tag "v$lon" 2>$null; Tao-TrangTai $lon "Phiên bản $lon"; exit 0 }
}

git add -A
$ds = @(git -c core.quotepath=false ls-files)
# Chặn đồ riêng tư: giọng, bài đọc, âm thanh, video, file lớn, địa chỉ mail, đường dẫn máy cá nhân, mã khóa
$xau = @($ds | Where-Object { $_ -match "^(CAC_GIONG|KET_QUA)/|\.(wav|mp3|m4a|opus|flac|mp4|mkv|mov|pt|safetensors|zip|log|env)$|BAO_LOI|nhat_ky" })
$xau += @($ds | Where-Object { (Test-Path -LiteralPath $_) -and (Get-Item -LiteralPath $_).Length -gt 3MB })
$xau += @(git -c core.quotepath=false grep --cached -I -l -E "[A-Za-z0-9._-]+@(gmail|yahoo|outlook|hotmail)\.|[\\/]Users[\\/][A-Za-z0-9]|gh[pousr]_[A-Za-z0-9]{20}|sk-[A-Za-z0-9_-]{20}|hf_[A-Za-z0-9]{20}")
if ($LASTEXITCODE -gt 1) { git reset -q; Hong "Không soát được đồ riêng tư nên không đăng." }
if ($xau) { git reset -q; Hong "Có file không nên đăng công khai: $(($xau | Select-Object -Unique) -join ', ')" }
foreach ($f in $ds | Where-Object { $_ -like "*.ps1" }) { $e = $null; [void][Management.Automation.Language.Parser]::ParseFile("$Goc\$f", [ref]$null, [ref]$e); if ($e) { git reset -q; Hong "$f viết sai: $($e[0].Message)" } }
if ($lon -gt 0) { git diff --cached --quiet "v$lon" 2>$null; if ($LASTEXITCODE -eq 0) { Write-Host "Không có gì mới so với phiên bản $lon, nên không đăng."; exit 0 } }
$n = $lon + 1
if ($ChiKiem) { git reset -q; Write-Host "Kiểm tra xong, $($ds.Count) file. Lần đăng tới là phiên bản $n."; exit 0 }

[IO.File]::WriteAllText("$Goc\VERSION", "$n`n"); git add VERSION
$chu = "Phiên bản $n"; if ($LoiNhan) { $chu += "`n`n$LoiNhan" }; if ($KyTen) { $chu += "`n`n$KyTen" }
$f = [IO.Path]::GetTempFileName(); [IO.File]::WriteAllText($f, $chu)
git diff --cached --quiet HEAD 2>$null; if ($LASTEXITCODE) { git commit -q -F $f; if ($LASTEXITCODE) { Hong "Không lưu được (git commit)." } }
Remove-Item $f
git tag -f "v$n" | Out-Null
git push --atomic origin main "refs/tags/v$n"; if ($LASTEXITCODE) { Hong "Chưa đẩy lên được. Chạy lại file này, vẫn là phiên bản $n." }
Tao-TrangTai $n $(if ($LoiNhan) { $LoiNhan } else { "Phiên bản $n" })
