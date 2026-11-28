# TMP Studio Colab — Phiên âm 1-click trên GPU T4

Tool này chỉ làm **một việc**: đưa video lên GPU Colab để chạy Whisper
(large-v3-turbo hoặc large-v3), rồi tải kết quả về máy Thiên. Dịch sang
tiếng Việt và lồng tiếng vẫn làm trong TMP-Studio local như cũ.

## Vì sao cần tool này

- Máy ở nhà: i3-10105F, 8 GB RAM, GT 1030 2 GB — large-v3 không vừa VRAM,
  phải chạy int8 và nghe kém hẳn (19 từ trong video 68 giây).
- Trên Colab T4 (16 GB VRAM): large-v3 chạy FP16 bình thường, nghe đủ câu.

## File trong bộ tool

| File | Để làm gì |
|---|---|
| `Cai-dat-Colab.cmd` | Cài đặt 1 lần: bật WSL2, cài Ubuntu, rồi cài uv + Python 3.12 + google-colab-cli + ffmpeg trong Ubuntu, đăng nhập Google. Chạy quyền Admin. |
| `setup-colab.sh` | Script trong Ubuntu, được `Cai-dat-Colab.cmd` gọi tự động. Chạy lại được nhiều lần. |
| `Chay-Phien-Am-Colab.bat` | File chạy hằng ngày: bấm đúp rồi chọn video, hoặc kéo video thả vào file này. |
| `phien-am-colab.sh` | Script trong WSL điều phối: tách audio → mở máy T4 → gửi audio lên → cài faster-whisper → chạy phiên âm → tải kết quả về → tắt máy. |
| `colab-transcribe.py` | Script chạy **trên máy Colab**: faster-whisper, tiếng Trung, beam_size 5, VAD 300 ms, word_timestamps, không dùng câu trước làm ngữ cảnh — khớp tham số TMP-Studio local. |

## Cài đặt (làm 1 lần)

1. Giải nén bộ tool ra một thư mục, ví dụ `E:\TMP-Colab` (tránh đường dẫn
   có dấu tiếng Việt và tránh `Program Files`).
2. Bấm chuột phải `Cai-dat-Colab.cmd` → **Run as administrator**.
3. Nếu máy chưa có Ubuntu trong WSL, nó cài WSL2 + Ubuntu rồi báo khởi
   động lại. Khởi động lại máy, rồi chạy lại file này một lần nữa.
4. Lần chạy thứ hai, nó cài uv, Python 3.12, google-colab-cli, ffmpeg
   trong Ubuntu (mất vài phút), rồi mở trình duyệt để Thiên đăng nhập
   tài khoản Google dùng Colab. Đăng nhập xong là xong phần cài đặt.
   Token tự lưu trong WSL, lần sau không hỏi lại. Phiên máy mở ra để
   đăng nhập sẽ tự tắt ngay sau đó, không giữ máy chạy thừa.
   Nếu trình duyệt không tự mở, copy đường link hiện trong cửa sổ
   Ubuntu rồi dán vào Cốc Cốc / Chrome trên Windows để đăng nhập.

Lưu ý: `google-colab-cli` chỉ chạy trên Linux/macOS, Windows không hỗ trợ
trực tiếp — nên bắt buộc phải qua WSL2. Đây là giới hạn của Google, tool
không bỏ qua được.

## Chạy phiên âm (mỗi video)

- Cách 1: kéo file video thả vào `Chay-Phien-Am-Colab.bat`.
- Cách 2: bấm đúp `Chay-Phien-Am-Colab.bat` rồi chọn video trong cửa sổ hiện ra.
- Chọn model: `1` = large-v3-turbo (mặc định, nhanh), `2` = large-v3
  (chính xác hơn, chậm hơn, lần đầu tải 3 GB).
- GPU mặc định là T4. Enter là dùng T4, hoặc gõ `L4` / `A100` nếu tài
  khoản Colab của Thiên có. Gõ thường (`l4`) vẫn chạy, tool tự đổi
  thành chữ hoa.

Tool tự làm: tách audio mono 16 kHz bằng ffmpeg → mở phiên T4 có tên
`tmp-studio-HHMMSS` → gửi `audio.wav` lên → cài `faster-whisper` +
`av==13.0.0` → chạy phiên âm → tải kết quả về → tắt phiên.

## Kết quả

Nằm trong thư mục `<tên-video>_colab` cạnh file video gốc:

- `segments.json` — danh sách câu: `{text, start, end, words: [{word, start, end}], src: "asr"}`
- `words.json` — danh sách từ phẳng: `[{word, start, end}, ...]`, để
  TMP-Studio local fuse với OCR (giống file `words.json` của job local).
- `transcript.srt` — phụ đề để đọc kiểm tra nhanh.
- `meta.json` — model, GPU, thời lượng audio, số câu / số từ, thời gian chạy.

Bước tiếp theo (local, như cũ): đưa `segments.json` + `words.json` này
vào TMP-Studio để fuse với OCR rồi dịch và lồng tiếng. Bản Colab này
**không** tự dịch hay lồng tiếng.

## Giới hạn phải nhớ

- Colab miễn phí vẫn chịu giới hạn phiên: hết phiên, chờ máy, không phải
  lúc nào cũng có T4. Tool không sửa được giới hạn này; nếu báo không có
  T4 thì đợi một lúc rồi chạy lại, hoặc thử L4.
- `colab run` một phát ăn ngay **không dùng được** cho việc này: nó chỉ
  gửi script lên rồi tự tắt máy, không có cơ chế upload audio lên trước
  và download kết quả về sau. Nên tool dùng phiên có tên
  (`colab new` → `upload` → `install` → `exec` → `download` → `stop`),
  đúng mẫu trong README chính thức của google-colab-cli.
- `colab exec` có giới hạn im lặng mặc định 30 giây; tool đã đặt
  `--timeout 0` (không giới hạn) vì video dài có lúc model im hơi lâu.
- File video rất lớn (vài GB) thì bước upload lên Colab sẽ lâu; thử video
  ngắn trước để kiểm tra đường ống.
- `av==13.0.0` được giữ cố định: faster-whisper 1.2.1 lỗi với av 19
  (`open() got an unexpected keyword argument 'metadata_errors'`).

## Gặp lỗi thì làm gì

| Lỗi thấy | Cách xử lý |
|---|---|
| Chưa có lệnh `colab` trong WSL | Chạy lại `Cai-dat-Colab.cmd`. |
| Hỏi đăng nhập Google / token hết hạn | Mở Ubuntu, chạy `colab new`, đăng nhập lại trên trình duyệt. Nếu trình duyệt không tự mở thì copy đường link hiện trong cửa sổ Ubuntu rồi dán vào Cốc Cốc / Chrome. Xong thì chạy `colab stop` để tắt phiên đăng nhập đó. |
| Không xin được GPU T4 | Đợi rồi chạy lại, hoặc thử GPU `L4`. |
| Phiên âm dở chừng rồi ngắt | Kiểm tra mạng, chạy lại video đó; phiên cũ đã tự tắt. |
| `segments.json` về rỗng / ít câu bất thường | Mở `transcript.srt` đọc thử; nếu audio gốc nhỏ tiếng hoặc lẫn nhạc thì đó là giới hạn của Whisper, không phải lỗi tool. |

## Kiểm chứng trước khi tin

Tool này Nô Tỳ đã kiểm tra cú pháp Python / shell và logic ghi
`segments.json` / `words.json` / `.srt` trên máy của Nô Tỳ, nhưng **chưa
chạy thật trên T4 và chưa chạy trên máy Windows của Thiên**. Lần chạy đầu
tiên nên dùng một video ngắn (1–2 phút) để kiểm tra: phải thấy đủ 4 file
trong thư mục `<tên-video>_colab`, số câu trong `meta.json` khớp với
`transcript.srt`, rồi mới dùng cho video dài.
