# Hàm dùng chung cho cửa sổ và phần chạy nền
$ErrorActionPreference = "Stop"
$env:WSL_UTF8 = "1"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Goc = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$D = "Ubuntu-24.04"
$CacGiong = Join-Path $Goc "CAC_GIONG"
$KhoaRun = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$TenKhoa = "GiongDocDangChay"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, System.IO.Compression.FileSystem
Add-Type -Name CuaSo -Namespace Win -MemberDefinition @"
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
"@

function Hoi-Hop($chu, $nut = "OK", $bieutuong = "Information") {
    $cha = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true }
    try { "$([System.Windows.Forms.MessageBox]::Show($cha, $chu, 'Voice2Voice Studio', $nut, $bieutuong))" } finally { $cha.Dispose() }
}
function Loai-May {
    $ten = (Get-CimInstance Win32_VideoController | ForEach-Object Name) -join ";"
    if ($ten -match "NVIDIA") { "nvidia" } elseif ($ten -match "80[456]0S") { "amd8060" } else { "cpu" }
}
function Co-Ubuntu {
    try { $ds = & wsl.exe -l -q 2>$null } catch { return $false }
    @($ds | ForEach-Object { "$_".Trim() }) -contains $D
}
function Kiem-May {     # những thứ chắc chắn làm hỏng việc cài: báo trước bằng lời dễ hiểu. Không có gì thì trả về rỗng
    if ([Environment]::OSVersion.Version.Build -lt 19041) { return "Windows này quá cũ. Hãy cập nhật Windows 10 (bản 2004 trở lên) hoặc Windows 11." }
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq "ARM64") { return "Phần mềm chưa chạy được trên loại máy này (cần Windows 64-bit, chip Intel hoặc AMD)." }
    if ($Goc -like "\\\\*") { return "Hãy chép thư mục phần mềm vào ổ đĩa trong máy (ví dụ ổ D) rồi mở lại." }
    $c = Get-CimInstance Win32_ComputerSystem; $v = Get-CimInstance Win32_Processor | Select-Object -First 1
    if (-not $c.HypervisorPresent -and $v.VirtualizationFirmwareEnabled -eq $false) { return "Máy đang tắt tính năng ảo hóa. Hãy vào BIOS bật Virtualization (Intel VT-x hoặc AMD SVM) rồi mở lại. Người bán máy có thể làm giúp." }
    if (-not (Test-Path "\\wsl.localhost\$D\root\giong\.cai_xong")) {
        $o = [Math]::Floor((Get-PSDrive $env:SystemDrive[0]).Free / 1GB)
        if ($o -lt 30) { return "Ổ $env:SystemDrive chỉ còn trống $o GB, cần khoảng 30 GB. Hãy dọn bớt rồi bấm Thử lại." }
    }
}
function Goi-Linux([string[]]$thamso) {
    & wsl.exe -d $D -u root --cd "$Goc" --exec bash he_thong/linux/viec.sh @thamso | Out-Null
    $LASTEXITCODE
}
function Dang-Chay {
    $m = $null
    if ([Threading.Mutex]::TryOpenExisting("Local\$TenKhoa", [ref]$m)) { $m.Dispose(); $true } else { $false }
}
function Doc-Chu($file) {     # đọc được cả khi Linux đang ghi
    try {
        $f = [IO.File]::Open($file, "Open", "Read", "ReadWrite, Delete")
        try { (New-Object IO.StreamReader($f, [Text.Encoding]::UTF8)).ReadToEnd() } finally { $f.Dispose() }
    } catch { "" }
}
function Doc-TienDo($ten, $viec) {
    $t = Doc-Chu "$CacGiong\$ten\TIEN_DO\tien_do_$viec.json"
    if ($t) { try { $t | ConvertFrom-Json } catch { } }
}
function Ghi-TienDo($ten, $viec, $chu, $trangthai) {
    $td = "$CacGiong\$ten\TIEN_DO"; New-Item -ItemType Directory -Force $td | Out-Null
    $cu = Doc-TienDo $ten $viec; if (-not $cu.buoc) { $cu = @{ buoc = 1; xong = 0; tong = 0 } }      # giữ nguyên bước đang dở
    $o = @{ buoc = $cu.buoc; xong = $cu.xong; tong = $cu.tong; chu = $chu; trang_thai = $trangthai; luc = 0 } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText("$td\tien_do_$viec.json", $o)
}
function Mo-An($file, $thamso) {
    # Không dùng "-WindowStyle Hidden": nó ẩn luôn cả các cửa sổ và hộp thoại của chương trình
    $i = New-Object Diagnostics.ProcessStartInfo "powershell.exe", "-NoProfile -ExecutionPolicy Bypass -File `"$file`" $thamso"
    $i.UseShellExecute = $false; $i.CreateNoWindow = $true
    [void][Diagnostics.Process]::Start($i)
}
function Chay-Nen($viec, $ten) {
    Mo-An "$PSScriptRoot\chay_nen.ps1" "-Viec $viec -Giong `"$ten`""
    for ($i = 0; $i -lt 40 -and -not (Dang-Chay); $i++) { Start-Sleep -Milliseconds 200 }
}
