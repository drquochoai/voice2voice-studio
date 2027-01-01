# Máy chủ gọi file này khi người dùng đóng cửa sổ mà việc còn dở. Không trả lời thì sau 30 giây tự chọn "Chạy cho xong rồi tắt".
. "$PSScriptRoot\chung.ps1"
$Url = "http://127.0.0.1:17860"
function Goi($duong, $than) {
    try {
        $q = [Net.HttpWebRequest]::Create("$Url$duong"); $q.Proxy = $null; $q.Timeout = 3000
        $q.Headers.Add("Sec-Fetch-Site", "none")      # để máy chủ không tưởng là AI gọi
        if ($than) { $b = [Text.Encoding]::UTF8.GetBytes($than); $q.Method = "POST"; $q.ContentType = "application/json"; $q.ContentLength = $b.Length; $s = $q.GetRequestStream(); $s.Write($b, 0, $b.Length); $s.Dispose() }
        $p = $q.GetResponse(); try { (New-Object IO.StreamReader($p.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd() | ConvertFrom-Json } finally { $p.Dispose() }
    } catch { }
}
$t = Goi "/api/trang_thai"
if (-not $t -or -not ($t.so_bai -or $t.du_an)) { exit }
$p = [Math]::Ceiling($t.con_lai / 60)
$gio = if ($p -lt 60) { "$p phút" } else { "$([Math]::Floor($p / 60)) giờ $($p % 60) phút" }
Add-Type -Name Dpi -Namespace Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[Win.Dpi]::SetProcessDPIAware() | Out-Null
[System.Windows.Forms.Application]::EnableVisualStyles()
$dv = [System.Drawing.Graphics]::FromHwnd([IntPtr]::Zero).DpiX / 96
function S($n) { [int]($n * $dv) }
$f = New-Object System.Windows.Forms.Form -Property @{ Text = "Voice2Voice Studio"; AutoScaleMode = "None"; FormBorderStyle = "FixedSingle"; MaximizeBox = $false; MinimizeBox = $false; TopMost = $true; StartPosition = "CenterScreen"; BackColor = "White"; ClientSize = (New-Object System.Drawing.Size((S 500), (S 250))); Font = (New-Object System.Drawing.Font("Segoe UI", 11)) }
$l = New-Object System.Windows.Forms.Label -Property @{ Text = $(if ($t.du_an) { "Máy đang lồng tiếng dở." } else { "Máy đang đọc dở, còn $($t.so_bai) bài, khoảng $gio nữa mới xong." }) + "`nBạn muốn làm gì?" }; $l.SetBounds((S 24), (S 18), (S 452), (S 58)); $f.Controls.Add($l)
$script:chon = "xong"
$a = New-Object System.Windows.Forms.Button -Property @{ Text = "Chạy cho xong rồi tắt"; BackColor = [System.Drawing.Color]::FromArgb(10, 117, 112); ForeColor = "White"; FlatStyle = "Flat" }; $a.SetBounds((S 24), (S 84), (S 452), (S 46)); $f.Controls.Add($a)
$b = New-Object System.Windows.Forms.Button -Property @{ Text = "Dừng và tắt ngay, lần sau tiếp tục" }; $b.SetBounds((S 24), (S 140), (S 452), (S 46)); $f.Controls.Add($b)
$d = New-Object System.Windows.Forms.Label -Property @{ ForeColor = "DimGray"; Font = (New-Object System.Drawing.Font("Segoe UI", 9.5)) }; $d.SetBounds((S 24), (S 198), (S 452), (S 44)); $f.Controls.Add($d)
$a.Add_Click({ $f.Close() }); $b.Add_Click({ $script:chon = "ngay"; $f.Close() })
$het = (Get-Date).AddSeconds(30)
$g = New-Object System.Windows.Forms.Timer -Property @{ Interval = 500 }
$g.Add_Tick({
    $con = [Math]::Ceiling(($het - (Get-Date)).TotalSeconds)
    $d.Text = "Không chọn thì sau $([Math]::Max(0, $con)) giây máy tự chạy cho xong rồi tắt. Phần đã đọc luôn được giữ."
    if ($con -le 0) { $f.Close(); return }
    $n = Goi "/api/song"
    if (-not $n -or $n.cua_so) { $script:chon = ""; $f.Close() }      # người dùng mở lại phần mềm, hoặc máy chủ đã tắt
})
$f.Add_Shown({ $this.Activate(); $a.Focus(); $g.Start() })
[void]$f.ShowDialog(); $g.Stop()
if ($script:chon) { Goi "/api/tat" "{""cach"":""$($script:chon)""}" | Out-Null }
