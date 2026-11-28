#!/usr/bin/env bash
# Phiên âm 1 video trên GPU Colab (T4 mặc định) bằng google-colab-cli.
# Chạy trong WSL2 (Ubuntu). Được gọi từ Chay-Phien-Am-Colab.bat trên Windows,
# hoặc chạy trực tiếp trong Ubuntu:
#   bash phien-am-colab.sh "/mnt/e/video.mp4" large-v3-turbo T4
#
# Vì sao KHÔNG dùng `colab run` một phát ăn ngay:
#   `colab run` chỉ gửi nội dung script lên rồi tự tắt máy, nó KHÔNG có
#   cơ chế upload file audio lên trước và download kết quả về sau.
#   Muốn đưa audio lên + lấy segments.json về thì phải dùng phiên có tên:
#   colab new -> colab upload -> colab install -> colab exec -> colab download -> colab stop
#   (đúng mẫu trong README chính thức của google-colab-cli).
#
# Vì sao exec dùng --timeout 0:
#   --timeout của CLI là giới hạn IM LẶNG (mặc định 30 giây không có output
#   là nó ngắt). Phiên âm video dài có lúc model im hơi lâu, nên tắt giới
#   hạn này; script trên Colab vẫn in tiến trình đều đặn để Thiên theo dõi.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INPUT_WIN="${1:-}"
MODEL="${2:-large-v3-turbo}"
GPU="${3:-T4}"
GPU="${GPU^^}"  # Colab chi nhan ten GPU viet hoa (T4/L4/A100...); go thuong van chay.

if [ -z "$INPUT_WIN" ]; then
  echo "[LỖI] Chưa có file video. Cách dùng:"
  echo "  bash phien-am-colab.sh \"/mnt/e/video.mp4\" [large-v3-turbo|large-v3] [T4|L4|A100]"
  exit 1
fi

# Chay-Phien-Am-Colab.bat đã đổi đường dẫn Windows sang /mnt/... rồi.
# Nếu người dùng chạy trực tiếp trong WSL mà đưa đường dẫn Windows (E:\...),
# đổi giúp bằng wslpath.
INPUT="$INPUT_WIN"
case "$INPUT" in
  [A-Za-z]:\\*|[A-Za-z]:/*)
    INPUT="$(wslpath "$INPUT")"
    ;;
esac

if [ ! -f "$INPUT" ]; then
  echo "[LỖI] Không tìm thấy file: $INPUT"
  exit 1
fi

command -v colab >/dev/null 2>&1 || { echo "[LỖI] Chưa có lệnh colab trong WSL. Chạy Cai-dat-Colab.cmd trước."; exit 1; }
command -v ffmpeg >/dev/null 2>&1 || { echo "[LỖI] Chưa có ffmpeg trong WSL. Chạy Cai-dat-Colab.cmd trước."; exit 1; }

if [ "$MODEL" != "large-v3-turbo" ] && [ "$MODEL" != "large-v3" ]; then
  echo "[LỖI] Model chỉ nhận large-v3-turbo hoặc large-v3, đã nhập: $MODEL"
  exit 1
fi

BASENAME="$(basename "$INPUT")"
STEM="${BASENAME%.*}"
OUT_DIR="$(dirname "$INPUT")/${STEM}_colab"
WORK="$(mktemp -d)"
SESSION="tmp-studio-$(date +%H%M%S)"
AUDIO_WSL="$WORK/audio.wav"
REMOTE_AUDIO="/content/audio.wav"
REMOTE_OUT="/content/out"

echo "Video:  $INPUT"
echo "Model:  $MODEL  |  GPU: $GPU  |  Phiên: $SESSION"
echo "Kết quả sẽ về: $OUT_DIR"
mkdir -p "$OUT_DIR"

cleanup() {
  echo "--- Dọn phiên Colab: $SESSION ---"
  colab stop -s "$SESSION" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

echo ""
echo "[1/7] Tách audio mono 16kHz (khớp TMP-Studio local)..."
ffmpeg -y -v error -i "$INPUT" -vn -ac 1 -ar 16000 -c:a pcm_s16le "$AUDIO_WSL"
ls -lh "$AUDIO_WSL"

echo ""
echo "[2/7] Mở máy GPU $GPU trên Colab (nếu hỏi đăng nhập Google thì làm theo trình duyệt)..."
colab new -s "$SESSION" --gpu "$GPU"

echo ""
echo "[3/7] Gửi audio lên máy Colab..."
colab upload -s "$SESSION" "$AUDIO_WSL" audio.wav

echo ""
echo "[4/7] Cài faster-whisper trên máy Colab (giữ av==13.0.0: av 19 lỗi với faster-whisper 1.2.1)..."
colab install -s "$SESSION" faster-whisper "av==13.0.0"

echo ""
echo "[5/7] Chạy phiên âm trên $GPU (video dài có thể mất vài phút, đừng tắt cửa sổ)..."
# Ghép 3 dòng tham số lên đầu bản copy của colab-transcribe.py rồi mới gửi:
# colab exec -f chỉ truyền nội dung file, không chắc có --env ở mọi bản CLI,
# nên cách chèn env này chạy được với mọi bản.
JOB="$WORK/job.py"
{
  echo "import os"
  echo "os.environ['COLAB_MODEL']='$MODEL'"
  echo "os.environ['COLAB_AUDIO']='$REMOTE_AUDIO'"
  echo "os.environ['COLAB_OUTDIR']='$REMOTE_OUT'"
  cat "$SCRIPT_DIR/colab-transcribe.py"
} > "$JOB"
colab exec -s "$SESSION" --timeout 0 -f "$JOB"

echo ""
echo "[6/7] Tải kết quả về máy..."
# Thử đường dẫn đầy đủ trước, nếu CLI hiểu đường dẫn tương đối thì thử lại.
for f in segments.json words.json transcript.srt meta.json; do
  if ! colab download -s "$SESSION" "$REMOTE_OUT/$f" "$OUT_DIR/$f" 2>/dev/null; then
    colab download -s "$SESSION" "out/$f" "$OUT_DIR/$f"
  fi
done

echo ""
echo "[7/7] Xong. Kiểm tra nhanh:"
ls -lh "$OUT_DIR"
if [ -f "$OUT_DIR/meta.json" ]; then cat "$OUT_DIR/meta.json"; fi
echo ""
echo "Bước tiếp theo (local, như cũ): đưa $OUT_DIR/segments.json + words.json"
echo "vào TMP-Studio để fuse với OCR rồi dịch và lồng tiếng."
trap - EXIT
cleanup
