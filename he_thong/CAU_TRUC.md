# Cấu trúc (dành cho người sửa chương trình)

```
BAM_VAO_DAY.bat            mở cửa sổ chính
SUA_LOI.bat                tự kiểm tra, cài bù phần thiếu, ghi BAO_LOI.txt (sua_loi.ps1)
DANG_GITHUB.bat            đăng lên GitHub, tự tăng VERSION (dang_github.ps1)
DOC_PHU_DE.bat             đọc phụ đề hàng loạt bằng lệnh hoặc kéo thả (gọi he_thong/cua_so/doc_phu_de.ps1)
DA_XOA/                    giọng, file và bài đọc mà người dùng đã bỏ (sua_giong.py chuyển vào, không xóa hẳn)
DU_AN/<tên>/               dự án lồng tiếng: du_an.json, GOC/ (video gửi lên, tải về), LOI/ (lời chép và bản dịch), CLIP/ (từng video đã lồng tiếng), <tên>.mp4 và .srt (bản ghép)
KET_QUA/<giọng>/           VAN_BAN/<bài>/ (mp3, wav, srt), PHU_DE/<lô>/ (mp3, srt khớp giọng, WAV/)
MO_HINH/<tên>/             mô hình tiếng khác do người dùng tự tải (không đăng lên GitHub, không tự tải)
CAC_GIONG/<tên>/           mỗi giọng một thư mục, chép cả thư mục sang máy khác là làm tiếp được
  VIDEO/                   video và file âm thanh để train
  MODEL/                   giọng: mau.wav + mau.txt (câu mẫu), <mốc>/ (model), chon.txt (mốc đang dùng), tieng.json (chỉ có ở giọng không phải tiếng Việt)
  thong_tin.json           ghi chú và các tên cũ (API vẫn nhận tên cũ)
  NGHE_THU/                file nghe thử của từng mốc train
  PHONG_THU/               phòng thu: cau_hinh/<tên>.json, mac_dinh.txt (cấu hình dùng khi đọc), am_mau/ (âm mẫu và câu mẫu cắt ra), tu_chinh.json
  TIEN_DO/                 phần đang làm: nghe/ train/ doc/ nhat_ky.txt tien_do_*.json, xong (dấu đã xong)
he_thong/web/              giao diện: index.html, giao_dien.css, giao_dien.js, phu_de.js, phong_thu.js, cai_dat.js, ket_noi.js (máy dịch, kết nối AI, API), link.js (tạo giọng từ link), du_an.js (mục Lồng tiếng), sua_giong.js (hộp Sửa giọng) (HTML thuần, không thư viện)
he_thong/linux/            may_chu.py (máy chủ, không nạp torch), doi_doc.py (mở, chia việc, tắt các tiến trình đọc), bo_doc.py (một tiến trình đọc), tieng.py (ngôn ngữ của giọng, kiểm tra mô hình), phong_thu.py (đo và chỉnh âm), phu_de.py (đọc mọi loại file phụ đề), am_mau.py (lưu trữ và lệnh gọi của phòng thu), mcp_giong.py (MCP), api_openai.py (API chuẩn OpenAI), dich.py (dịch phụ đề), tai_link.py (lấy tiếng từ link), du_an.py (dự án lồng tiếng nhiều video), nghe_video.py (chép lời video, tiến trình riêng), sua_giong.py (sửa, xóa, tạo bản mới của giọng), viec.sh (điều phối cài/train),
                           cai_dat.sh, nghe.py, nghe_gpu.py (Whisper trên card), phep_nhanh.py (các phép phụ gộp lại trên card), chia.py, train.sh, luu_tung_phan.py, doc.py (file nghe thử), chay.py (bản vá)
he_thong/cua_so/           khoi_dong.ps1 (mở phần mềm), goi_nen.ps1 + chay_nen.ps1 (train/cài chạy ẩn), doc_phu_de.ps1, hoi_tat.ps1 (hỏi khi đóng cửa sổ mà còn việc), bo_nho.ps1 (đo RAM, bộ nhớ card), giu_thuc.ps1 (không cho máy ngủ khi đang đọc), ket_noi_ai.ps1, tu_mo.ps1 (bật, tắt tự mở máy chủ cùng Windows cho API), chung.ps1
```
Phần mềm nặng nằm trong Ubuntu (WSL2) tại `/root/giong`, dùng chung cho mọi giọng.

## Cách chạy
BAT -> `khoi_dong.ps1` -> máy chủ trong WSL (`127.0.0.1:17860`, chỉ máy này gọi được) -> giao diện mở bằng Edge.
Máy chủ không có torch (khoảng 130 MB). Có bài mới mở tiến trình `bo_doc.py`; gỡ model = tắt tiến trình đó, nên bộ nhớ được trả hết. Khi train cũng tắt.
- Gỡ sau `nghi` phút không đọc (0, 5, 15, 30, hoặc giữ đến khi đóng cửa sổ), xem lớp `Canh` trong `may_chu.py`.
- Trang web giữ đường nối `/api/cua_so`. Đứt hết các đường nối: không có việc thì khoảng 30 giây sau máy chủ tự thoát, còn việc thì `hoi_tat.ps1` hỏi. Lệnh và MCP không cần cửa sổ, xong việc máy chủ cũng tự thoát.
- Dừng giữa chừng: bài mang trạng thái `dung`, `/api/lam_tiep` đọc tiếp. Mất điện: bài còn `cho`/`dang_doc` tự chạy lại.
- Nhiều bản song song (`/api/nhanh`): thử thêm từng bản, chỉ giữ nếu nhanh hơn ít nhất 15%; không thử khi chạy pin hoặc thiếu bộ nhớ. Trên Radeon 8060S, 2 bản không nhanh hơn 1 bản.
- Thư viện nghe (faster-whisper) luôn ở tiến trình riêng.
Giao diện và MCP là hai cách gọi cùng một máy chủ. MCP (stdio) chạy bằng `/root/giong/mcp.sh`, file này được viết lại mỗi lần máy chủ mở, tự bật máy chủ nếu chưa chạy.
Công cụ MCP: `list_voices`, `create_speech`, `dub_video`, `dub_project`, `dub_project_status`, `read_subtitles`, `subtitle_status`, `check_job`, `redo_sentence`.
Mọi âm thanh trong giao diện đi qua một thẻ `<audio>` ở thanh dưới cùng: gọi `phatLe` hoặc `nutNghe`, đừng tạo `Audio` riêng.

Menu: 1 Tạo giọng (`giong`), 2 Phòng thu (`phong`), 3 Kiểm tra (`doc`, `phude`), 4 Lồng tiếng (`long`), Cài đặt (`caidat`, mục con trong `CDM`). Chuyển mục bằng `sang(mục, mục con)`.
Trang web có CSP chặt: không viết script hay style trong HTML, không gọi ra ngoài. Màu đặt bằng mã thì dùng `e.style`, không dùng thuộc tính `style`, vì CSP chặn.
`/api/trang_thai` giữ danh sách giọng trong bộ nhớ 12 giây (1,5 giây khi đang train hay tải); mọi lệnh không phải GET làm nó đọc lại ngay.

Nhật ký máy chủ: `/root/giong/may_chu.txt`. Câu đã đọc: `/root/giong/nho_cau` (tối đa 2 GB, xóa được).
Tăng tốc khi đọc nằm trong `bo_doc.py` (`_tang_toc`, `_sang_16bit`): sửa xong phải thử cả câu ngắn lẫn câu dài trên 200 ký tự.

## Đăng lên GitHub
Luôn đăng bằng `DANG_GITHUB.bat`, không `git push` bằng tay: mỗi lần đăng là một phiên bản 1, 2, 3... Số mới = thẻ `vN` lớn nhất trên GitHub + 1.
`DANG_GITHUB.bat -LoiNhan "Có gì mới"` để ghi nội dung; `-ChiKiem` để chỉ kiểm tra. Không có gì đổi thì không đăng. Đứt mạng giữa chừng thì chạy lại, số không nhảy.
`.gitignore` chặn tất cả rồi mới cho từng mục: thêm file ở thư mục gốc thì phải thêm vào đó. Không cần build; file zip tải về là `git archive`.

## Cài đặt
`Kiem-May` (chung.ps1) báo trước thứ chắc chắn làm hỏng việc cài. `cai_dat.sh` thử 3 lần, từ lần 2 tự sửa apt và venv hỏng. `.cai_xong` chỉ được ghi sau khi nạp thử mọi thư viện.

## Phòng thu
Một cấu hình là `{"model": {...}, "am": {...}}`; giá trị gốc và khoảng cho phép nằm ở `GOC`, `KHOANG` trong `phong_thu.py`. Mọi cấu hình đi qua `chuan()`.
Thứ tự: model đọc ở tốc độ tự nhiên -> co giãn tốc độ -> chỉnh âm từng câu (`chinh`) -> ghép -> vang và tần số lấy mẫu cho cả bài (`ca_bai`). Mỗi tầng có bản nhớ riêng, đổi `am` hoặc tốc độ thì không phải đọc lại.
- Câu mẫu (`model.mau`) quyết định nhiều nhất đến độ giống. Trống = `MODEL/mau.wav`.
- Tốc độ phải co giãn sau model: bảo model đọc chậm thì nó chỉ thêm khoảng lặng ở cuối câu.
- Chép lời âm mẫu phải chạy ở tiến trình riêng: thư viện nghe nằm chung tiến trình với thư viện GPU thì làm sập máy chủ.
- `khac_giong` chạy một luồng (nhiều luồng chậm hơn 8 lần).
- Nghe thử và tự chỉnh chen vào giữa các lượt của bài đang đọc (`doc_gap`).
- MCP: tham số `preset` của `create_speech`, `dub_video`; `list_voices` trả về tên các cấu hình. Xuất giọng thì cấu hình đi kèm.

## Ngôn ngữ
Không có `MODEL/tieng.json` là tiếng Việt, mô hình ở `/root/giong/model_goc`. Tiếng khác: `{"ma": "zh", "mo_hinh": "ZipVoice"}`, mô hình ở `MO_HINH/<mo_hinh>` (`model.pt`, `model.json`, `tokens.txt`). Chỉ nhận mô hình cùng họ ZipVoice, không nhận bản distill. Tên thư mục đặt gì cũng được. Người dùng đưa file qua mục Cài đặt: `PUT /api/mo_hinh/<file>` chép vào `MO_HINH/.dang_nhan`, `POST /api/mo_hinh` lấy hai file nhỏ nếu thiếu, kiểm rồi chuyển sang `MO_HINH/Trung - Anh`.
Bộ tách chữ nhận ra từ `tokens.txt` (`tieng.la_emilia`): bản Trung/Anh dùng `EmiliaTokenizer`, train phải qua `prepare_tokens`. Câu mẫu phải cùng ngôn ngữ với bài đọc: câu mẫu tiếng Anh đọc chữ Trung thì quá nhanh và mất chữ.

## Lồng tiếng nhiều video (`du_an.py`)
Mỗi giây `_nhip` xem từng video đã có gì rồi giao việc kế tiếp: tải -> nghe -> dịch -> (chờ duyệt) -> đọc (bài `loai: "video"` có `du_an`) -> ghép. Không lưu "đang ở bước nào", nên tắt lúc nào cũng làm tiếp được.
- `xong` của một video là mã băm của giọng, cấu hình, lời và file gốc; khác đi thì chỉ đọc lại video đó. `da_ghep` cũng vậy cho bản ghép.
- Ghép: các video cùng khuôn hình thì chép nguyên hình, khác thì mã hóa từng phần theo cỡ của phần dài nhất và giữ lại ở `W/tam/du_an` để lần sau ghép nhanh. Tiếng nối ở dạng chưa nén rồi nén một lần; đừng nối AAC bằng concat, tiếng sẽ lệch dần.
- `nghe_video.py` phải có câu mồi (`MOI`) để Whisper chép có dấu câu, và `sot` để nghe lại chỗ bị bỏ sót.
- Muốn thử: `W=/root/thu CONG=17999` với một bản sao của `he_thong`, không dùng chung với bản đang chạy.

## Phụ đề
Mỗi file là một bài `loai: "phu_de"` trong `TIEN_DO/doc`. `phu_de.gom` nối các dòng của cùng một câu rồi mới đọc. `_khop_gio` đặt từng đoạn đúng giờ, dùng chung với lồng tiếng video.
- Hàng đợi ưu tiên: bài dán chữ và video chen trước, phụ đề đang đọc tự nhường rồi đọc tiếp.
- `dau` = mã của nội dung + cài đặt. Gửi lại file có cùng `dau` qua lệnh hoặc MCP: đã xong thì bỏ qua, dở thì đọc tiếp.
- Lỗi thì tự thử lại một lần. Đang tạo giọng thì phụ đề đứng chờ.
- Lệnh mở máy chủ bằng `Start-Process`, không dùng `Mo-An`: nếu không, máy chủ giữ đường ra chữ và chương trình gọi lệnh bị treo.

## Dịch phụ đề
`dich.py`. Cài đặt ở `/root/giong/dich.json` (chỉ root đọc được, khóa không bao giờ trả về giao diện). Đổi sang nơi khác thì khóa cũ bị xóa.
- Bài cần dịch có `phien_dich: {nguon, dich, xong}`; `May.xep` dịch ở luồng riêng rồi mới đưa vào hàng đọc. Chữ gốc giữ ở `doan[i].goc`. `v["dich"]` là chuyện khác: file ra của lồng tiếng video.
- Claude, Codex, Gemini CLI chạy bên Windows, mọi công cụ bị tắt, đứng trong thư mục rỗng, chữ đi qua stdin: nội dung phụ đề là chữ của người lạ.
- Kiểu “đúng giờ” thì mỗi câu kèm số ký tự đọc kịp, để bản dịch không dài quá.

## Lấy tiếng từ link
`tai_link.py` dùng yt-dlp trong `/root/giong/yt`, cài khi dùng lần đầu, tự cập nhật sau 7 ngày hoặc khi tải lỗi. Cố ý không khóa phiên bản: YouTube đổi luôn. Chỉ nhận link của các trang trong `TRANG`, để link lạ không trỏ được vào mạng nội bộ. Việc dở ở `TIEN_DO/link.json`.

## API chuẩn OpenAI
`api_openai.py`: `/v1/audio/speech`, `/v1/audio/voices`, `/v1/audio/config`, `/v1/models`. Thêm tùy chọn cho `/v1/audio/speech` thì khai vào `TUY_CHON`, 61s-short-studio tự vẽ ô chọn theo đó. Chưa đặt khóa: chương trình trên máy gọi được, trang web thì không. Đã đặt khóa: ai gọi cũng phải có khóa, trang web và Docker có khóa thì gọi được. Khóa chỉ mở `/v1`, không mở `/api`.
`input` có dòng giờ kiểu SRT/VTT thì đi đường `_srt`: dùng chung `_tach_doan` và `_khop_gio` với tab Phụ đề, thêm `giu_moc`. Chỉ nối khung khi khung trước không kết thúc bằng dấu câu (kể cả dấu phẩy), vì hình của bên gọi chạy theo mốc; câu đã nối mà đọc xong sớm thì đọc chậm lại, tối đa 0,85 lần. Mặc định trả wav vì mp3 chèn lặng ở đầu. Bên gọi ngắt thì dừng đọc.

## Mức train
Người dùng chọn số bước (1000, 1500, 3000) và số phút giọng rõ (30, 60, 120), lưu ở `TIEN_DO/train/thong_so.json`, khóa lại khi đã có `train.tsv`. Mặc định 1500 bước, 60 phút.
Đo trên giọng thật với 25 câu không dùng để train, mỗi câu 2 lần đọc (độ khác so với tiếng thật, nhỏ là giống): chưa train 13,3; 1000 bước 12,1; 1500: 11,9; 2000: 11,8; 2500: 11,8; 3000: 11,7. Sai số khoảng 0,3.
Bản 1000 và 3000 khác nhau 6,3, bằng hai lần đọc của cùng bản 3000 (6,2). Chưa đo ảnh hưởng của số phút ghi âm.
124 phút video thật cho 74 phút giọng rõ (60%).

## Tốc độ tạo giọng
Đo trên Radeon 8060S cắm sạc. Card dùng chung RAM nên chỗ nghẽn là tốc độ đọc RAM, không phải sức tính: gộp lô to hơn không nhanh hơn.
- **Nghe và chép lời:** faster-whisper chỉ biết card NVIDIA. `nghe_gpu.py` thay phần tính bằng PyTorch, đọc thẳng `model.bin` đã tải. Lời chép khác bản CPU 0,36% số chữ. Gộp 8 đoạn là nhanh nhất. Bộ nhớ đệm phải dài thêm theo nấc: mỗi bước một cỡ thì PyTorch giữ mọi khối cũ tới khi hết bộ nhớ, và trên WSL card đứng hẳn chứ không báo lỗi. Bản turbo nhanh gấp ba nhưng khác 2,8% số chữ nên không dùng.
- **`nghe.py`** chạy gối các khâu, đủ số phút thì dừng. Card lỗi thì tự chuyển sang CPU. `faster_whisper` phải được nạp trước `torch`, ngược lại thì mở Whisper bằng CPU là sập.
- **Train:** `phep_nhanh.py` gộp hàm kích hoạt, bỏ ngẫu nhiên, Balancer, Whiten, BiasNorm thành một lần đọc ghi. Cùng công thức; `mo()` tự so thử, máy nào không dịch được thì chạy cách thường. Đừng sửa tại chỗ (`x -= ...`) lên `saved_tensors`.
- **Lưu trạng thái** chạy ngầm từ bản sao trong RAM. Mất điện lúc đang ghi thì tiếp từ trạng thái trước đó. Tiến trình nạp dữ liệu sinh ra đúng lúc đang ghi sẽ cầm theo file đang mở, khiến ổ Windows báo không có file; `buong_file()` lo việc này, đừng bỏ.

## Lưu từng phần
| Bước | Đơn vị lưu | Mất nhiều nhất khi mất điện |
|---|---|---|
| Nghe video | khúc 5 phút (`TIEN_DO/nghe/khuc`) | một khúc |
| Train | 100 bước (`TIEN_DO/train/exp/checkpoint-*.pt`), xuất giọng mỗi 500 bước | 100 bước, hoặc 200 nếu đúng lúc đang ghi |
| Đọc văn bản | từng câu (`nho_cau`), bài ghi ở `TIEN_DO/doc/<mã>.json` | một lượt, tối đa 6 câu |
| Nghe âm mẫu | `trang_thai` trong `PHONG_THU/am_mau/<mã>.json` | lần chép lời đang chạy, tự làm lại |
| Tự chỉnh | `PHONG_THU/tu_chinh.json`, câu đã đọc ở `nho_cau` | bước đang làm, tự làm tiếp |

Mọi file quan trọng được ghi ra file tạm rồi đổi tên, nên không có file hỏng nửa chừng.
Dữ liệu train được chốt một lần (`TIEN_DO/train/train.tsv`); file thêm sau đó không ảnh hưởng. Muốn train với file khác thì tạo giọng mới.
SAVE, MOC và mặc định khi không có `thong_so.json` nằm trong `linux/train.sh`. Phiên bản thư viện bị khóa trong `linux/phien_ban.txt`. Trước khi train, `train.sh` mở thử mô hình gốc kiểu chỉ nhận số liệu (`weights_only`): ViZipvoice mở kiểu cho chạy mã, mà mô hình tiếng khác là file người dùng tải trên mạng. Có nội dung lạ thì thoát mã 4.
