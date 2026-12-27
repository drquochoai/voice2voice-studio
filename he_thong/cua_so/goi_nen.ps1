# Máy chủ (Linux) gọi file này để bắt đầu một việc chạy ẩn trên Windows, không phụ thuộc vào máy chủ
param([string]$Viec, [string]$Giong)
. "$PSScriptRoot\chung.ps1"
Chay-Nen $Viec $Giong
