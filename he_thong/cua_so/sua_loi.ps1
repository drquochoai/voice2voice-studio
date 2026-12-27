# Tự kiểm tra, tự sửa, rồi ghi BAO_LOI.txt. Không đụng tới CAC_GIONG và KET_QUA.
. "$PSScriptRoot\chung.ps1"
$ErrorActionPreference = "Continue"
$so = New-Object Collections.Generic.List[string]
function Ghi($dau, $chu) { Write-Host "  [$dau] $chu"; $so.Add("[$dau] $chu") }
function Song { try { $q = [Net.HttpWebRequest]::Create("http://127.0.0.1:17860/api/song"); $q.Proxy = $null; $q.Timeout = 3000; $p = $q.GetResponse(); $p.Dispose(); $true } catch { $false } }
function Linux([string]$lenh) { & wsl.exe -d $D -u root --cd "$Goc" --exec bash -c $lenh 2>$null }
$ban = (Doc-Chu "$Goc\VERSION").Trim()
Write-Host "`nVoice2Voice Studio, phiên bản $ban. Đang kiểm tra...`n"
$so.Add("Voice2Voice Studio $ban, $(Get-Date -Format 'yyyy-MM-dd HH:mm')")
$so.Add("Windows $([Environment]::OSVersion.Version), card: $((Get-CimInstance Win32_VideoController | ForEach-Object Name) -join '; '), loại $(Loai-May)")

Get-ChildItem "$Goc\he_thong" -Recurse -Include *.ps1 | Unblock-File
if (Dang-Chay) {
    Ghi "..." "Máy đang cài đặt hoặc đang tạo giọng. Hãy chờ xong, hoặc bấm Tạm dừng, rồi chạy lại file này."
} else {
    $l = Kiem-May
    if ($l) { Ghi "LỖI" $l }
    elseif (-not (Co-Ubuntu)) { Ghi "SỬA" "Chưa có Ubuntu. Đang mở phần mềm để cài..."; Mo-An "$PSScriptRoot\khoi_dong.ps1" "" }
    else {
        Ghi "ĐƯỢC" "Windows và Ubuntu"
        Linux "true"
        if ($LASTEXITCODE -ne 0) { & wsl.exe --terminate $D | Out-Null; Start-Sleep 3; Linux "true" }
        if ($LASTEXITCODE -ne 0) { Ghi "LỖI" "Ubuntu không khởi động được. Hãy khởi động lại máy rồi chạy lại file này." }
        else {
            # thiếu một phần nào thì bỏ dấu "đã cài" để máy cài bù đúng phần đó
            $thu = Linux "bash he_thong/linux/kiem_tra_cai.sh"
            if (@($thu)[-1] -eq "TOT") { Ghi "ĐƯỢC" "Các phần đã cài" }
            else { $so.Add("$thu"); Ghi "SỬA" "Có phần bị thiếu hoặc hỏng. Đang cài bù, phần còn tốt được dùng lại."; Linux "rm -f /root/giong/.cai_xong /root/giong/.cai_2; pkill -f linux/may_chu.py; sleep 1" }
            if (Song) { Ghi "ĐƯỢC" "Phần mềm đang chạy" }
            else {
                Linux "pkill -f linux/may_chu.py; true"; Ghi "SỬA" "Đang mở lại phần mềm..."
                Mo-An "$PSScriptRoot\khoi_dong.ps1" ""
                if (@($thu)[-1] -eq "TOT") {
                    for ($i = 0; $i -lt 60 -and -not (Song); $i++) { Start-Sleep 1 }
                    if (Song) { Ghi "ĐƯỢC" "Phần mềm đã chạy lại" } else { Ghi "LỖI" "Phần mềm vẫn chưa chạy được." }
                }
            }
            $so.Add("--- card đồ họa"); $so.Add((Linux "bash he_thong/linux/kiem_tra_cai.sh card") -join "`n")
            $so.Add("--- nhật ký phần mềm"); $so.Add((Linux "tail -n 40 /root/giong/may_chu.txt") -join "`n")
            $nk = Doc-Chu "$CacGiong\_cai_dat\TIEN_DO\nhat_ky.txt"
            $so.Add("--- nhật ký cài đặt"); $so.Add($nk.Substring([Math]::Max(0, $nk.Length - 5000)))
        }
    }
}
# che tên tài khoản Windows, thư mục và tên các giọng trước khi người dùng gửi file này cho người khác
$t = ($so -join "`r`n").Replace($Goc, "<thư mục phần mềm>")
$lin = "/mnt/" + $Goc.Substring(0, 1).ToLower() + $Goc.Substring(2).Replace("\", "/"); $t = $t.Replace($lin, "<thư mục phần mềm>")
Get-ChildItem $CacGiong -Directory -ErrorAction SilentlyContinue | Where-Object Name -ne "_cai_dat" | Sort-Object { -$_.Name.Length } | ForEach-Object { $t = $t.Replace($_.Name, "<giọng>").Replace([uri]::EscapeDataString($_.Name), "<giọng>") }
$t = $t -replace "(?i)([\\/]Users[\\/])[^\\/\s`"']+", '$1<tên>'
[IO.File]::WriteAllText("$Goc\BAO_LOI.txt", $t, (New-Object Text.UTF8Encoding $true))
Write-Host "`nXong. Vẫn lỗi thì gửi file BAO_LOI.txt (cùng thư mục này) tại:"
Write-Host "https://github.com/drquochoai/voice2voice-studio/issues`n"
