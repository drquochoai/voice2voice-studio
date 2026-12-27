# Bộ nhớ card và RAM theo Windows, trả về một dòng JSON (đơn vị byte)
$ErrorActionPreference = "SilentlyContinue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$o = Get-CimInstance Win32_OperatingSystem
$card = @(Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*" -Name HardwareInformation.qwMemorySize, DriverDesc | Sort-Object { [long]$_."HardwareInformation.qwMemorySize" } -Descending)[0]
# tên bộ đếm không bị dịch theo ngôn ngữ của Windows khi hỏi qua WMI
$dung = (Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory | Measure-Object DedicatedUsage -Maximum).Maximum
@{ card = "$($card.DriverDesc)"; card_tong = [long]$card."HardwareInformation.qwMemorySize"; card_dung = [long]$dung; ram_tong = [long]$o.TotalVisibleMemorySize * 1024; ram_trong = [long]$o.FreePhysicalMemory * 1024 } | ConvertTo-Json -Compress
