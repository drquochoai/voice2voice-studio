# Thêm MCP "voice2voice" vào một ứng dụng AI: ket_noi_ai.ps1 -App claude|codex
param([ValidateSet("claude", "codex")][string]$App)
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ten = @{ claude = "Claude Code"; codex = "Codex" }[$App]
$env:PATH = [Environment]::GetEnvironmentVariable("PATH", "Machine") + ";" + [Environment]::GetEnvironmentVariable("PATH", "User")
$lenh = Get-Command "$App.cmd", "$App.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $lenh) { "Không thấy $ten trên máy này."; exit 1 }
$goi = @("wsl.exe", "-d", "Ubuntu-24.04", "-u", "root", "--exec", "bash", "/root/giong/mcp.sh")
Set-Location $env:USERPROFILE
$ErrorActionPreference = "SilentlyContinue"
if ($App -eq "claude") {
    foreach ($x in "giong-doc", "voice2voice") { & $lenh.Source mcp remove --scope user $x *> $null }      # giong-doc: tên cũ
    $r = & $lenh.Source mcp add --scope user voice2voice '--' @goi 2>&1
} else {
    foreach ($x in "giong-doc", "voice2voice") { & $lenh.Source mcp remove $x *> $null }
    $r = & $lenh.Source mcp add voice2voice '--' @goi 2>&1
}
if ($LASTEXITCODE -ne 0) { "$r"; exit 1 }
"Đã kết nối với $ten. Hãy mở lại $ten để dùng."
