# Chạy ẩn một việc (train hoặc cai) cho một giọng. Đóng cửa sổ chính thì việc này vẫn chạy.
param([string]$Viec, [string]$Giong)
. "$PSScriptRoot\chung.ps1"
$moi = $false
$khoa = New-Object Threading.Mutex($true, "Local\$TenKhoa", [ref]$moi)
if (-not $moi) { exit }

function Hong($chu) { Ghi-TienDo $Giong $Viec $chu "loi"; Remove-ItemProperty $KhoaRun $TenKhoa -ErrorAction SilentlyContinue; exit }
function Khoi-Dong-Lai {
    $r = Hoi-Hop "Cần khởi động lại máy một lần.`n`nHãy LƯU các việc đang làm rồi bấm OK. Sau khi bạn đăng nhập lại, chương trình tự chạy tiếp." "OKCancel"
    Ghi-TienDo $Giong $Viec "Cần khởi động lại máy để cài tiếp." "dung"
    if ($r -eq "OK") { Restart-Computer -Force }
    exit
}
try {
    [IO.File]::WriteAllText("$CacGiong\dang_chay.txt", "$Viec|$Giong")
    # Không cho máy tự ngủ khi đang chạy
    Add-Type -Name Nguon -Namespace Win -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
    [Win.Nguon]::SetThreadExecutionState([uint32]"0x80000001") | Out-Null
    # Mất điện hay tắt máy giữa chừng: lần đăng nhập sau tự mở lại và chạy tiếp. Xong việc thì gỡ ra.
    if ($Viec -in "train", "cai") {
        if (-not (Test-Path $KhoaRun)) { New-Item $KhoaRun | Out-Null }
        Set-ItemProperty $KhoaRun $TenKhoa "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Goc\he_thong\chinh.ps1`" -Viec tu_chay"
    }
    if ($Viec -eq "cai") { $l = Kiem-May; if ($l) { Hong $l } }
    if (-not (Test-Path "$env:ProgramFiles\WSL\wsl.exe") -or -not (Co-Ubuntu)) {
        Ghi-TienDo $Giong $Viec "Đang chuẩn bị Windows (WSL2, Ubuntu). Windows hỏi quyền thì bấm Yes." "dang_chay"
        $vmp = Get-CimInstance Win32_OptionalFeature -Filter "Name='VirtualMachinePlatform'" -ErrorAction SilentlyContinue
        if (-not (Test-Path "$env:ProgramFiles\WSL\wsl.exe") -or $vmp.InstallState -ne 1) {
            try { $p = Start-Process wsl.exe -ArgumentList "--install --no-distribution" -Verb RunAs -Wait -PassThru } catch { Hong "Bạn chưa bấm Yes. Hãy bấm Bắt đầu lần nữa." }
            if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) { Hong "Cài WSL2 bị lỗi (mã $($p.ExitCode)). Kiểm tra mạng rồi bấm lại." }
            Khoi-Dong-Lai
        }
        $ErrorActionPreference = "Continue"
        & wsl.exe --update | Out-Null
        & wsl.exe --install -d $D --no-launch | Out-Null
        if (-not (Co-Ubuntu)) { & wsl.exe --install -d $D --no-launch --web-download | Out-Null }      # Microsoft Store bị chặn thì tải thẳng
        if (-not (Co-Ubuntu) -and (Get-Command ubuntu2404.exe -ErrorAction SilentlyContinue)) { & ubuntu2404.exe install --root | Out-Null }
    }
    $ErrorActionPreference = "Continue"
    & wsl.exe -d $D -u root --exec true | Out-Null
    if ($LASTEXITCODE -ne 0) { & wsl.exe --terminate $D | Out-Null; Start-Sleep 3; & wsl.exe -d $D -u root --exec true | Out-Null }
    if ($LASTEXITCODE -ne 0) { Hong "Ubuntu chưa chạy được. Hãy khởi động lại máy rồi thử lại. Nếu vẫn lỗi, có thể cần bật Virtualization (SVM) trong BIOS." }
    $loai = Loai-May
    $ma = Goi-Linux $Viec, $Giong, $loai
    if ($ma -eq 12) { Goi-Linux "dung" | Out-Null; $ma = Goi-Linux $Viec, $Giong, $loai }   # việc cũ còn sót lại
    # Mã lạ = bị ngắt ngang (tắt máy): giữ lại lệnh tự chạy tiếp
    if ($ma -in 0, 10, 11, 20) { Remove-ItemProperty $KhoaRun $TenKhoa -ErrorAction SilentlyContinue }
    else { $t = Doc-TienDo $Giong $Viec; if (-not $t -or $t.trang_thai -eq "dang_chay") { Ghi-TienDo $Giong $Viec "Đã dừng. Phần đã làm được giữ nguyên, bấm Chạy tiếp để làm tiếp." "dung" } }
} catch { Hong "Lỗi: $($_.Exception.Message)" }
finally { $khoa.ReleaseMutex(); $khoa.Dispose() }
