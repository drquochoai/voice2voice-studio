# Bật hoặc tắt việc tự mở máy chủ khi đăng nhập Windows, để phần mềm khác gọi API lúc nào cũng được. Máy chủ gọi file này khi người dùng đổi lựa chọn trong Cài đặt.
param([switch]$Bat)
. "$PSScriptRoot\chung.ps1"
$Ten = "Voice2VoiceAPI"
if ($Bat) {
    if (-not (Test-Path $KhoaRun)) { New-Item $KhoaRun | Out-Null }
    Set-ItemProperty $KhoaRun $Ten "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSScriptRoot\khoi_dong.ps1`" -ChiMayChu"
} else { Remove-ItemProperty $KhoaRun $Ten -ErrorAction SilentlyContinue }
exit 0
