# Đọc phụ đề hàng loạt bằng lệnh, hoặc kéo thả file/thư mục lên DOC_PHU_DE.bat. Chạy lại bao nhiêu lần cũng được: file đã có kết quả thì bỏ qua.
# Mã trả về: 0 xong hết, 1 có file lỗi, 2 không chạy được
[CmdletBinding(PositionalBinding = $false)]      # không có dòng này thì đường dẫn đầu tiên bị hiểu là tên giọng
param(
    [Parameter(ValueFromRemainingArguments)][string[]]$File,
    [string]$Giong, [string]$CauHinh, [double]$TocDo = 1, [switch]$DocLien, [double]$Nhanh = 1.3,
    [string]$Ra, [switch]$LamLai, [switch]$KhongCho, [switch]$KhongDich)
. "$PSScriptRoot\chung.ps1"
$Url = "http://127.0.0.1:17860"
$KeoTha = @($PSBoundParameters.Keys | Where-Object { $_ -ne "File" }).Count -eq 0      # không kèm tùy chọn nào: người dùng kéo thả, giữ cửa sổ lại cho đọc

function Thoat($ma) {
    if ($KeoTha -and -not [Console]::IsInputRedirected) {
        Write-Host "`nBấm một phím để đóng (tự đóng sau 60 giây)."
        for ($i = 0; $i -lt 600 -and -not [Console]::KeyAvailable; $i++) { Start-Sleep -Milliseconds 100 }
    }
    exit $ma
}
function Goi($duong, $kieu = "GET", [byte[]]$than) {
    $q = [Net.HttpWebRequest]::Create("$Url$duong"); $q.Proxy = $null; $q.Timeout = 60000; $q.Method = $kieu
    if ($kieu -ne "GET") { $q.ContentLength = $than.Length; $s = $q.GetRequestStream(); $s.Write($than, 0, $than.Length); $s.Dispose() }
    try { $p = $q.GetResponse() } catch {
        $e = $_.Exception; while ($e -and $e -isnot [Net.WebException]) { $e = $e.InnerException }
        if (-not $e -or -not $e.Response) { throw "MAT_KET_NOI" }
        $p = $e.Response; $loi = $true
    }
    $chu = try { (New-Object IO.StreamReader($p.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd() } finally { $p.Dispose() }
    $o = try { $chu | ConvertFrom-Json } catch { $null }
    if ($loi) { if ($o.detail) { throw "$($o.detail)" } else { throw "Lỗi: $chu" } }
    , @($o)
}
function Bao-Dam {      # phần mềm chưa mở thì mở ngầm
    try { return (Goi "/api/trang_thai")[0] } catch { if ("$_" -ne "MAT_KET_NOI") { throw } }
    Write-Host "Đang mở phần mềm..."
    # Không dùng Mo-An: máy chủ sẽ giữ luôn đường ra chữ của lệnh này, chương trình nào gọi lệnh rồi chờ sẽ bị treo
    Start-Process powershell.exe -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSScriptRoot\khoi_dong.ps1`" -ChiMayChu"
    for ($i = 0; $i -lt 90; $i++) { Start-Sleep 1; try { return (Goi "/api/trang_thai")[0] } catch { } }
    Write-Host "Chưa mở được phần mềm. Hãy bấm đúp BAM_VAO_DAY một lần rồi thử lại."; Thoat 2
}

if (-not $File) {
    Write-Host @"
Kéo thả file phụ đề hoặc cả thư mục lên biểu tượng DOC_PHU_DE.bat, hoặc gõ lệnh:

  DOC_PHU_DE.bat "D:\Phim\tap1.srt" "D:\Phu de" -Giong "Tên giọng" -CauHinh "Tên cấu hình" -Ra "D:\Am thanh"

  -Giong     tên giọng (bỏ trống: giọng dùng gần nhất)
  -CauHinh   cấu hình đã lưu trong Phòng thu (bỏ trống: cấu hình mặc định)
  -TocDo     0.6 đến 1.5, bỏ trống là 1
  -Nhanh     câu dài hơn chỗ trống thì đọc nhanh tối đa mấy lần, 1 đến 2, bỏ trống là 1.3
  -DocLien   đọc liền một mạch, không theo giờ của phụ đề
  -Ra        thư mục để kết quả (bỏ trống: KET_QUA\<giọng>\PHU_DE)
  -KhongDich đọc nguyên văn phụ đề khác tiếng với giọng (bỏ trống: dịch trước bằng máy dịch đã chọn trong Cài đặt)
  -LamLai    đọc lại cả những file đã có kết quả
  -KhongCho  xếp hàng xong thì thoát ngay, không chờ đọc

Nhận: .srt .vtt .ass .ssa .sub .sbv .lrc .smi .ttml .dfxp
"@
    Thoat 0
}

try {
    $duoi = ".srt", ".vtt", ".ass", ".ssa", ".sub", ".sbv", ".lrc", ".smi", ".sami", ".ttml", ".dfxp", ".xml"
    $hong = 0
    $ds = @(foreach ($x in $File) {
        if (Test-Path -LiteralPath $x -PathType Container) { Get-ChildItem -LiteralPath $x -Recurse -File | Where-Object { $duoi -contains $_.Extension.ToLower() -and $_.BaseName -notlike "*(khớp giọng)" } | Sort-Object FullName }
        elseif (Test-Path -LiteralPath $x) { Get-Item -LiteralPath $x }
        else { Write-Host "Không thấy: $x"; $hong++ }
    })
    if (-not $ds) { Write-Host "Không có file phụ đề nào."; Thoat 2 }
    if ($Ra) { $Ra = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Ra) }
    $s = Bao-Dam
    if (-not $Giong) { $Giong = $s.mac_dinh }
    Write-Host "Giọng: $Giong"
    $so = [Globalization.CultureInfo]::InvariantCulture
    $q = [ordered]@{ giong = $Giong; cau_hinh = $CauHinh; toc_do = $TocDo.ToString($so); nhanh = $Nhanh.ToString($so); kieu = $(if ($DocLien) { "lien" } else { "khop" }); noi = $Ra; dich = $(if ($KhongDich) { "khong" } else { "" }); lo = (Get-Date -Format "dd-MM HH'h'mm"); bo_qua = $(if ($LamLai) { "" } else { "1" }) }
    $q = @($q.GetEnumerator() | Where-Object { $_.Value } | ForEach-Object { "$($_.Key)=$([Uri]::EscapeDataString($_.Value))" }) -join "&"
    $cho = [ordered]@{}
    foreach ($f in $ds) {
        try {
            $r = (Goi "/api/phu_de/$([Uri]::EscapeDataString($f.Name))?$q" "PUT" ([IO.File]::ReadAllBytes($f.FullName)))[0]
            if ($r.bo_qua) { Write-Host "Đã có sẵn, bỏ qua: $($f.Name)  ->  $($r.ra.mp3)" } else { $cho[$r.ma] = $f.Name }
        } catch { if ("$_" -eq "MAT_KET_NOI") { throw }; Write-Host "LỖI  $_"; $hong++ }
    }
    if ($KhongCho) { Write-Host "Đã xếp hàng $($cho.Count) file."; Thoat ([int]($hong -gt 0)) }
    if ($cho.Count) { Write-Host "Đang đọc $($cho.Count) file. Đóng cửa sổ này máy vẫn đọc tiếp." }
    $tong = $cho.Count; $xong = 0
    while ($cho.Count) {
        Start-Sleep 1
        try { $kq = Goi "/api/phu_de?ma=$(@($cho.Keys | Select-Object -First 200) -join ',')" } catch { if ("$_" -ne "MAT_KET_NOI") { throw }; Bao-Dam | Out-Null; continue }      # máy chủ bị tắt ngang: mở lại, bài dở tự đọc tiếp
        foreach ($b in $kq[0..($kq.Count - 1)]) {
            if ($b.trang_thai -in "xong", "loi", "dung") {
                $xong++; $t = $cho[$b.ma]; $cho.Remove($b.ma)
                if ($b.trang_thai -eq "xong") { Write-Host "[$xong/$tong] Xong: $t  ->  $($b.ra.mp3)" }
                else { $hong++; Write-Host "[$xong/$tong] $(if ($b.trang_thai -eq 'loi') { "LỖI: $t  $($b.loi)" } else { "Đã bị dừng: $t" })" }
            } elseif ($b.dich) { Write-Progress -Activity "Đang dịch $($cho[$b.ma])" -Status "Câu $($b.dich[0])/$($b.dich[1]), xong $xong/$tong file" }
            elseif ($b.trang_thai -eq "dang_doc" -and $b.n) { Write-Progress -Activity "Đang đọc $($cho[$b.ma])" -Status "Câu $([int]$b.xong)/$($b.n), xong $xong/$tong file" -PercentComplete ([Math]::Min(100, 100 * $b.xong / $b.n)) }
        }
    }
    Write-Host $(if ($hong) { "Có $hong file chưa đọc được." } else { "Xong hết." })
    Thoat ([int]($hong -gt 0))
} catch { Write-Host "Không chạy được: $(if ("$_" -eq 'MAT_KET_NOI') { 'phần mềm đã bị tắt.' } else { $_ })"; Thoat 2 }
