#!/usr/bin/env bash
# Cài đặt trong WSL2 (Ubuntu): uv + Python 3.12 + google-colab-cli + ffmpeg.
# Được Cai-dat-Colab.cmd gọi tự động sau khi WSL2/Ubuntu đã có.
# Chạy lại được nhiều lần: đã cài rồi thì nó bỏ qua, không cài đè.
set -euo pipefail

echo "=== TMP Studio Colab — cài đặt trong WSL2 ==="
echo ""

echo "[1/5] Cập nhật Ubuntu và cài ffmpeg, curl..."
sudo apt update && sudo apt upgrade -y
sudo apt install -y curl ffmpeg ca-certificates

echo ""
echo "[2/5] Cài uv (nếu chưa có)..."
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
# shellcheck disable=SC1091
[ -f "$HOME/.local/bin/env" ] && . "$HOME/.local/bin/env"
uv --version

echo ""
echo "[3/5] Đảm bảo Python 3.12 (google-colab-cli cần 3.12 trở lên)..."
# Ubuntu mới đã có 3.12; bản cũ thì uv cài thêm.
uv python install 3.12 || true
uv python list | head -5 || true

echo ""
echo "[4/5] Cài google-colab-cli..."
uv tool install -U google-colab-cli
export PATH="$HOME/.local/bin:$PATH"
colab version

echo ""
echo "[5/5] Kiểm tra ffmpeg..."
ffmpeg -version | head -1

echo ""
echo "=== XONG PHẦN CÀI ĐẶT ==="
echo "Lần đầu dùng, chạy trong Ubuntu để đăng nhập Google:"
echo "  colab new"
echo "Nó mở trình duyệt để Thiên đăng nhập tài khoản Google dùng Colab."
echo "Token tự lưu trong WSL, lần sau không hỏi lại."
echo "Sau đó chỉ cần bấm đúp Chay-Phien-Am-Colab.bat trên Windows là chạy."
