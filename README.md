# TMP Studio Colab

> Bản Colab của TMP Studio Colab: chức năng giống hệt bản gốc, chỉ khác **bước nhận dạng giọng nói chạy trên GPU Google Colab** (mặc định T4, model large-v3-turbo) thay cho GPU trên máy. Dịch, lồng tiếng, Studio, OCR, ghép video vẫn chạy local như cũ.
>
> Cài đặt phần Colab một lần bằng `tmp_studio/colab/Cai-dat-Colab.cmd` (cần WSL2 + tài khoản Google, xem `tmp_studio/colab/Huong-dan-Colab.md`). Trong cấu hình, `asr.backend: colab` (mặc định) hoặc `local` để dùng faster-whisper trên máy, `asr.colab_gpu: T4 | L4 | A100`.

Dán link Douyin / Bilibili / Xiaohongshu / Weibo... → tool tự **tải video → nhận dạng tiếng Trung (ghép với sub gốc in trên video) → dịch sang tiếng Việt có ngữ cảnh → lồng tiếng giọng nam/nữ khớp timeline → xóa hẳn sub gốc, burn phụ đề kiểu TikTok → xuất video nhiều khung + ảnh bìa + tiêu đề/caption/hashtag**. Có giao diện web để sửa từng câu, nghe thử và xuất lại.

```
link ─► download ─► audio ─► separate ─► hardsub ─► asr ──────► translate ──────► tts ─────────► render ─► output/
        yt-dlp      ffmpeg   UVR/MDX     OCR dò    whisper     phân tích ngữ    chọn giọng      ffmpeg     .mp4 .srt
        (+lệnh                (tùy chọn)  vùng sub  + ghép OCR  cảnh + xưng hô   nam/nữ, VieNeu  che sub,   .txt (caption)
         ngoài)                                     theo sub    → Claude/...     + căn giờ       ducking
```

Mỗi bước lưu kết quả vào `workspace/<job>/`, nên chạy lại sẽ bỏ qua bước đã xong và chỉ làm lại phần thay đổi.

**TMP Studio Colab miễn phí.** Thấy hữu ích thì [mời tác giả ly cà phê](#mời-tác-giả-cà-phê). Việc ủng hộ hoàn toàn tự nguyện, không ảnh hưởng đến quyền sử dụng.

## Điểm nổi bật

- **Dựng ngay trong Studio, không phá file gốc:** cắt đoạn bằng cách kéo trên sóng âm, tự cắt khoảng lặng, xuất một đoạn thành clip riêng, chữ và ảnh trên video kéo thả trực tiếp, 10 bộ màu và nạp được file LUT `.cube`, mờ dần, mở đầu và kết thúc. Timeline có vạch chuyển cảnh, kéo chọn tự hít vào đầu câu và điểm chuyển cảnh. Tất cả chỉ mã hóa một lần nên không giảm chất lượng.
- **Khung hình đi theo nhân vật:** đổi video ngang sang 9:16 mà không mất người nói. Dò khuôn mặt và điểm chuyển cảnh rồi đi khung như người quay phim: đứng yên khi nhân vật còn ở giữa, chỉ lia khi nhân vật rời đi hẳn. Thấy ngay phần giữ lại trên video khi xem trước, kéo khung để tự đặt cho từng cảnh. Chạy trên máy, không cần mạng và GPU.
- **Gợi ý đoạn hay để cắt clip:** tìm các đoạn đáng làm clip ngắn dựa trên độ to của giọng, mật độ lời, nhịp chuyển cảnh và câu mở đầu, luôn cắt đúng ranh giới câu, và nói rõ vì sao chọn đoạn đó. Đây là tính toán trên số đo, không phải AI hiểu nội dung, nên vẫn cần nghe lại.
- **Kiểm định thành phẩm:** đo trên chính file đã xuất: màn hình đen, đứng hình, đoạn câm, độ to (LUFS), vỡ tiếng, hình và tiếng lệch độ dài, phụ đề che mặt, còn sót chữ Trung. Mỗi lỗi có mốc thời gian để bấm tới xem. Tự chạy sau mỗi lần dựng.
- **Xuất theo nền tảng và gói đăng bài:** chọn TikTok, Reels, Shorts, YouTube, Bảng tin. Nền tảng cùng khung dùng chung một lần dựng. Một nút gom video, ảnh bìa, phụ đề, tiêu đề, mô tả, hashtag vào một thư mục. Trên trình phát có thể bật vùng dễ bị nút của ứng dụng che (ước lượng, các nguồn cho số khác nhau).
- **Làm sạch giọng tự thu:** lọc tiếng ù, giảm ồn, hạ nền ở khoảng nghỉ, cân âm lượng, giữ đúng nhịp với hình.
- **Như một phần mềm riêng:** cửa sổ riêng có biểu tượng, không thanh địa chỉ, không cửa sổ dòng lệnh; đóng cửa sổ là tự tắt, còn video đang xử lý thì làm xong mới tắt.
- **Ghép video:** nhiều video và ảnh thành một, khác khung hình vẫn ghép được, có chuyển cảnh, cắt đầu cuối từng đoạn.
- **Trình dựng tự do kiểu CapCut:** nhiều track hình và tiếng, keyframe, chuyển cảnh, hiệu ứng, chỉnh màu, chữ chuyển động, giao diện tiếng Việt. Từ Studio bấm một nút là mở video đã xóa sub và lồng tiếng, phụ đề nằm trên track riêng sửa được; dựng xong gửi về TMP Studio Colab để kiểm định và đóng gói đăng. Dựa trên [FreeCut](https://github.com/walterlow/freecut) (giấy phép MIT).
- **Sửa ảnh:** trình sửa ảnh đầy đủ (lớp, chữ, hiệu ứng, cắt, tẩy) nhúng sẵn, giao diện tiếng Việt, mở thẳng khung hình đã xóa sub, lưu làm ảnh bìa hoặc sticker. Dựa trên [miniPaint](https://github.com/viliusle/miniPaint) (giấy phép MIT).
- **Lồng tiếng từng câu:** thu giọng của bạn bằng micro hoặc tải file âm thanh cho đúng câu đó, đọc thử bản đang sửa, dịch lại một câu.
- **Studio như phần mềm dựng phim:**
  - **timeline nhiều track** (sóng âm gốc, sóng âm giọng lồng, khối phụ đề): kéo để dời câu, kéo mép để đổi thời lượng, Ctrl + lăn chuột để phóng to
  - **xem trước tức thì**: phụ đề, sub đã xóa và giọng lồng hiện ngay trên video gốc, không cần dựng lại; kéo phụ đề để đổi vị trí
  - **so sánh trước/sau** bằng thanh kéo trên cùng khung hình
  - sửa từng câu, tách/gộp câu, tìm và thay thế, hoàn tác (Ctrl+Z), phím tắt, bảng lệnh nhanh (Ctrl+K)
  - nút **Cập nhật video** chỉ làm lại đúng phần đã đổi
- **Xóa hẳn sub Trung, không làm mờ:** quét mặt nạ nét chữ cho từng câu rồi vá hình, chỉ đụng vào đúng nét chữ và viền chữ; khung không có sub giữ nguyên. Video 2:19 mất khoảng 40 giây trên CPU. Vẫn có chế độ làm mờ và dải tối.
- **Đọc sub gốc bằng OCR:** tự dò dải phụ đề, **ngắt câu theo đúng sub gốc** (mỗi câu thường là một lượt lời), và đưa chữ trên màn hình cho bước dịch để sửa lỗi nhận dạng tên riêng, con số.
- **Dịch có ngữ cảnh:** LLM đọc cả video trước để thống nhất **xưng hô** (anh/em/tôi/mình...) và tên riêng Hán-Việt; cùng lượt đó viết sẵn **tiêu đề, mô tả, hashtag**.
- **Mỗi người một giọng:** tự nghe ra video có mấy người nói, câu nào của ai, và cho mỗi người một giọng cố định. Câu nhận dạng gộp lời 2 người được tách đôi ngay chỗ đổi người. Trong Studio đặt tên, đổi giọng từng người, sửa người nói từng câu; mỗi người một màu trên timeline. Video một người đóng nhiều vai vẫn dùng một giọng.
- **Dịch offline:** không cần API key, không cần mạng khi dịch, cài bằng một nút trong Cài đặt. Nhanh, nhưng chưa bằng AI lớn (xem bảng bên dưới). Tên riêng còn để pinyin (`Li Shimin`) được đối chiếu với câu gốc rồi đổi về Hán-Việt (`Lý Thế Dân`); thương hiệu quen thuộc như Xiaomi, Huawei giữ nguyên.
- **Giọng lồng:** tự chọn nam/nữ theo cao độ giọng gốc. **Từ điển phát âm** sửa cách đọc mà không đổi phụ đề (`TikTok` → `Tíc Tốc`). Chế độ `clone` bắt chước âm sắc người nói gốc (thử nghiệm).
- **Phụ đề 6 kiểu** có xem trước: `classic`, `cinema` (viền mỏng, bóng mềm như phụ đề phim), `box`, `tiktok` (nhấn từng âm tiết), `karaoke`, `pop` (chữ hoa, phóng to theo lời). Đổi được font (chỉ liệt kê font có đủ dấu tiếng Việt), cỡ, màu, viền, vị trí.
- **Ảnh bìa tự động:** chấm điểm khung hình (nét, đủ sáng, có người), xóa sub gốc, đặt tiêu đề lớn, 3 kiểu, 3 khung.
- **Kiểm tra trước khi đăng:** chấm điểm và chỉ đúng câu có vấn đề (chưa dịch, sót chữ Hán, đọc quá nhanh, chưa lồng tiếng, video chưa cập nhật, thiếu ảnh bìa...).
- **Công thức:** lưu bộ tùy chọn theo kênh để dùng lại; có sẵn TikTok dọc, Review sôi động, Phim ngắn, YouTube ngang, Chỉ phụ đề.
- **Dễ dùng cho người không biết kỹ thuật:** kéo thả file video, dán API key ngay trong Cài đặt và bấm Dịch thử, chưa có key thì tự dùng dịch offline nếu đã cài, không thì Google miễn phí, lỗi báo bằng tiếng Việt kèm cách xử lý, tiến độ tải model lần đầu, GPU tự nhận.
- **Âm thanh & hình:** tự hạ tiếng nền khi có lời, nhạc nền riêng (tự bỏ đoạn mở đầu quá nhỏ), chuẩn hóa -14 LUFS; lật, zoom, chỉnh màu, logo, watermark, tăng tốc.

## Cài đặt (Windows)

Giải nén file zip, rồi bấm đúp file **`Cai dat TMP Studio Colab.cmd`**. Cần mạng Internet, lần đầu mất khoảng 5 đến 15 phút.

Bộ cài tự tìm Python 3.11 đến 3.13 (chưa có thì cài Python 3.13 qua `winget`), môi trường cũ bị hỏng thì tự tạo lại, tạo `.venv`, cài thư viện, kiểm tra ffmpeg (chưa có thì cài qua `winget`), tạo `config.yaml`, chạy `doctor`, đặt biểu tượng **TMP Studio Colab** lên màn hình nền rồi mở phần mềm. Lỗi mạng giữa chừng thì chạy lại, phần đã tải không phải tải lại. Thư mục cài có dấu tiếng Việt hay dấu nháy đều được. Tạo lại biểu tượng bất cứ lúc nào bằng `.\tmp-studio-colab-cli.cmd shortcut`.

Bộ cài dừng sớm, báo đúng một câu dễ hiểu, khi gặp lỗi hay gặp: bấm đúp ngay trong cửa sổ xem file zip (chưa giải nén), đặt trong Program Files (không ghi được), ổ còn dưới 4 GB, Windows 32-bit. Thư mục nằm trong OneDrive thì nhắc chuyển ra ngoài. Bản phát hành có `constraints.txt`: thư viện được cài đúng phiên bản đã chạy qua bộ test; không cài được thì tự thử lại với phiên bản mới nhất.

**Cập nhật bản mới:** giải nén đè lên đúng thư mục cũ rồi bấm đúp `Cai dat TMP Studio Colab.cmd` lần nữa. Video, cấu hình, key, giọng đã thu được giữ nguyên. Lần mở đầu sau khi cập nhật, Trang chủ hiện **Có gì mới**.

Để dịch hay nhất, vào **Cài đặt → Kết nối AI**, chọn nhà cung cấp, dán API key, bấm **Dịch thử** (người mới thì làm ngay ở bước 1 của hướng dẫn lần đầu):

| Nhà cung cấp | Ghi chú |
|---|---|
| Claude | Dịch tự nhiên nhất, hiểu ngữ cảnh |
| Gemini | Có gói miễn phí |
| DeepSeek | Rẻ, giỏi tiếng Trung |
| Dịch offline | Không cần key, không cần mạng khi dịch: bấm **Cài dịch offline**, tool tự cài Ollama (khoảng 3,3 GB, chạy nền cùng Windows) và model Hy-MT2 của Tencent (1,1 GB, Apache-2.0). 89 câu mất khoảng 15 giây, cần 1,3 GB VRAM. Dịch từng câu nên **chưa có xưng hô theo ngữ cảnh**, tên món và tiếng lóng có thể sai (tên người và địa danh còn để pinyin được tự đổi về Hán-Việt), bản dịch dài hơn nên giọng đọc nhanh hơn, không gợi ý tiêu đề và hashtag. Nên đọc lại trong Studio |
| Ollama | Tự chọn model AI chạy trên máy (đi qua luồng dịch có ngữ cảnh) |
| Google dịch | Miễn phí, không cần key. Là đường dự phòng khi chưa kết nối AI: dịch sát chữ, không có xưng hô theo ngữ cảnh, và bị Google chặn tạm khi dùng nhiều |

Key lưu ở `keys.json` trên máy (không commit, chỉ gửi tới chính nhà cung cấp đó). Dùng `setx ANTHROPIC_API_KEY ...` cũng được và được ưu tiên.

Lần đầu chạy, tool tải model nhận dạng (`large-v3-turbo` khoảng 1,6 GB), VieNeu-TTS (khoảng 1 GB) và model nhận diện người nói (28 MB) về `~/.cache/huggingface`, có hiện tiến độ. Model OCR (~15MB) có sẵn trong gói `rapidocr`.

Tùy chọn **tách nhạc nền** để lồng tiếng sạch mà vẫn giữ BGM: `.\.venv\Scripts\pip install "audio-separator[gpu]"`. Gói này nặng vì kéo theo PyTorch. Nếu không cài, tool vẫn giữ tiếng gốc nhỏ và tự hạ nó xuống khi có lời lồng.

## TMP Studio Colab (giao diện)

Bấm đúp biểu tượng **TMP Studio Colab** hoặc file **`TMP-Studio-Colab.cmd`**: phần mềm mở thành cửa sổ riêng (dùng Edge hoặc Chrome có sẵn trên máy, hồ sơ riêng, không đụng tới trình duyệt của bạn). Đóng cửa sổ thì khoảng 3 phút sau phần mềm tự tắt; còn video đang xử lý, hoặc còn tab trình duyệt đang mở TMP Studio Colab, thì chưa tắt. Nhật ký nằm ở `workspace/studio.log`.

Muốn xem nhật ký trên dòng lệnh, hoặc dùng trình duyệt thường: `.\tmp-studio-colab-cli.cmd ui` rồi mở http://127.0.0.1:8766.

| Trang | Làm gì |
|---|---|
| **Trang chủ** | Ba việc thường làm, video đang chạy, video vừa làm, máy đã sẵn sàng chưa |
| **Dịch video** | Dán link, đoạn chia sẻ, hoặc kéo thả file video. Chọn công thức (có thể lưu công thức riêng) rồi bấm Bắt đầu. Hàng đợi hiện từng bước, % tiến độ, nhật ký, nút Hủy. Có chuông báo khi xong |
| **Thư viện** | Video đã dịch và video đã ghép, dung lượng từng món, xóa nhiều món một lần, dọn file tạm an toàn |
| **Studio** | Trái: danh sách câu. Giữa: trình phát (Xem trước / Thành phẩm / So sánh). Phải: thuộc tính (Phụ đề, Giọng, Hình ảnh, Âm thanh, Đăng bài, Kiểm tra). Dưới: timeline. Đổi tùy chọn là tự lưu cho video đó; bấm **Cập nhật video** để làm lại đúng phần đã đổi |
| **Trình dựng** | Dựng tự do nhiều track như CapCut, mở từ Studio hoặc từ thanh bên |
| **Ghép video** | Sắp thứ tự, cắt đầu cuối từng đoạn, chọn khung hình và chuyển cảnh. Bản ghép có thể đưa tiếp vào dịch và lồng tiếng |
| **Thumbnail** | Thiết kế ảnh bìa cho video vừa làm: mẫu sẵn, chữ lớn, AI gợi ý chữ |
| **Sửa ảnh** | Trình sửa ảnh nhiều lớp. Mở từ tệp, từ khung hình video (đã xóa sub), từ ảnh bìa; lưu làm ảnh bìa, vào thư viện ảnh hoặc tải về |
| **Cài đặt** | Kết nối AI dịch, khóa tạo ảnh AI, tình trạng máy, tùy chọn mặc định cho video mới |
| **Giới thiệu** | Thông tin ứng dụng, mời tác giả cà phê |

Trong Studio, tab **Dựng** gom các công cụ dựng. Kéo trên sóng âm ở timeline để chọn đoạn, bấm **Cắt đoạn** hoặc phím `Delete`; phím `I` và `O` đặt điểm đầu, điểm cuối tại kim phát; bấm đúp đoạn đã cắt để khôi phục. Di chuột vào một câu để thấy các nút đọc thử, dịch lại, thu giọng.

Trong tab **Hình**, chọn khung 9:16 hoặc 1:1 rồi cách đưa hình vào khung là **Theo mặt**: ở chế độ Xem trước sẽ thấy khung sáng là phần được giữ lại; kéo khung để đặt tay cho cảnh đang xem, bấm đúp để trả cảnh đó về cho máy. Tab **Đăng** để chọn nền tảng và tạo gói đăng bài, tab **Kiểm tra** để xem kết quả kiểm định, phím `[` và `]` để nhảy giữa các điểm chuyển cảnh.

Bấm `?` trong Studio để xem phím tắt, `Ctrl+K` ở mọi trang để mở bảng lệnh nhanh.

Cài đặt ở trang này được lưu vào `config.yaml` (bản cũ lưu ở `config.yaml.bak`). Tùy chọn riêng của từng video lưu trong `workspace/<job>/options.json`.

## Trang chủ

Mở TMP Studio Colab là vào **Trang chủ**:

- **Bạn muốn làm gì:** 3 việc thường làm (dịch và lồng tiếng video, thumbnail, dựng tự do như CapCut). Bấm là vào thẳng.
- **Đang chạy:** video đang dịch, đang dựng, kèm tiến độ.
- **Gần đây:** video vừa làm ở một chỗ (video dịch, video ghép), lọc theo loại, bấm là mở lại.
- **Máy đã sẵn sàng chưa:** FFmpeg, card đồ họa, mô hình AI trên máy, AI dịch, AI vẽ ảnh, giọng của tôi, trình dựng, ổ đĩa còn trống. Mục nào thiếu có nút sửa ngay. Trạng thái key vẽ ảnh lấy từ lần vẽ thật gần nhất: key Gemini gói miễn phí có key nhưng không vẽ được ảnh nào, TMP Studio Colab nói rõ điều đó thay vì báo "sẵn sàng".

Video xong hay lỗi trong lúc bạn đang ở cửa sổ khác thì Windows hiện thông báo ở góc màn hình, bấm vào là mở đúng video (lần bấm đầu tiên trong TMP Studio Colab sẽ hỏi cho phép thông báo).

Có key Gemini mà AI dịch đang chọn (Claude, OpenAI...) chưa có key thì TMP Studio Colab tự dịch bằng Gemini, không phải dịch offline.

### Hướng dẫn lần đầu

Người mới mở TMP Studio Colab (chưa có video, câu chuyện nào) thì hướng dẫn 3 bước tự bật; ai cũng mở lại được bằng nút **Hướng dẫn 3 bước** ở Trang chủ hoặc `Ctrl+K`:

1. **Kết nối AI miễn phí:** nút mở trang lấy key Gemini, chỉ cách bấm, một ô dán key. TMP Studio Colab dịch thử một câu bằng chính key đó; đúng thì mới lưu và từ đó dịch bằng Gemini (trừ khi đang dùng Claude, DeepSeek có key), sai thì không lưu gì và nói lý do.
2. **Chuẩn bị máy:** **Tải trước** mô hình AI còn thiếu (nhận giọng, giọng đọc VieNeu, nhận diện người nói) qua hàng đợi chung, có tiến độ, hủy được, để video đầu tiên chạy ngay. Thu **Giọng của tôi**. Cho biết có card NVIDIA không.
3. **Làm video đầu tiên:** một việc duy nhất — dịch và lồng tiếng một video: dán link vào ô, bấm Bắt đầu.

Nút **Tải trước** cũng có ở mục Mô hình AI trên máy của Trang chủ.

## Thư viện

Mọi thứ đã làm ở một chỗ: video dịch, video ghép. Lọc theo loại, tìm không cần gõ dấu, xếp theo mới nhất, cũ nhất, nặng nhất, tên. Mỗi mục ghi dung lượng (thư mục làm việc cộng video đã xuất) và có menu mở, xem, làm thumbnail, mở thư mục, xóa.

- **Chọn nhiều** rồi xóa một lần. Mặc định giữ video, phụ đề, ảnh bìa đã xuất trong thư mục output; muốn giải phóng hết thì đánh dấu **Xóa luôn video đã xuất**. Mục đang chạy không xóa được.
- **Dung lượng:** thanh màu cho biết ổ đĩa đang dùng cho video dịch, kể chuyện, quy trình, video đã xuất, mô hình AI.
- **Dọn dẹp** chỉ xóa thứ TMP Studio Colab tự tạo lại được, không mất video nào:
  - bản xuất thêm còn sót trong thư mục làm việc (bản cũ quên xóa sau khi đã chép sang output; chỉ xóa khi output có bản cùng cỡ);
  - bản nền cho Trình dựng (mở lại sẽ tự dựng; dự án đã mở trong Trình dựng giữ bản riêng);
  - ảnh khung hình xem trước, giọng nghe thử, file dựng dở.
  
  Video, câu chuyện đang chạy hoặc đang đóng gói thì bỏ qua. Trên máy thử, một video 2 phút 19 giây có 583 MB thư mục làm việc, dọn được khoảng 300 MB.

## Bản quyền (kích hoạt miễn phí — tác giả tự giữ khoá ký)

Bản phát hành cần kích hoạt; key miễn phí, do tác giả ký bằng khoá riêng giữ trên máy mình (không còn nằm trên VPS). Hạn 365 ngày, 2 máy cho mỗi tài khoản Telegram.

- **Tác giả tạo cặp khoá mới (chỉ làm một lần, trên chính máy tác giả):** chạy `tmp-studio-colab-cli.cmd keygen generate`. Khoá RIÊNG chỉ lưu ở `%LOCALAPPDATA%\TMP-Studio-Colab\license_private.key` — ngoài repo, ngoài gói phát hành, không bao giờ commit lên git; mất file này là mất khả năng ký key mới. Khoá CÔNG KHAI ghi vào `tmp_studio/license_pubkey.txt` (được commit), `tmp_studio release` nhúng nó vào bản phát hành.
- **Tác giả ký key cho một máy:** chạy `tmp-studio-colab-cli.cmd keygen sign --fingerprint <mã máy 32 ký tự hex> --customer <tên khách> --days 365`, chép key trả về gửi cho khách. Xem khoá công khai hiện tại: `tmp-studio-colab-cli.cmd keygen public`.
- **CẢNH BÁO:** tạo cặp khoá mới làm khoá công khai trong bản phát hành đổi, nên mọi key cũ do cặp khoá trước cấp sẽ KHÔNG còn chạy nữa và phải cấp lại bằng khoá mới.
- **Đổi tên từ iContent sang TMP-Studio (11/2026, bản gốc):** tên hiển thị, gói Python (`tmp_studio`), lệnh (`tmp-studio.cmd`, `python -m tmp_studio`) và thư mục dữ liệu (`%LOCALAPPDATA%\TMP-Studio`) đều đổi theo. Key kích hoạt cũ và kích hoạt cũ ở `%LOCALAPPDATA%\iContent` **KHÔNG** dùng được nữa.
- **Tách thành TMP Studio Colab (11/2026):** fork từ TMP-Studio, mọi thứ đổi theo tên mới: app kiểm `app: "TMP-Studio-Colab"`, thư mục dữ liệu `%LOCALAPPDATA%\TMP-Studio-Colab`, cổng mặc định 8766, launcher `TMP-Studio-Colab.cmd` / `tmp-studio-colab-cli.cmd`. Key của bản TMP-Studio **KHÔNG** dùng được cho bản Colab: tác giả ký key mới cho mã máy của mình bằng `tmp-studio-colab-cli.cmd keygen sign` (khoá riêng giữ nguyên, chỉ khác tên app trong key).
- **Khách:** lần mở đầu thấy màn **Kích hoạt** có **MÃ MÁY** (32 ký tự). Bấm **Nhận key qua Telegram** là mở bot với link `t.me/key_TMPColab_bot?start=tmp-studio-colab_<mã máy>` (bot gửi key ngay), dán vào ô (dán cả tin nhắn của bot cũng được). Gia hạn: **Cài đặt › Bản quyền**; còn 14 ngày thì Trang chủ nhắc.
- **Kiểm key** (`tmp_studio/license.py`, offline): key `<payload>.<chữ ký>` ký Ed25519 bằng khoá riêng của tác giả; app chỉ có khoá công khai. Phải đúng `app: "TMP-Studio-Colab"`, đúng mã máy, còn hạn. Mã máy = sha256(MachineGuid của Windows | id ngẫu nhiên của lần cài)[:32]. Key và id lần cài nằm ở `%LOCALAPPDATA%\TMP-Studio-Colab`, nên cập nhật bản mới, cài lại vào thư mục khác trên cùng máy không phải xin key lại; chép sang máy khác thì không chạy.
- **Khoá ở máy chủ:** chưa kích hoạt thì mọi API chức năng trả 403 (chỉ còn `/api/license`, `/api/about`), kể cả từ Trình dựng; `tmp_studio run`, `tmp_studio download` cũng dừng và in mã máy. Hết hạn trong lúc đang mở thì lần bấm kế tiếp chuyển sang màn Gia hạn. Dòng lệnh: `.\tmp-studio-colab-cli.cmd license` xem mã máy, `.\tmp-studio-colab-cli.cmd license <key>` kích hoạt.
- **Ai bị khoá:** chỉ bản đóng gói bằng `tmp_studio release` (gói có `tmp_studio/_build_info.py` nhúng khoá công khai, `ENFORCE = True`; sửa cấu hình, biến môi trường không tắt được). Chạy từ mã nguồn như máy tác giả thì không khoá. Thử khoá trên máy mình: đặt `TMP_STUDIO_COLAB_LICENSE_ENFORCE=1` và `TMP_STUDIO_COLAB_LICENSE_PUBKEY=<khoá công khai>`.

## Phát hành bản mới (cho tác giả)

```
.\tmp-studio-colab-cli.cmd release            (bản khoá bản quyền, cần tmp_studio\license_pubkey.txt)
.\tmp-studio-colab-cli.cmd release --free     (bản không khoá)
```

ra `dist\TMP-Studio-Colab-<phiên bản>.zip` (khoảng 95 MB) và file `.sha256`. Gói gồm mã nguồn, giao diện, Trình dựng đã build, bộ cài, `HUONG DAN.txt` cho người dùng, và `constraints.txt` (đúng phiên bản thư viện của máy đóng gói). Không bao giờ có `keys.json`, `config.yaml`, thư mục làm việc, output, giọng đã thu. Trước khi nén, lệnh dò lại toàn bộ: file nào chứa đúng một key đang có trên máy, hay mã của TMP Studio Colab có chuỗi giống API key, là dừng. File `.cmd`, `.ps1` luôn được ghi xuống dòng kiểu Windows. Nhớ tăng `__version__` trong `tmp_studio/__init__.py` và thêm dòng vào `CHANGES` trong `tmp_studio/about.py` (người dùng thấy ở **Có gì mới**).

## Thumbnail

**Thumbnail** (thanh bên trái): thiết kế ảnh thumbnail cho video vừa làm trong Studio.

- **Nền:** 8 khung hình đẹp nhất của video (nét, đủ sáng, có người, đã xóa sub gốc), hoặc kéo thanh để lấy khung bất kỳ, hoặc ảnh từ máy. Kéo trên ảnh để dời, lăn chuột để phóng to; chỉnh sáng, tương phản, màu, làm mờ, tối viền, tối phía dưới.
- **6 mẫu** xem trước ngay trên ảnh của video: Vàng nổi bật, Hai màu, Nhãn đỏ, Hộp đen, Tối giản, Gây chú ý. Bấm là áp, sửa tiếp được.
- **Lớp:** chữ (phông Be Vietnam Pro đủ dấu và phông của máy, viền, bóng, chuyển màu, hộp nền, xoay), mũi tên, vòng tròn, khung, emoji, logo. Kéo để dời, ô vuông ở góc để phóng to, chấm tròn phía trên để xoay. Ctrl+Z hoàn tác, Ctrl+D nhân đôi, Ctrl+S lưu.
- **AI gợi ý chữ:** AI đọc lời trong video, gợi ý 6 câu ngắn gây tò mò kèm nhãn phụ, bấm là dùng.
- **Khung 16:9, 9:16, 1:1**, có xem thử ở cỡ hiện trên điện thoại và vùng bị nút, mô tả của nền tảng che.
- **Lưu thumbnail:** JPEG dưới 2 MB, đặt cạnh video cùng tên (và làm ảnh bìa của video Studio). Bản thiết kế được lưu kèm, mở lại sửa tiếp được.

Trang Sửa ảnh cũ (miniPaint) vẫn dùng để thiết kế lớp ảnh phủ trong video, mở từ Studio.

## Giọng của tôi

Thu giọng của bạn để VieNeu lồng tiếng video bằng chính giọng đó: bấm nút micro cạnh ô chọn giọng trong Studio, nút **Thu giọng** ở Trang chủ, hoặc trong bước chuẩn bị máy của hướng dẫn lần đầu. Bấm **Thu âm** rồi đọc to đoạn gợi ý 10 đến 20 giây ở chỗ yên tĩnh, hoặc **Tải file ghi âm** (mp3, m4a, wav, cả video). TMP Studio Colab tự lấy 8 giây có tiếng nói rõ nhất, cắt ở chỗ lặng, chỉnh âm lượng, rồi báo nếu mẫu ngắn, ồn hoặc rè. Giọng đó hiện trong nhóm **Giọng của tôi** ở mọi ô chọn giọng VieNeu. Mẫu nằm trong `assets\voices` (không đưa lên git). Chỉ dùng giọng của chính mình, hoặc của người đã đồng ý.

Đo trên máy này: VieNeu đọc một đoạn hai câu tiếng Việt bằng giọng nhại trong 7 đến 14 giây (lần đầu với mỗi mẫu lâu hơn). Độ giống với mẫu đo bằng mô hình nhận diện người nói (1 là giống hệt): khoảng 0,85 với mẫu giọng nữ tiếng Việt, khoảng 0,7 với mẫu người thật nói tiếng Trung có nhạc nền; các giọng có sẵn của VieNeu chỉ được 0,02 đến 0,58 so với cùng mẫu. Nhận dạng lời lại bằng Whisper đúng khoảng 85% số từ, ngang các giọng có sẵn.

## Trình dựng tự do

Mở từ mục **Trình dựng** trên thanh bên, hoặc nút **Trình dựng** ở Studio để dựng tiếp một video đã làm. Trình dựng chạy ở cửa sổ riêng, ngay trên máy, không tải video lên đâu.

1. **Lần đầu** trình dựng hỏi một thư mục để lưu dự án: tạo một thư mục mới (ví dụ `D:\TMP Studio Colab Editor`) rồi bấm Cho phép. Trình duyệt không cho chọn thư mục hệ thống hay `AppData`. Dự án và tư liệu nằm trong thư mục đó dưới dạng file thường. Đóng hẳn rồi mở lại, trình dựng có thể hỏi lại quyền: bấm **Kết nối lại**.
2. **Video mở ra** đã xóa sub, đã cắt, đổi khung và lồng tiếng theo đúng những gì đã chỉnh trong Studio, vì TMP Studio Colab dựng một bản không ghi phụ đề (`editor_base.mp4`). Phụ đề tiếng Việt nằm trên một track riêng, đúng cỡ chữ và vị trí đã chọn. Phần hình và tiếng này đã được ghép sẵn, nên muốn sửa giọng lồng từng câu thì sửa bên Studio rồi mở lại và chọn tạo dự án mới.
3. **Dựng xong** bấm **Xuất**, rồi **Gửi về TMP Studio Colab**. File nằm trong thư mục `output` với đuôi `_dung`, hiện ở Studio tab **Đăng**, phần **Bản từ trình dựng**, kiểm định được, và gói đăng bài tự kèm bản mới nhất (`video_da_dung`).

Cần Edge hoặc Chrome đời mới và card đồ họa dùng được WebGPU; trang Trình dựng tự kiểm tra và báo trước nếu máy không đủ. Các tính năng AI có sẵn trong trình dựng (chép lời, giọng đọc, tạo nhạc) tải model riêng từ Hugging Face khi bấm dùng, không ảnh hưởng tới phần dựng. Phông chữ lấy từ Google Fonts khi có mạng, không có mạng thì dùng phông của máy.

Bản đã build của trình dựng nằm sẵn ở `tmp_studio/web/editor`, không cần build lại khi dùng.

## Dòng lệnh

```powershell
.\tmp-studio-colab-cli.cmd run https://www.bilibili.com/video/BV1jcxX6CEyK
.\tmp-studio-colab-cli.cmd run "7.43 复制打开抖音，看看【...】 https://v.douyin.com/xxxx/"   # dán nguyên đoạn chia sẻ
.\tmp-studio-colab-cli.cmd run D:\clip.mp4 --style tiktok --aspect 9:16                    # file có sẵn
.\tmp-studio-colab-cli.cmd run -f links.txt --encoder h264_nvenc                            # nhiều link, mỗi dòng 1 link
```

| Tùy chọn | Ý nghĩa |
|---|---|
| `--style tiktok` | kiểu phụ đề: `classic`, `box`, `tiktok`, `karaoke` |
| `--voice-mode per_line` | `auto` (mặc định): chọn nam/nữ theo giọng gốc. `per_line`: từng câu. `fixed`: một giọng. `clone`: bắt chước giọng gốc |
| `--vieneu-voice "Thiện Minh"` | một giọng cố định. Danh sách: `.\tmp-studio-colab-cli.cmd voices` |
| `--ref-audio mau.wav` | VieNeu clone giọng từ file mẫu 3–8 giây |
| `--tts edge --voice vi-VN-NamMinhNeural` | dùng edge-tts (online; Microsoft giới hạn tần suất) |
| `--no-dub` | chỉ làm phụ đề tiếng Việt, giữ tiếng gốc |
| `--hardsub-box 0.05,0.635,0.9,0.06` | che sub gốc ở vùng x,y,rộng,cao (tỉ lệ 0–1) thay vì tự dò |
| `--no-hardsub` | không dò và không che sub gốc |
| `--watermark "@kenh"`, `--music nhac.mp3` | chữ mờ góc video; nhạc nền thêm vào |
| `--aspect 9:16`, `--flip`, `--speed 1.1` | đổi khung (nền mờ), lật ngang, tăng tốc |
| `--encoder h264_nvenc` | render bằng GPU NVIDIA |
| `--asr-model large-v3` | nhận dạng kỹ hơn một chút, model nặng gấp đôi (3 GB) |
| `--provider openai --model deepseek-chat` | dịch bằng DeepSeek (khai báo `base_url`, `api_key_env` trong config) |
| `--from tts` | chạy lại từ một bước: `download, audio, separate, hardsub, asr, translate, tts, render` |

Tùy chọn truyền trên dòng lệnh được lưu vào `options.json` của video đó, nên lần chạy sau (kể cả từ Studio) vẫn giữ.

## Sửa tay ngoài Studio

Trong `workspace/<job>/`:

| File | Sửa gì | Sau đó chạy |
|---|---|---|
| `subs.vi.srt` | câu dịch, thời gian (Subtitle Edit / Aegisub) | `run workspace\<job>`: tool tự nhận file sửa và chỉ đọc lại câu đã đổi |
| `segments.json` → `text` | câu tiếng Trung nhận dạng sai | `run workspace\<job> --from translate` |
| `segments.json` → `voice` | giọng riêng cho từng câu | `run workspace\<job>` |
| `options.json` / `config.yaml` → `edit.*` | sub, logo, khung hình... | `run workspace\<job> --from render` |

Sản phẩm phụ để kéo vào CapCut hoặc Premiere chỉnh tiếp:
- `dub.wav`: chỉ giọng lồng
- `bgm.wav`: nhạc nền, nếu đã tách
- `final.srt`
- `context.json`: tóm tắt, xưng hô, thuật ngữ

## Cách hoạt động

**Sub gốc (OCR).**
1. Lấy 16 khung hình rải đều video, OCR rồi gom các dòng chữ Hán theo vị trí dọc.
2. Dải phụ đề là dải xuất hiện ở nhiều khung và có chữ thay đổi giữa các khung. Tên kênh hay watermark đứng yên thì bị loại.
3. Sau đó ffmpeg cắt sẵn dải đó ở 4 khung/giây. OCR chỉ chạy khi chữ sáng trong dải thay đổi, nên một video 2 phút mất khoảng 20 giây.
4. Mỗi lần sub đổi được tính là một câu. Từng từ của Whisper được gán vào câu sub đang hiện, rồi ranh giới được dời ±4 từ cho khớp chữ trên màn hình (sub thường hiện sớm hoặc muộn hơn lời nói một chút).

**Dịch.**
1. Lượt phân tích đọc toàn bộ lời thoại, gồm cả chữ trên màn hình.
2. Kết quả trả về: tóm tắt, người nói, quy tắc xưng hô, bảng tên riêng, tiêu đề/caption/hashtag.
3. Lượt dịch dùng các thông tin đó trong prompt. Mỗi câu kèm giới hạn **số âm tiết tối đa** (≈ 5 âm tiết/giây × độ dài khe), để bản dịch vừa đủ đọc kịp.

**Dịch offline.** Hy-MT2 1.8B dịch từng câu qua Ollama. Có chữ OCR gần giống lời nhận dạng thì dịch chữ OCR, nhờ đó sửa được lỗi đồng âm (智力 → 智利). Từ điển thuật ngữ chỉ đưa vào prompt khi câu có từ đó, câu chỉ có một từ gọi nhau (老板) thì tra bảng, và đơn vị vạn được đổi về cách nói quen (mười vạn → một trăm nghìn). Câu đọc không kịp được dịch lại theo kiểu ngắn gọn, chỉ nhận khi thật sự ngắn hơn.

**Nhận diện người nói** (trước khi dịch).
1. Lời được cắt thành các cụm theo thời gian từng từ của Whisper.
2. Mỗi cụm lấy "dấu giọng" bằng CAM++ (3D-Speaker, 28 MB, chạy CPU), rồi gom nhóm theo độ giống nhau. Nhóm quá ít lời được nhập vào nhóm gần nhất.
3. Câu có hai người được tách ở chỗ đổi người, lượt lời dưới 0,5 giây thì không tách.
4. Video đã dịch sẵn chỉ gắn nhãn, không tách câu, để giữ bản dịch đã sửa tay.

**Chọn giọng.**
- Cao độ (F0) được ước lượng bằng tự tương quan trên từng khung 40ms, cho từng người.
- Trung vị dưới 175 Hz thì dùng giọng nam, trên thì dùng giọng nữ. Mỗi người một giọng không trùng nhau (mặc định Thiện Minh, Hải Đăng, Quang Sơn... và Trúc Ly, Mai Anh, Ngọc Huyền...).
- Khi cao độ lưng chừng, tool dùng giới tính mà LLM đoán từ nội dung nếu có, không thì chọn bên gần hơn.
- Đây chỉ là đoán: giọng nam rất cao có thể bị nhận thành nữ. Giọng đặt tay cho từng người và từng câu luôn được ưu tiên. Edge TTS chỉ có một giọng Việt mỗi giới tính nên người thứ hai cùng giới sẽ dùng chung.

**Khớp timeline.** Mỗi câu có một khe thời gian, từ lúc câu bắt đầu tới lúc câu kế tiếp bắt đầu.
1. Câu nào đọc dài hơn khe × `max_speed` (1.35) sẽ được gửi lại LLM để **rút gọn**, rồi đọc lại.
2. Phần dư còn lại xử lý bằng `atempo` (giữ cao độ), tổng mức tăng tốc không vượt `hard_max_speed` (1.6).
3. Nếu vẫn tràn, câu sau được lùi lại một chút. Khoảng lặng phía sau sẽ hút lại độ trễ này.
4. Phụ đề và hiệu ứng chữ chạy theo đúng thời điểm của giọng lồng.

**Âm thanh.**
- Nền là tiếng gốc ở mức 0.15, hoặc nhạc đã tách.
- Nền đi qua `sidechaincompress` theo giọng lồng: hạ khoảng 15 dB khi nền còn giọng Trung, khoảng 9 dB khi nền chỉ là nhạc.
- Cuối cùng chuẩn hóa `loudnorm` về -14 LUFS.

## Douyin

Douyin hiện ký mọi request (a_bogus) và chặn client không có cookie, nên **yt-dlp cần cookie "tươi"** (không cần đăng nhập):

1. Mở https://www.douyin.com bằng trình duyệt, xem 1 video.
2. Dùng extension **Get cookies.txt LOCALLY** để xuất cookie, lưu thành `cookies.txt` trong thư mục dự án.
3. Trong Studio > Cài đặt, hoặc trong `config.yaml`, đặt `download.cookies_file: cookies.txt`. Cũng có thể chạy `--cookies cookies.txt`.

Cookie hết hạn thì xuất lại. Nếu extractor Douyin của yt-dlp hỏng, cập nhật bằng `.\.venv\Scripts\pip install -U yt-dlp`. Cách khác là cấu hình một trình tải ngoài qua `download.external` (xem dưới), hoặc tải tay rồi chạy `run file.mp4`.

## Nền tảng hỗ trợ

| Nền tảng | Backend | Ghi chú |
|---|---|---|
| Bilibili | yt-dlp | đã kiểm tra 1080p không cần đăng nhập; cần cookie cho 4K/hội viên |
| Douyin | yt-dlp + cookie | xem mục trên |
| Xiaohongshu, Weibo, Ixigua, Toutiao, iQiyi, Youku, AcFun, Huya, Douyu, Zhihu | yt-dlp | có extractor trong yt-dlp |
| Kuaishou | `download.external` | yt-dlp chưa có extractor → dùng [lux](https://github.com/iawia002/lux) hoặc công cụ khác |

Ví dụ khai báo lệnh ngoài (`{url}`, `{dir}`, `{cookies}` sẽ được thay vào):

```yaml
download:
  external:
    kuaishou: 'lux -o "{dir}" "{url}"'
```

## Khảo sát GitHub — vì sao thiết kế thế này

| Dự án | Làm gì | Dùng/học được gì |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | trình tải đa nền tảng, có extractor Bilibili, Douyin, XiaoHongShu, Weibo... | backend tải chính |
| [Evil0ctal/Douyin_TikTok_Download_API](https://github.com/Evil0ctal/Douyin_TikTok_Download_API) | dịch vụ API Douyin/TikTok/Bilibili | có thể self-host bằng Docker làm backend Douyin |
| [Johnserf-Seed/f2](https://github.com/Johnserf-Seed/f2) | thư viện + CLI tải Douyin/TikTok/Weibo | thay thế khi yt-dlp hỏng |
| [jiji262/douyin-downloader](https://github.com/jiji262/douyin-downloader) | tải hàng loạt Douyin, cần cookie | README cho biết Douyin đang chặn CLI tải lẻ, khớp với kết quả test |
| [nilaoda/BBDown](https://github.com/nilaoda/BBDown) | tải Bilibili (C#), 8K/HDR/Dolby | dùng khi cần chất lượng cao nhất |
| [pyVideoTrans](https://github.com/jianchang512/pyvideotrans) | pipeline dịch + lồng tiếng đầy đủ (GPL-3) | mô hình chia bước STT → dịch → TTS → ghép |
| [VideoLingo](https://github.com/Huanshere/VideoLingo) | phụ đề chất lượng Netflix + lồng tiếng (Apache-2) | ý tưởng giới hạn độ dài bản dịch theo thời lượng, rút gọn câu |
| [KrillinAI](https://github.com/krillinai/KrillinAI) | tải → dịch → lồng tiếng → đổi khung dọc (Go) | luồng dành cho video ngắn |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Whisper bằng CTranslate2, nhanh, nhẹ VRAM | ASR local, chạy được trên GTX 1660 6GB |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) | PaddleOCR chạy bằng ONNX Runtime | đọc sub Trung in sẵn, chạy CPU |
| [VieNeu-TTS](https://github.com/pnnbao97/VieNeu-TTS) | TTS tiếng Việt local (ONNX, Apache-2.0), 25 giọng, clone giọng | engine mặc định: chạy offline, không bị giới hạn tần suất |
| [edge-tts](https://github.com/rany2/edge-tts) | TTS Microsoft miễn phí, có giọng vi-VN | engine phụ (khi test bị giới hạn tần suất sau vài trăm câu) |
| [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator) | các model UVR (MDX/Roformer) | tách giọng gốc, giữ nhạc nền |

Thay vì cài nguyên một bộ lớn như pyVideoTrans/VideoLingo (nặng, khó chỉnh theo quy trình riêng), TMP Studio Colab là một pipeline gọn. Mỗi bước là một module nhỏ trong `tmp_studio/`, nên dễ thay engine:
- ASR: thêm FunASR / SenseVoice / Qwen3-ASR (tốt hơn Whisper với tiếng Trung).
- TTS: thêm F5-TTS, CosyVoice hoặc GPT-SoVITS.
- Tải: gọi thêm API Douyin self-host.

## Đã kiểm tra trên máy này (GTX 1660 Super 6GB)

Video thử: Bilibili BV1oU4M6dErj, 139 giây, 1080x1920, có sub Trung in sẵn.

| Bước | Kết quả |
|---|---|
| Tải | 1080x1920 H.264, không cần đăng nhập |
| Dò sub gốc (OCR, 16 khung) | thấy ở 14/16 khung, vùng y 0.62–0.71, khoảng 10 giây |
| Quét sub gốc suốt video | 109 câu sub, khoảng 23 giây |
| Nhận dạng `large-v3-turbo` (CUDA) + ghép OCR | 107 câu, mỗi câu là một lượt lời và có chữ trên màn hình. Không ghép thì chỉ có 89 câu, nhiều câu gộp lời hai người |
| Chọn giọng | giọng thuyết minh gốc có cao độ khoảng 239 Hz nên chọn giọng nữ (Trúc Ly) |
| Lồng tiếng VieNeu (CPU) | khoảng 1,5 phút cho 89 câu; tăng tốc trung bình 1.01x, tối đa 1.33x, trôi tối đa 0.02s |
| Xóa sub gốc (CPU) | khoảng 40 giây, vá 4.046/4.165 khung; khung không có sub giữ nguyên |
| Render NVENC, phụ đề TikTok, ducking | khoảng 16 giây; bitrate 5,6 Mbps (nguồn 4,2 Mbps) |
| Studio: sửa 1 câu → Cập nhật video | khoảng 20 giây, kể cả render |
| Khách mới: kéo thả file 20 giây trên trình duyệt sạch | tới hết nhận dạng 32 giây; sau khi có bản dịch: lồng tiếng 17 giây, xóa sub 7 giây, dựng 3 giây |

Dịch offline và nhận diện người nói:

| Phép thử | Kết quả |
|---|---|
| Video thử ở trên, chạy trọn từ đầu bằng dịch offline | khoảng 4,7 phút; 107 câu, nghe ra 1 người (đúng là một giọng lồng cả hai vai), không tách nhầm câu nào. Giọng đọc phải nhanh hơn bản dịch tay: trung bình 1,18x, 30/107 câu trên 1,3x |
| Chất lượng dịch offline | đọc 47 câu đầu khi dịch từ lời nhận dạng: khoảng 1/5 có lỗi, gồm cả lỗi nhận dạng mà chữ OCR sửa được |
| Hội thoại 3 giọng tổng hợp, 10 câu gộp lời 2 người | tách lại đúng 20 câu, đúng người 20/20; giữ đúng 3 người khi có nhạc nền -15 dB và -8 dB |
| Giọng người thật, mẫu 4 người của sherpa-onnx | nghe ra đúng 4 người |
| Video 70 giây, 3 người, trình duyệt sạch | 68 giây, VRAM cao nhất 4,4/6 GB (Whisper và model dịch cùng nạp) |
| Đổi giọng một người → Cập nhật video | chỉ đọc lại 8 câu của người đó, 25 câu dùng lại, 15 giây |
| Đoán nam/nữ trên 14 giọng tiếng Trung biết trước | đúng 13/14 (giọng sai là giọng nam kiểu trẻ con, 286 Hz) |

Dựng và ghép:

| Phép thử | Kết quả |
|---|---|
| 17 kiểu dựng trên video mẫu (cắt giữa, cắt đầu, cắt đuôi, đổi tốc độ, đổi khung, 6 bộ màu, lớp phủ, mở đầu ảnh + kết thúc video) | độ dài lệch dưới 0,05 giây, hình sau điểm cắt đúng thời điểm gốc, ảnh dán đúng khoảng thời gian |
| Ghép 4 đoạn khác độ phân giải, tốc độ khung, có và không có tiếng, có ảnh | đúng thời lượng, đúng màu từng đoạn, 6 kiểu chuyển cảnh đều chạy |
| Xuất đoạn 10 giây thành clip | đúng 10,0 giây, kèm phụ đề riêng |
| Thu giọng cho 1 câu bằng micro giả lập của trình duyệt, tải file cho câu khác | âm thanh nằm đúng vị trí câu đó trong bản lồng |

Khung theo nhân vật, kiểm định, gợi ý đoạn (đo trên video thật, hai video ngang thịnh hành và video thử ở trên):

| Phép thử | Kết quả |
|---|---|
| Dò mặt và chuyển cảnh, video 3 phút | khoảng 5 giây dò mặt (4 khung/giây), 2-4 giây dò cảnh, chỉ dùng CPU, lần sau dùng lại kết quả đã lưu |
| Video nói chuyện cận mặt 3:15 sang 9:16 | 2,8 lần lia mỗi phút, mặt chính nằm trong khung 99,3% (bản đầu lia 10 lần mỗi phút vì đuổi theo cả cái lắc đầu) |
| Video khoa học nhiều cảnh, nhiều người 2:55 sang 9:16 | mặt chính trong khung 79,4%, cắt giữa cố định chỉ 56,2%. Cảnh nhiều người xa nhau thì một khung dọc không thể giữ hết, kéo tay để chọn |
| Video dọc 2:19 sang 16:9 | mặt chính trong khung 99,1%, cắt giữa cố định chỉ 37,5% |
| Dựng 9:16 theo nhân vật, video 3 phút bằng NVENC | khoảng 10 giây |
| Xem trước so với bản dựng, so điểm ảnh ở 5 mốc (theo nhân vật, cắt cố định, vuông, có và không có lật + phóng) | độ giống 0,85 đến 0,99, phần chênh là do nén và co giãn ảnh |
| Cài trong thư mục có dấu tiếng Việt và dấu nháy (`D:\Công cụ làm phim's\`) | dò mặt, đọc khung hình, dò cảnh, kiểm định đều chạy |
| Xuất TikTok + Shorts + Reels khi bản chính đã đúng khung | 1,1 giây, chỉ chép file |
| Kiểm định đầy đủ, video 2:19 | 13 giây. Bắt đúng logo chữ Trung còn sót trên video thử. Video cố tình có đoạn đen, đứng hình, câm, tiếng nhỏ: bắt đủ, đúng chỗ. Video lành: không báo oan |
| Làm sạch giọng, giọng thật có thêm tiếng ù và ồn | tỉ lệ giọng/nền từ 14,4 dB lên 26,4 dB, phổ phần có giọng vẫn giống gốc 0,988. Bản đầu chỉ tăng 2 dB, và bộ lọc giảm ồn làm trễ 25 ms nên đã phải bù |

Tên riêng khi dịch offline, đo trên model thật:

| Phép thử | Kết quả |
|---|---|
| 30 câu mới, không dùng lúc viết thuật toán | đúng Hán-Việt từ 3/30 lên 24/30 ở lần đo đầu, 25/30 sau khi bổ sung bảng và siết quy tắc. Phần còn lại chủ yếu do model nghe sai ngay từ đầu (`成都` ra "Đài Châu"), hậu xử lý không cứu được |
| 15 câu không có tên riêng, và 13 câu tiếng Việt thường từng bị đổi nhầm ở bản đầu (`Xin chào` với `新潮`, `Cái này` với `才`) | 0 câu bị đổi nhầm. Từ có dấu chỉ khớp khi đúng từng dấu, một âm tiết chỉ đổi khi là họ và có ngữ cảnh gọi người (`ông Zhao`, `赵总`) |
| Bảng âm đọc | 1.966 chữ viết tay. Trường `kVietnamese` của Unihan lẫn âm Nôm (`徐` ra "chờ", `强` ra "càng") nên không dùng. Chữ ngoài bảng thì giữ nguyên cả tên |

Cài như khách, trên máy này (đã có sẵn Python và ffmpeg):

| Phép thử | Kết quả |
|---|---|
| Bấm `Cai dat TMP Studio Colab.cmd` trong thư mục mới `Công cụ làm phim's` | cài xong khoảng 8,5 phút khi phải tải hết, khoảng 3 phút khi pip đã có sẵn gói tải về |
| Cài trên môi trường không có lệnh `py`, chỉ có `python` | chạy được |
| Làm hỏng `.venv` (trỏ tới Python không tồn tại) rồi bấm cài lại | tự nhận ra, tạo lại, cài xong |
| Một video thật 70 giây bằng đúng bản cài đó, dịch offline, khung 9:16 theo nhân vật | chạy trọn 192 giây, 53/53 câu có dịch và có giọng, điểm kiểm định 100/100 |
| Đóng cửa sổ bằng nút X | trình duyệt thoát sau 5 giây, phần mềm tự tắt sau 192 giây |

Trình dựng tự do, cùng video thử 139 giây, Edge 156:

| Bước | Kết quả |
|---|---|
| Dựng bản không phụ đề cho trình dựng | 19 giây khi bản chính còn mới; 135 giây khi phải cập nhật cả bản chính |
| Mở dự án từ Studio, thư mục làm việc thật có tên tiếng Việt trên ổ D | vào trình dựng sau 11 giây: 3 track (phụ đề, hình, tiếng), 89 câu phụ đề đúng dấu, đúng cỡ chữ và vị trí như TMP Studio Colab |
| Cắt clip, lưu, tải lại trang | phụ đề đi theo clip, mở lại vẫn đủ |
| Xuất MP4 1080x1920 trong trình duyệt (H.264 bằng card đồ họa) | 17 đến 20 giây |
| So bản xuất với bản nền | tiếng lệch 0 ms, tương quan 1,0000; hình đúng từng khung (giống nhất ở đúng thời điểm, không lệch 1 khung) |
| Gửi về TMP Studio Colab | dưới 1 giây, đã tối ưu phát ngay khi tải, gửi lần sau không ghi đè lần trước, gói đăng bài kèm `video_da_dung.mp4` |
| Hủy giữa lúc dựng bản nền rồi bấm Thử lại | báo đã hủy, không để lại file dở, thử lại chạy tiếp được |
| Build lại trình dựng từ mã gốc + bản vá | 71 giây, ra đúng bản đang dùng |

Đã thử và **không đưa vào**: khung tự chuyển theo người đang nói, dựa trên cử động miệng. Đối chiếu với nhãn người nói nghe từ tiếng trên 2 video thật, tỉ lệ khớp 55% và 67%, trong khi chọn ngẫu nhiên cũng được 65% đến 66%, tức là không hơn đoán bừa. Vì vậy cảnh có hai người xa nhau vẫn cần kéo khung bằng tay.

Về giới hạn của nền tảng: các nguồn tra cứu (11/2026) lệch nhau và nền tảng không công bố số chính thức cho bài đăng thường, nên vùng dễ bị nút che chỉ là ước lượng ở mức an toàn nhất, và chỉ cảnh báo độ dài với Shorts và Reels (3 phút). Nên xem lại trong ứng dụng trước khi đăng.

Chưa kiểm tra được:
- trình dựng trên máy yếu hoặc card đồ họa không có WebGPU (trang Trình dựng báo trước, nhưng chưa có máy như vậy để thử), và các tính năng AI có sẵn trong trình dựng (chép lời, giọng đọc, tạo nhạc)
- thu giọng bằng micro thật (mới thử micro giả lập của trình duyệt). Làm sạch giọng mới đo bằng số, chưa nghe bằng tai
- khung theo nhân vật trên phim ngắn nhiều người thay nhau nói: chọn mặt theo độ lớn và độ gần, chưa biết ai đang nói
- dịch và phân tích ngữ cảnh bằng Claude, DeepSeek (máy chưa có key). Gemini thì đã chạy thật: dịch có xưng hô, phân tích ngữ cảnh, gợi ý tiêu đề, viết kịch bản
- bộ cài trên máy hoàn toàn trắng: máy này không có Windows Sandbox, nên đã thử bằng bản zip phát hành giải nén vào thư mục mới có dấu và khoảng trắng, môi trường Python mới, không có key nào (11/2026, bản 0.2.0). Cài lần đầu 4 phút (thư viện lấy từ bộ nhớ đệm của pip), đúng phiên bản như máy đóng gói; hướng dẫn lần đầu tự bật; key sai bị từ chối mà không lưu, key thật dịch thử được trong 7 giây; mọi trang không lỗi; video Trung 30 giây đầu tiên ra video tiếng Việt trong khoảng 2 phút, kiểm định 92 điểm; giải nén bản mới đè lên rồi cài lại mất 9 giây, giữ nguyên key, cấu hình, video. Lần thử này bắt được một lỗi của faster-whisper 1.2.1 (sập khi không gióng được giờ từng từ của một đoạn, đã vá trong `asr.py`). Máy này có sẵn Python và ffmpeg nên nhánh tự cài hai thứ đó qua `winget` vẫn chưa được chạy, và mô hình AI dùng chung bộ nhớ đệm có sẵn nên chưa đo thời gian tải 2,6 GB
- số người nói trong video một người diễn nhiều giọng: clip 70 giây thử nghe ra 3 người trong khi hình chỉ có một người. Có thể đúng là diễn nhiều vai, cũng có thể tách thừa, chưa nghe bằng tai để kết luận
- nút **Cài dịch offline** trên máy chưa có Ollama: máy này đã cài qua winget và kiểm tra riêng từng bước (bật dịch vụ, tải có tiến độ, hủy giữa chừng, dịch thử), nhưng chưa chạy cả chuỗi từ đầu trên một máy trắng
- nhận diện người nói trên phim ngắn nhiều nhân vật thật có nhạc nền to: mới thử giọng tổng hợp có nhạc và một mẫu giọng người thật
- Google dịch trên máy này: IP đang bị Google chặn tạm, nên chỉ kiểm tra được thông báo lỗi và đường thay thế (tự điền bản dịch trong Studio)
- Douyin (cần cookie)
- tách nhạc bằng audio-separator (chưa cài)
- chất lượng nghe của chế độ `clone`

## Cấu trúc

```
tmp_studio/
  download.py   link → source.mp4 (yt-dlp / lệnh ngoài / file local), chuẩn hóa link chia sẻ, tiến độ tải
  hardsub.py    OCR: tự dò vùng sub gốc, quét sub theo thời gian
  clean.py      xóa hẳn sub gốc: mặt nạ nét chữ theo từng câu + vá hình → clean_band.mp4
  cover.py      ảnh bìa: chấm điểm khung hình, đặt tiêu đề
  keys.py       API key lưu cục bộ, kiểm tra kết nối AI
  about.py      thông tin mời cà phê
  asr.py        faster-whisper (giữ model trong RAM/VRAM), thời gian từng từ, ngắt câu
  align.py      ghép từ ASR với câu sub gốc, dời ranh giới theo độ khớp chữ
  translate.py  phân tích ngữ cảnh + dịch: Claude (structured JSON) / OpenAI-compatible / offline / Google; rút gọn
  editing.py    dựng không phá gốc: đoạn cắt, ánh xạ thời gian, lớp phủ, bộ màu, gợi ý khoảng lặng, làm sạch giọng
  vision.py     dò chuyển cảnh, dò mặt (YuNet), đường đi của khung cắt khi đổi tỉ lệ khung hình
  highlights.py gợi ý đoạn hay từ độ to, mật độ lời, nhịp cảnh, câu mở đầu; tìm chỗ nhạc nền thật sự vào
  qc.py         kiểm định thành phẩm, đo trên file đã xuất
  hanviet.py    đổi tên riêng còn để pinyin sang Hán-Việt, đối chiếu với câu gốc
  profiles.py   hồ sơ xuất theo nền tảng, vùng dễ bị nút che
  bundle.py     gói đăng bài
  myvoice.py    giọng của tôi: mẫu giọng tự thu, chọn 8 giây rõ nhất, VieNeu đọc bằng giọng đó
  thumbs.py     thumbnail: nguồn video, ảnh nền đề cử, lưu cạnh video, AI gợi ý chữ, thumbnail tự động
  library.py    thư viện: dung lượng từng món, file đã xuất của từng món, dọn file tạm tạo lại được
  onboard.py    bắt đầu lần đầu: kết nối Gemini một ô dán key, tải trước mô hình AI qua hàng đợi
  release.py    đóng gói bản phát hành: zip sạch dữ liệu riêng, dò key, khóa phiên bản thư viện, nhúng khoá công khai bản quyền
  license.py    bản quyền: mã máy, kiểm key Ed25519 do key_TMPColab_bot cấp, hạn dùng, khoá app khi chưa kích hoạt (_ed25519.py: Ed25519 thuần Python)
  imagegen.py   tạo ảnh (Gemini, OpenAI, Meta Muse, Cloudflare), ảnh mẫu nhân vật, lỗi dễ hiểu
  story.py      lưu trữ câu chuyện để Trình dựng mở lại; vẽ ảnh từng cảnh (imagegen)
  editor.py     trình dựng tự do: phục vụ FreeCut ở editor.localhost, bản không phụ đề, nhận video gửi về
  appwin.py     cửa sổ riêng, chạy không cần dòng lệnh, tự tắt, biểu tượng màn hình nền
  montage.py    ghép nhiều video và ảnh, chuyển cảnh
  offline.py    dịch offline: Ollama + Hy-MT2 (tìm, bật, cài, tải có tiến độ, gọi dịch, sửa kết quả)
  speakers.py   nhận diện người nói: dấu giọng + gom nhóm, tách câu gộp 2 người, chia giọng từng người
  voice.py      danh sách giọng (giới tính), đo cao độ → nam/nữ, lấy mẫu clone
  tts.py        VieNeu / edge-tts, cắt khoảng lặng, co giãn, đặt vào timeline → dub.wav
  separate.py   audio-separator (tùy chọn)
  render.py     ffmpeg: ghép dải đã xóa sub / làm mờ, lật, zoom, màu, đổi khung, burn ASS, watermark, logo, ducking, nhạc, loudnorm
  models.py     Segment, SRT, ASS (classic / box / tiktok / karaoke / pop)
  pipeline.py   điều phối + cache + options.json + nhận file sửa tay
  web/          TMP Studio Colab: server.py (FastAPI, hàng đợi), content_api.py (Trang chủ, Thư viện, Giọng của tôi, Thumbnail, Ghép video) + static/ (giao diện: js/ theo module, không framework, chạy offline) + editor/ (FreeCut đã build)
  data/         model dò mặt YuNet (232 KB) và bảng Hán-Việt — không có trong repo, app tự tìm ở đây nếu có; thiếu vẫn chạy, chỉ tắt dò mặt và đổi tên kém hơn
  cli.py        lệnh ui / run / download / voices / doctor / shortcut / release / license
```

## Phần mềm bên thứ ba đi kèm

- [miniPaint](https://github.com/viliusle/miniPaint) v4.14.3 của ViliusL, giấy phép MIT: trình sửa ảnh, nằm ở `tmp_studio/web/static/vendor/minipaint/` kèm giấy phép. Dùng nguyên bản dựng sẵn của tác giả, TMP Studio Colab chỉ thêm lớp giao diện tiếng Việt và màu sắc ở bên ngoài.
- [FreeCut](https://github.com/walterlow/freecut) của walterlow, giấy phép MIT: trình dựng tự do, bản đã build nằm ở `tmp_studio/web/editor/`. Giấy phép của FreeCut và các thư viện nằm trong bản build ở `tmp_studio/web/editor/THIRD_PARTY_NOTICES.txt`, không có thư viện GPL hay AGPL.
- [YuNet](https://huggingface.co/opencv/face_detection_yunet) của Shiqi Yu (qua OpenCV), giấy phép MIT: model dò khuôn mặt, app tự tìm ở `tmp_studio/data/` nếu có (không có trong repo); thiếu thì tắt dò mặt, các tính năng khác vẫn chạy.
- Be Vietnam Pro, JetBrains Mono: phông chữ giấy phép SIL OFL.
- [Unihan](https://www.unicode.org/charts/unihan.html) của Unicode, giấy phép Unicode License V3: pinyin trong bảng Hán-Việt (`tmp_studio/data/hanviet.tsv`, không có trong repo). Âm Hán-Việt trong file đó do TMP Studio Colab tự viết.

### Vì sao không nhúng OpenMontage

Đã đọc kỹ [OpenMontage](https://github.com/calesthio/OpenMontage) (hệ thống sản xuất video chạy bằng AI coding assistant) và học nhiều ý tưởng hay: khung theo khuôn mặt, kiểm định sau khi dựng, nhiều bản theo nền tảng, gói đăng bài. Nhưng TMP Studio Colab **tự viết lại các kỹ thuật này, không dùng dòng mã nào của dự án đó**, vì:

- OpenMontage dùng giấy phép **AGPL-3.0**: nhúng mã vào rồi phát cho người dùng thì toàn bộ TMP Studio Colab phải theo AGPL và công khai mã nguồn. Đây là quyết định của tác giả TMP Studio Colab, không nên xảy ra ngầm.
- Nó không có phần điều phối bằng code: cần một AI coding assistant (Claude Code, Cursor...) cầm lái, người dùng TMP Studio Colab không có.
- Phần dựng hình dùng Remotion (Node, dùng thương mại miễn phí chỉ cho cá nhân và công ty tới 3 người) và phần tạo video AI cần key trả phí.

Nếu dùng riêng cho mình thì vẫn có thể clone OpenMontage và mở trong Claude Code để làm video giải thích, hoạt hình: đó là việc TMP Studio Colab không làm, và hai bên không ảnh hưởng nhau.

## Mời tác giả cà phê

TMP Studio Colab được làm ra với tinh thần chia sẻ, mong góp một phần nhỏ giúp những người làm nội dung bớt vất vả hơn mỗi ngày. Nếu TMP Studio Colab đã giúp ích cho công việc của bạn, bạn có thể mời tác giả một ly cà phê.

| | |
|---|---|
| Ngân hàng | Vietcombank |
| Chủ tài khoản | NGUYEN KHAC DIEN |
| Số tài khoản | 1079328888 |

![Mã VietQR](tmp_studio/web/static/donate-qr.png)

Việc ủng hộ hoàn toàn tự nguyện, không ảnh hưởng đến quyền sử dụng phần mềm. Trong ứng dụng: bấm **Cà phê** ở thanh bên trái.

## Lưu ý bản quyền

Video trên Douyin/Bilibili thuộc về người tạo. Hãy dùng tool cho nội dung bạn có quyền (video của chính bạn, nội dung được cấp phép), hoặc cho mục đích học tập/nghiên cứu. Đăng lại video của người khác khi chưa được phép có thể vi phạm bản quyền và điều khoản của các nền tảng.
