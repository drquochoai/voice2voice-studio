# Được gọi từ BAM_VAO_DAY.bat, hoặc tự chạy khi đăng nhập (-Viec tu_chay) để làm tiếp việc dở
param([string]$Viec)
Get-ChildItem "$PSScriptRoot\cua_so\*.ps1" | Unblock-File
. "$PSScriptRoot\cua_so\chung.ps1"
if ($Viec -eq "tu_chay") {
    $v, $g = (Doc-Chu "$CacGiong\dang_chay.txt").Trim() -split "\|", 2
    if ($v -eq "train" -and $g -and -not (Dang-Chay)) { Chay-Nen "train" $g }
}
Mo-An "$PSScriptRoot\cua_so\khoi_dong.ps1" ""
exit 0
