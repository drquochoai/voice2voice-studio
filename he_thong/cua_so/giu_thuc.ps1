# Máy chủ gọi file này để Windows không tự ngủ khi còn bài đang đọc. Tự thoát khi máy chủ đóng đường ống (đọc xong, hoặc máy chủ bị tắt).
Add-Type -Name Nguon -Namespace Win -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
[Win.Nguon]::SetThreadExecutionState([uint32]"0x80000001") | Out-Null
while ([Console]::In.ReadLine() -ne $null) { }
