# Mở phần mềm: cài lần đầu nếu cần, bật máy chủ nền, rồi mở giao diện bằng Edge.
# -ChiMayChu: chỉ bật máy chủ (MCP gọi)
param([switch]$ChiMayChu)
. "$PSScriptRoot\chung.ps1"
$Url = "http://127.0.0.1:17860"
$Cai = "_cai_dat"       # tên có dấu _ đứng đầu nên không hiện trong danh sách giọng

function Hoi-MayChu($duong = "/api/song", $kieu = "GET") {
    try {
        $q = [Net.HttpWebRequest]::Create("$Url$duong"); $q.Proxy = $null; $q.Timeout = 2000; $q.Method = $kieu
        if ($kieu -eq "POST") { $q.ContentLength = 0 }
        $p = $q.GetResponse()
        try { (New-Object IO.StreamReader($p.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd() | ConvertFrom-Json } finally { $p.Dispose() }
    } catch { }
}
function Da-Cai { if (-not (Co-Ubuntu)) { return $false }; & wsl.exe -d $D -u root --exec test -f /root/giong/.cai_2 | Out-Null; $LASTEXITCODE -eq 0 }
function Bat-MayChu {
    $i = New-Object Diagnostics.ProcessStartInfo "wsl.exe", "-d $D -u root --cd `"$Goc`" --exec bash he_thong/linux/may_chu.sh"
    $i.UseShellExecute = $false; $i.CreateNoWindow = $true
    [void][Diagnostics.Process]::Start($i)
}
function Mo-GiaoDien {
    $edge = @("${env:ProgramFiles(x86)}", $env:ProgramFiles) | ForEach-Object { "$_\Microsoft\Edge\Application\msedge.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($edge) { Start-Process $edge "--app=$Url/ --window-size=1180,820" } else { Start-Process $Url }
}

$s = Hoi-MayChu
if ($s -and $s.goc -ne $Goc) {      # máy chủ đang chạy từ một thư mục khác (bản chép cũ): đổi sang thư mục này
    if ($ChiMayChu) { exit }
    Hoi-MayChu "/api/tat" "POST" | Out-Null; Start-Sleep 2; $s = Hoi-MayChu
    if ($s) { Hoi-Hop "Bản phần mềm ở $($s.goc) đang tạo giọng. Hãy chờ xong hoặc tạm dừng rồi mở lại." | Out-Null; exit }
}
if ($s) { if (-not $ChiMayChu) { Mo-GiaoDien }; exit }
if ($ChiMayChu) { if (Da-Cai) { Bat-MayChu }; exit }

# ---------- Cửa sổ nhỏ trong lúc chờ ----------
$mot = $false; $khoaCuaSo = New-Object Threading.Mutex($true, "Local\GiongDocCuaSo", [ref]$mot)
if (-not $mot) { exit }
New-Item -ItemType Directory -Force $CacGiong | Out-Null
Add-Type -Name Dpi -Namespace Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[Win.Dpi]::SetProcessDPIAware() | Out-Null
[System.Windows.Forms.Application]::EnableVisualStyles()
$dv = [System.Drawing.Graphics]::FromHwnd([IntPtr]::Zero).DpiX / 96
function S($n) { [int]($n * $dv) }
$f = New-Object System.Windows.Forms.Form -Property @{ Text = "Voice2Voice Studio"; AutoScaleMode = "None"; FormBorderStyle = "FixedSingle"; MaximizeBox = $false; StartPosition = "CenterScreen"; BackColor = "White"; ClientSize = (New-Object System.Drawing.Size((S 480), (S 170))); Font = (New-Object System.Drawing.Font("Segoe UI", 11)) }
$l = New-Object System.Windows.Forms.Label -Property @{ Text = "Đang mở..." }; $l.SetBounds((S 24), (S 20), (S 432), (S 60)); $f.Controls.Add($l)
$p = New-Object System.Windows.Forms.ProgressBar -Property @{ Style = "Marquee" }; $p.SetBounds((S 24), (S 86), (S 432), (S 10)); $f.Controls.Add($p)
$b = New-Object System.Windows.Forms.Button -Property @{ Text = "Thử lại"; Visible = $false }; $b.SetBounds((S 336), (S 116), (S 120), (S 36)); $f.Controls.Add($b)
$script:buoc = "xem"; $script:luc = Get-Date; $script:daThu = $false
$b.Add_Click({ $b.Visible = $false; $p.Visible = $true; $l.Text = "Đang mở..."; $script:buoc = "xem" })
function Bao-Loi($chu) { $l.Text = $chu; $p.Visible = $false; $b.Visible = $true; $script:buoc = "loi" }
$gio = New-Object System.Windows.Forms.Timer -Property @{ Interval = 300 }
$gio.Add_Tick({
    $gio.Stop()
    try {
        switch ($script:buoc) {
            "xem" {
                if (Da-Cai) { Bat-MayChu; $script:luc = Get-Date; $script:buoc = "cho" }
                else { Ghi-TienDo $Cai "cai" "Đang chuẩn bị cài đặt..." "dang_chay"; Chay-Nen "cai" $Cai; $script:buoc = "cai" }
            }
            "cai" {
                $t = Doc-TienDo $Cai "cai"
                if ($t) { $l.Text = "$($t.chu)`nChỉ cần làm một lần. Có thể đóng cửa sổ này, máy vẫn cài tiếp." }
                if (-not (Dang-Chay)) { if (Da-Cai) { $script:buoc = "xem" } elseif ($t) { Bao-Loi $t.chu } }
                Start-Sleep -Milliseconds 700
            }
            "cho" {
                if (Hoi-MayChu) { Mo-GiaoDien; $f.Close(); return }
                if (((Get-Date) - $script:luc).TotalSeconds -gt 60) {
                    if (-not $script:daThu) {      # tự thử lại một lần: dừng máy chủ bị kẹt rồi mở lại
                        $script:daThu = $true; $l.Text = "Mở hơi lâu, đang tự thử lại..."
                        & wsl.exe -d $D -u root --exec pkill -f linux/may_chu.py | Out-Null; Start-Sleep 2; Bat-MayChu; $script:luc = Get-Date
                    } else { Bao-Loi "Chưa mở được. Hãy khởi động lại máy. Vẫn lỗi thì bấm đúp SUA_LOI.bat." }
                }
            }
        }
    } catch { Bao-Loi "Lỗi: $($_.Exception.Message)" }
    if (-not $f.IsDisposed) { $gio.Start() }
})
$f.Add_Shown({ $this.Activate(); $gio.Start() })
[void]$f.ShowDialog()
