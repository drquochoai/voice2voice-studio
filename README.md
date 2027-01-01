<p align="center">
<picture><source media="(prefers-color-scheme: dark)" srcset="hinh/logo-toi.svg"><img src="hinh/logo-sang.svg" alt="Voice2Voice Studio" width="420"></picture>
</p>
<p align="center"><b>Giọng nói của bạn – AI của bạn – Máy tính của bạn.</b><br>
<i>Your Voice. Your AI. Your Computer.</i><br>
AI Voice Cloning · Text-to-Speech · Video Dubbing</p>

Đưa cho máy vài file ghi âm giọng bạn. Máy học giọng đó, rồi đọc bất cứ thứ gì bạn muốn bằng **giọng của chính bạn**: bài viết, phụ đề phim, lời thuyết minh video. Mọi thứ chạy ngay trên máy tính của bạn, không gửi giọng đi đâu, không tốn phí hằng tháng.

*Clone your own voice on your own Windows PC, then use it to read text, subtitles and video voice-overs in Vietnamese. Runs locally after the first download.*

![Màn hình đọc văn bản](hinh/man-hinh.png)

## Cài đặt

1. Vào trang **[tải về](../../releases/latest)**, tải file `voice2voice-studio-v….zip`.
2. Bấm chuột phải vào file, chọn **Extract All**, chọn ổ còn trống nhiều (ví dụ ổ D).
3. Mở thư mục vừa giải nén, bấm đúp **`BAM_VAO_DAY.bat`**.

Máy tự cài hết phần còn lại. Trong lúc đó:

- Hiện "Windows protected your PC": bấm **More info**, rồi **Run anyway**.
- Windows hỏi quyền: bấm **Yes**.
- Máy có thể xin khởi động lại một lần. Đăng nhập lại là tự cài tiếp.
- Lần đầu tải khoảng **15 GB**, chỉ một lần. Mất mạng hay mất điện thì mở lại, phần đã tải được dùng lại.

### Máy cần gì?

| | |
|---|---|
| Windows | 10 (bản 2004 trở lên) hoặc 11, chip Intel hoặc AMD |
| Ổ C còn trống | khoảng 30 GB |
| Để **đọc** | máy nào cũng được, nhưng không có card đồ họa phù hợp thì chậm |
| Để **tạo giọng mới** | card NVIDIA, hoặc AMD Radeon 8060S / 8050S / 8040S |

Phần mềm được làm và thử trên máy AMD Radeon 8060S. Máy dùng card NVIDIA có sẵn đường cài riêng nhưng **chưa được thử trên máy thật**; nếu bạn dùng, xin báo kết quả ở mục [Issues](../../issues).

## Tạo giọng của bạn

**Nhanh nhất, từ link:** cắm sạc, vào mục **Tạo giọng**, bấm **Tạo giọng từ link YouTube**, dán link kênh hoặc các video của bạn. Máy liệt kê video, chọn sẵn vừa đủ, tải phần tiếng rồi tự tạo giọng. Nhận cả TikTok, Facebook, Vimeo, SoundCloud.

**Từ file có sẵn:**

1. Cắm sạc. Vào mục **Tạo giọng**, bấm **Tạo giọng từ file**, đặt tên.
2. Kéo file ghi âm, video hoặc cả thư mục vào. Loại file nào cũng được (mp3, m4a, wav, wma, mp4, mkv…). Chỉ dùng file có **một người nói, không nhạc nền**.
3. Bấm **Bắt đầu tạo giọng** rồi để máy tự chạy, mức nên dùng mất khoảng một giờ trên máy Radeon 8060S cắm sạc.
4. Xong thì nghe thử từng bản, bấm **Dùng bản này** ở bản giống nhất.

**Bao nhiêu là đủ?** Khoảng **1 giờ 40 phút ghi âm**, vì chỉ chừng 60% là giọng rõ dùng được. Thanh báo trên màn hình cho biết đã đủ chưa.

**Chọn mức nào?** Cứ để **Vừa**. Chúng tôi đo trên một giọng thật: mức Nhanh (1000 bước) đã đạt khoảng 3/4 mức cải thiện của mức Kỹ (3000 bước), mức Vừa (1500 bước) đạt khoảng 4/5. Tai rất khó nhận ra khác biệt.

**Sửa giọng đã tạo:** trong thẻ của giọng, bấm **Sửa** để đổi tên, ghi chú, số bước train, thêm hoặc bỏ file, tạo bản mới từ cùng file ghi âm, hoặc xóa giọng. Giọng đã xóa nằm trong thư mục `DA_XOA`, kéo về `CAC_GIONG` là dùng lại được.

## Dùng hằng ngày

Menu đi theo thứ tự công việc: **1 Tạo giọng**, **2 Phòng thu**, **3 Kiểm tra** (tab Đọc và tab Phụ đề), **4 Lồng tiếng**, rồi **Cài đặt**.

- **Đọc:** dán chữ, bấm **Đọc**. Câu nào chưa ưng thì đọc lại hoặc sửa riêng câu đó.
- **Phụ đề:** kéo vào một file, hàng trăm file hoặc cả thư mục `.srt .vtt .ass .ssa .sub .sbv .lrc .smi .ttml .dfxp`. Âm thanh khớp đúng giờ của phim. Cắm sạc rồi để máy chạy qua đêm.
- **Phụ đề tiếng nước ngoài:** thả thẳng vào, máy dịch sang tiếng của giọng rồi mới đọc. Chọn máy dịch một lần trong **Cài đặt**, mục **Dịch phụ đề**: Claude Code, Codex, Gemini CLI, hoặc khóa API của DeepSeek, OpenAI, Gemini. Chỉ chữ của phụ đề được gửi đi, giọng thì không.
- **Lồng tiếng nhiều video:** kéo nhiều video vào hoặc dán link, máy nghe chép, dịch, đọc bằng giọng của bạn rồi ghép tất cả thành một video. Sửa được từng câu, đổi thứ tự, hoặc để riêng từng video. Chỉ dùng video của bạn hoặc được phép dùng lại.
- **Phòng thu:** chỉnh cho giống giọng thật hơn, nghe so sánh từng bản.
- **Kết nối AI:** để Claude Code, Codex hoặc ứng dụng AI khác tự lồng tiếng video cho bạn.

Mọi âm thanh đều bật, tắt ở thanh dưới cùng. Kết quả nằm trong `KET_QUA\<tên giọng>`, mỗi bài một thư mục.

### Không chiếm máy của bạn

- Mở phần mềm lên **chưa nạp gì**. Bấm Đọc mới nạp mô hình, đọc xong 5 phút thì tự gỡ (đổi được trong **Cài đặt**: gỡ ngay, 5, 15, 30 phút, hoặc giữ đến khi đóng cửa sổ).
- Cần bộ nhớ gấp: bấm **Giải phóng mô hình ngay**.
- Đóng cửa sổ khi không có việc: khoảng 30 giây sau mọi thứ tự tắt. Đang đọc dở thì máy hỏi **Chạy cho xong rồi tắt** hay **Dừng và tắt ngay, lần sau tiếp tục**.
- Phụ đề dài cả trăm giờ cũng được: máy cất từng phần đã đọc. Ngắt vì lý do gì thì lần sau cũng đọc tiếp từ chỗ dở, không đọc lại từ đầu.
- Mỗi lần chỉ chạy một mô hình. Việc dài trên 10 phút có nút **Thử chạy nhanh hơn**: máy thử chạy nhiều bản cùng lúc, chỉ giữ nếu thật sự nhanh hơn, xong việc thì trả hết bộ nhớ.

Hướng dẫn đầy đủ: mở file **`HUONG_DAN.html`** trong thư mục phần mềm.

### Chạy tự động

```bat
DOC_PHU_DE.bat "D:\Phu de" -Giong "Tên giọng" -Ra "D:\Am thanh"
```

Chạy lại thì file đã đọc được bỏ qua. Mã trả về: `0` xong hết, `1` có file lỗi, `2` không chạy được.

### Cho ứng dụng AI (MCP)

Bấm nút trong **Cài đặt**, mục **Kết nối AI**, hoặc tự thêm:

```json
{
  "mcpServers": {
    "voice2voice": {
      "command": "wsl.exe",
      "args": ["-d", "Ubuntu-24.04", "-u", "root", "--exec", "bash", "/root/giong/mcp.sh"]
    }
  }
}
```

### Cho phần mềm khác (API chuẩn OpenAI)

Phần mềm nào dùng được giọng đọc của OpenAI thì dùng được giọng của bạn, chỉ cần đổi địa chỉ:

```python
from openai import OpenAI
client = OpenAI(base_url="http://127.0.0.1:17860/v1", api_key="khong-can")
client.audio.speech.create(model="tts-1", voice="Tên giọng", input="Xin chào").write_to_file("xin-chao.mp3")
```

**Gửi phụ đề SRT:** đưa cả nội dung file SRT (hoặc VTT) vào `input`. Máy đọc khớp từng mốc giờ, trả về một file dài bằng mốc cuối của phụ đề, mặc định là WAV. Câu dài hơn chỗ trống thì đọc nhanh lên, tối đa 1,3 lần. Có thể gửi thêm:

- `max_speed`: mức đọc nhanh tối đa, từ 1 đến 2.
- `merge_cues: false`: đọc rời từng khung. Mặc định, khung bị cắt ngang giữa câu (không có dấu câu ở cuối) được đọc liền với khung sau cho tự nhiên, nên khung sau có thể vào sớm hơn mốc.

Trả lời có kèm `X-Audio-Duration` (số giây) và `X-Late-Cues` (số câu vào trễ hơn 0,3 giây). [61s-short-studio](https://github.com/drquochoai/61s-short-studio) tự tìm ra API này, tự lấy danh sách giọng, cấu hình Phòng thu và các tùy chọn để người dùng chọn.

Có `/v1/audio/speech` (mp3, wav, opus, aac, flac, pcm), `/v1/audio/voices`, `/v1/audio/config`, `/v1/models`. `/v1/audio/config` cho phần mềm khác biết API cần gì: các giọng, cấu hình của từng giọng, và mỗi tùy chọn có những mức nào. Chỉ máy này gọi được. Khóa API và lựa chọn để API luôn chạy nằm trong **Cài đặt**, mục **API**.

## Tiếng khác

Phần mềm làm cho **tiếng Việt** và chỉ tải mô hình tiếng Việt. Muốn làm giọng **tiếng Trung hoặc tiếng Anh** thì vào mục **Cài đặt**, phần **Ngôn ngữ**: bấm **Tải mô hình** (một file, khoảng 0,5 GB), rồi kéo file đó vào phần mềm. Phần mềm tự tạo thư mục, tự lấy hai file nhỏ đi kèm và tự kiểm tra. Sau đó chọn ngôn ngữ lúc tạo giọng. Các mô hình khác, kể cả ZipVoice của tiếng khác, chưa dùng được. Phần này mới thử ngắn, chưa được người bản ngữ nghe đánh giá. Đọc kỹ giấy phép của mô hình bạn tải: ZipVoice học từ dữ liệu chỉ cho dùng phi thương mại.

## Bị lỗi?

**Bấm đúp `SUA_LOI.bat`.** Máy tự kiểm tra Windows, Ubuntu, phần đã cài, rồi tự cài bù phần thiếu. Giọng và bài đã đọc không bị đụng tới.

| Hiện tượng | Cách xử lý |
|---|---|
| Bấm đúp mà báo chưa giải nén | Bấm chuột phải vào file zip, chọn **Extract All** |
| Báo máy đang tắt ảo hóa | Vào BIOS bật **Virtualization** (Intel VT-x hoặc AMD SVM). Người bán máy có thể làm giúp |
| Báo ổ đĩa không đủ | Dọn ổ C cho trống khoảng 30 GB |
| Đang cài thì đứt mạng | Bấm **Thử lại**. Máy tải tiếp, không tải lại từ đầu |
| Laptop đọc chậm hẳn | Cắm sạc. Chạy pin thì card đồ họa chậm khoảng 4 lần |
| Mất điện khi đang đọc | Mở lại phần mềm, máy đọc tiếp từ chỗ dở |
| Máy ì, thiếu bộ nhớ | Vào **Cài đặt**, bấm **Giải phóng mô hình ngay** |
| Mất điện khi đang tạo giọng | Đăng nhập Windows là máy tự làm tiếp |

Vẫn chưa được thì gửi file `BAO_LOI.txt` (do `SUA_LOI.bat` tạo ra) ở mục [Issues](../../issues).

## Lên bản mới

Tải zip mới, giải nén rồi chép đè lên thư mục cũ. Đừng xóa `CAC_GIONG` (giọng) và `KET_QUA` (bài đã đọc). Nhớ tắt phần mềm trước khi chép (mục **Cài đặt**, nút **Tắt phần mềm**). Phiên bản đánh số 1, 2, 3…, số lớn hơn là mới hơn.

## Dùng cho đúng

Chỉ tạo giọng của **chính bạn hoặc người đã đồng ý**. Khi đăng, nên ghi rõ "giọng đọc AI". Nghe lại kỹ tên thuốc, liều lượng và con số trước khi dùng.

## Giấy phép

Mã của phần mềm này: [MIT](LICENSE-MIT) hoặc [Apache-2.0](LICENSE-APACHE), tùy bạn chọn. Các phần sau không nằm trong kho mà được tải về lúc cài, theo giấy phép riêng của từng nơi: [ViZipVoice](https://github.com/iamdinhthuan/ViZipvoice), [mô hình tiếng Việt](https://huggingface.co/contextboxai/ViZipvoice), [Vocos](https://huggingface.co/charactr/vocos-mel-24khz), [Whisper large-v3](https://huggingface.co/Systran/faster-whisper-large-v3).

Nhà phát triển: **Dr. Tran Quoc Hoai**. Người sửa mã đọc [he_thong/CAU_TRUC.md](he_thong/CAU_TRUC.md).
