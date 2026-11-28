#!/usr/bin/env bash
# Chạy phiên âm 1 file asr.wav (mono 16kHz, pipeline đã tách sẵn) trên GPU Colab.
# Được tmp_studio/asr_colab.py gọi từ Windows qua WSL. Không dùng cho video gốc
# (video gốc dùng phien-am-colab.sh, nó tự tách audio bằng ffmpeg trước).
#
# Cách dùng trong WSL:
#   bash run_colab_asr.sh <asr.wav> <large-v3-turbo|large-v3> <T4|L4|A100> <thư-mục-ra> <colab-transcribe.py>
#
# Luồng: colab new -> upload -> install -> exec --timeout 0 -> download -> stop.
# --timeout 0 vì timeout của CLI là giới hạn IM LẶNG (mặc định 30 giây không
# có output là ngắt); video dài có lúc model im hơi lâu.
set -euo pipefail

WAV_WSL="${1:?thieu file asr.wav}"
MODEL="${2:-large-v3-turbo}"
GPU="${3:-T4}"
OUT_WSL="${4:?thieu thu muc ra}"
TRANSCRIBE_PY="${5:?thieu colab-transcribe.py}"

command -v colab >/dev/null 2>&1 || { echo "[LOI] Chua co lenh colab trong WSL. Chay Cai-dat-Colab.cmd truoc."; exit 1; }
[ -f "$WAV_WSL" ] || { echo "[LOI] Khong tim thay file audio: $WAV_WSL"; exit 1; }
[ -f "$TRANSCRIBE_PY" ] || { echo "[LOI] Khong tim thay colab-transcribe.py: $TRANSCRIBE_PY"; exit 1; }
mkdir -p "$OUT_WSL"

SESSION="tmp-studio-colab-$(date +%H%M%S)"
REMOTE_AUDIO="/content/audio.wav"
REMOTE_OUT="/content/out"

cleanup() {
  colab stop -s "$SESSION" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "[1/6] Mo may GPU $GPU tren Colab (phien $SESSION)..."
colab new -s "$SESSION" --gpu "$GPU"

echo "[2/6] Gui audio len may Colab..."
colab upload -s "$SESSION" "$WAV_WSL" audio.wav

echo "[3/6] Cai faster-whisper tren may Colab (giu av==13.0.0: av 19 loi voi faster-whisper 1.2.1)..."
colab install -s "$SESSION" faster-whisper "av==13.0.0"

echo "[4/6] Chay phien am tren $GPU (video dai co the mat vai phut)..."
WORK="$(mktemp -d)"
JOB="$WORK/job.py"
{
  echo "import os"
  echo "os.environ['COLAB_MODEL']='$MODEL'"
  echo "os.environ['COLAB_AUDIO']='$REMOTE_AUDIO'"
  echo "os.environ['COLAB_OUTDIR']='$REMOTE_OUT'"
  cat "$TRANSCRIBE_PY"
} > "$JOB"
colab exec -s "$SESSION" --timeout 0 -f "$JOB"
rm -rf "$WORK"

echo "[5/6] Tai ket qua ve..."
for f in segments.json words.json transcript.srt meta.json; do
  if ! colab download -s "$SESSION" "$REMOTE_OUT/$f" "$OUT_WSL/$f" 2>/dev/null; then
    colab download -s "$SESSION" "out/$f" "$OUT_WSL/$f"
  fi
done

echo "[6/6] Xong."
ls -lh "$OUT_WSL"
trap - EXIT
cleanup
