"""Thông tin tác giả + mời cà phê. TMP Studio Colab miễn phí; ủng hộ là hoàn toàn tự nguyện.

Tài khoản và mã VietQR (web/static/donate-qr.png) lấy nguyên từ iNew của cùng tác giả.
"""
from __future__ import annotations

DONATE = {
    "bank": "Vietcombank",
    "account": "0341006970765",
    "holder": "NHU DINH HA",
    "qr": "/static/donate-qr.png",
    "note": "Quét mã bằng ứng dụng ngân hàng bất kỳ · VietQR · Napas 247",
}

MESSAGE = [
    "TMP Studio Colab được làm ra với tinh thần chia sẻ, mong góp một phần nhỏ giúp những người làm nội dung "
    "bớt vất vả hơn mỗi ngày.",
    "Nếu TMP Studio Colab đã giúp ích cho công việc của bạn, bạn có thể mời tác giả một ly cà phê. Sự ủng hộ của bạn, "
    "dù nhiều hay ít, là nguồn động viên quý giá để TMP Studio Colab tiếp tục được duy trì và hoàn thiện hơn.",
    "Xin chân thành cảm ơn bạn đã đồng hành cùng TMP Studio Colab!",
]

VOLUNTARY = "Việc ủng hộ hoàn toàn tự nguyện, không ảnh hưởng đến quyền sử dụng phần mềm."

# hiện một lần sau khi cập nhật (Trang chủ, js/onboard.js): mới nhất trước, viết cho người dùng, không phải cho lập trình viên
CHANGES = [
    {"version": "0.6.0", "date": "11/2026", "items": [
        "Studio có thêm nút Xóa câu (hình thùng rác, cạnh nút Tách câu): bấm là câu đó biến khỏi phụ đề, bấm Ctrl+Z để hoàn tác.",
    ]},
    {"version": "0.5.0", "date": "11/2026", "items": [
        "Bản Colab: bước nhận dạng giọng nói chạy trên GPU Google Colab (mặc định T4) thay cho GPU trên máy — máy yếu vẫn dùng được large-v3.",
        "Dịch, lồng tiếng, Studio, OCR, ghép video vẫn chạy local như bản gốc; muốn dùng nhận dạng local thì đổi asr.backend thành local trong cấu hình.",
        "Cài đặt phần Colab một lần bằng tmp_studio/colab/Cai-dat-Colab.cmd (cần WSL2 + tài khoản Google).",
    ]},
    {"version": "0.4.0", "date": "11/2026", "items": [
        "Đổi tên iContent thành TMP-Studio: tên phần mềm, lệnh chạy và thư mục dữ liệu đều dùng tên mới.",
        "Biểu tượng mới: nền đen, chữ vàng, hợp với giao diện của TMP-Studio.",
        "Khóa kích hoạt giờ do chính tác giả tạo trên máy mình, không còn qua máy chủ khác.",
        "Sửa lỗi lệnh tmp-studio.cmd không chạy được trên máy mới cài.",
    ]},
    {"version": "0.3.1", "date": "11/2026", "items": [
        "Có file cài đặt .exe: bấm đúp, bấm Tiếp là xong; không phải giải nén, không phải cài Python.",
        "Cập nhật bản mới bằng file cài: tự tắt TMP-Studio đang mở, cài đè đúng thư mục cũ, giữ nguyên video và cấu hình.",
        "Gỡ cài đặt trong Cài đặt Windows > Ứng dụng, có hỏi giữ lại video và cấu hình hay không.",
        "Máy không có winget vẫn tự tải được ffmpeg.",
    ]},
    {"version": "0.3.0", "date": "11/2026", "items": [
        "Kích hoạt miễn phí qua bot Telegram @key_TMPColab_bot: bấm Nhận key qua Telegram, dán key là xong. Cập nhật bản mới không phải xin lại key.",
        "Không còn lỗi dừng ở bước nhận giọng với một số video (thư viện nhận giọng không gióng được giờ từng từ ở cuối video).",
        "Bỏ câu \"cảm ơn đã xem\" mà máy tự nghe nhầm sau khi video đã hết tiếng.",
        "Dán nhầm key AI thì báo rõ key không đúng và cách chép lại, thay vì mã lỗi khó hiểu.",
    ]},
    {"version": "0.2.0", "date": "11/2026", "items": [
        "Trang chủ mới: chọn việc cần làm, xem việc đang chạy, mọi thứ vừa làm và máy đã sẵn sàng chưa.",
        "Quy trình kéo thả: nối các khối ý tưởng, viết, vẽ, đọc, dựng, thumbnail thành video chỉ với một nút Chạy.",
        "Thumbnail: trình thiết kế ảnh bìa có mẫu sẵn, chữ viền, mũi tên, AI gợi ý chữ, xem thử cỡ điện thoại.",
        "Giọng của tôi: thu 10 giây giọng của bạn để đọc văn bản, kể chuyện bằng chính giọng đó.",
        "Kể chuyện: chỉnh thời lượng từng cảnh, chuyển cảnh, mở đầu và kết thúc; mở câu chuyện trong Trình dựng.",
        "Thư viện gộp: mọi sản phẩm một chỗ, biết món nào nặng, xóa nhiều món một lần, dọn file tạm an toàn.",
        "Có key Gemini là tự dịch bằng Gemini; tự đổi sang model mới khi Google ngừng model cũ.",
        "Báo ở góc màn hình khi video xong hoặc lỗi.",
    ]},
]


def about() -> dict:
    return {"donate": DONATE, "message": MESSAGE, "voluntary": VOLUNTARY, "changes": CHANGES}


def cli_line() -> str:
    return f"Miễn phí. Thấy hữu ích thì mời tác giả ly cà phê: {DONATE['bank']} {DONATE['account']} ({DONATE['holder']})"
