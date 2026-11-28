# -*- coding: utf-8 -*-
"""
Chạy trên máy GPU Colab (T4/L4/A100) qua `colab exec -f`.

Việc của file này: chỉ phiên âm (ASR) bằng faster-whisper, rồi ghi ra
  - segments.json : [{text, start, end, words: [{word, start, end}], src: "asr"}]
  - words.json    : [{word, start, end}, ...]  (phẳng, để TMP-Studio local fuse với OCR)
  - transcript.srt: phụ đề để Thiên đọc kiểm tra nhanh
  - meta.json     : model, GPU, thời lượng, số câu / số từ

Không dịch, không lồng tiếng ở đây. Dịch + lồng tiếng vẫn chạy local
trong TMP-Studio như cũ, lấy segments.json / words.json này làm đầu vào.

Tham số qua biến môi trường (phien-am-colab.sh tự chèn 3 dòng này lên đầu
bản copy của file trước khi gửi lên Colab, nên không cần --env của CLI):
  COLAB_MODEL  : large-v3-turbo (mặc định) hoặc large-v3
  COLAB_AUDIO  : đường dẫn file wav trên máy Colab, mặc định /content/audio.wav
  COLAB_OUTDIR : thư mục ghi kết quả trên máy Colab, mặc định /content/out

Khớp với TMP-Studio local (đọc từ code repo ngày 2026-11-25):
  faster-whisper, tiếng Trung (zh), beam_size=5, VAD bật
  (min_silence_duration_ms=300), word_timestamps=True,
  condition_on_previous_text=False, audio mono 16kHz.
  Trên T4 dùng compute_type="float16" — T4 hỗ trợ FP16 tốt, khác với
  GT 1030 2GB ở nhà Thiên (không có FP16 hiệu quả nên large-v3 rớt int8).
"""

import json
import os
import sys
import time
from pathlib import Path


def log(msg):
    print(msg, flush=True)


def format_srt_time(seconds):
    """0.0 -> '00:00:00,000'. Dùng cho file .srt."""
    total_ms = int(round(float(seconds) * 1000))
    h, rem = divmod(total_ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def write_srt(segments, path):
    lines = []
    for i, seg in enumerate(segments, start=1):
        lines.append(str(i))
        lines.append(
            "%s --> %s" % (format_srt_time(seg["start"]), format_srt_time(seg["end"]))
        )
        lines.append(seg["text"])
        lines.append("")
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def main():
    model_name = os.environ.get("COLAB_MODEL", "large-v3-turbo").strip() or "large-v3-turbo"
    audio_path = os.environ.get("COLAB_AUDIO", "/content/audio.wav").strip() or "/content/audio.wav"
    outdir = Path(os.environ.get("COLAB_OUTDIR", "/content/out").strip() or "/content/out")
    outdir.mkdir(parents=True, exist_ok=True)

    if not Path(audio_path).is_file():
        log("[LOI] Khong tim thay file audio tren may Colab: %s" % audio_path)
        return 2

    log("[1/4] Kiem tra GPU...")
    try:
        import torch

        log("  CUDA: %s" % torch.cuda.is_available())
        if torch.cuda.is_available():
            log("  GPU: %s" % torch.cuda.get_device_name(0))
    except Exception as exc:  # torch chua cai thi faster-whisper se bao loi sau
        log("  Khong doc duoc torch: %s" % exc)

    log("[2/4] Nap model Whisper: %s (lan dau tai khoang 1,6 GB turbo / 3 GB large-v3)..." % model_name)
    t0 = time.time()
    try:
        from faster_whisper import WhisperModel
    except Exception as exc:
        log("[LOI] Chua cai faster-whisper tren may Colab: %s" % exc)
        log("      phien-am-colab.sh phai chay `colab install -s <phien> faster-whisper av==13.0.0` truoc.")
        return 3

    # float16 tren T4: vua VRAM, nhanh, chinh xac nhu local dung FP32 tren CPU.
    model = WhisperModel(model_name, device="cuda", compute_type="float16")
    log("  Nap model xong sau %.1f giay." % (time.time() - t0))

    log("[3/4] Dang phien am: %s" % audio_path)
    log("  (in tien trinh deu dan de CLI khong ngat vi im lang qua lau)")
    segments_iter, info = model.transcribe(
        audio_path,
        language="zh",
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300},
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    log("  Ngon ngu: %s, thoi luong audio: %.1f giay" % (info.language, info.duration))

    segments = []
    words_flat = []
    n = 0
    for seg in segments_iter:
        n += 1
        words = []
        for w in seg.words or []:
            # faster-whisper dung thuoc tinh .word (khong phai .text)
            item = {
                "word": w.word,
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
            }
            words.append(item)
            words_flat.append(item)
        segments.append(
            {
                "text": seg.text.strip(),
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "words": words,
                "src": "asr",
            }
        )
        if n % 20 == 0:
            log("  ... da nghe xong %d cau, toi %.1f giay" % (n, seg.end))

    log("[4/4] Ghi ket qua vao %s ..." % outdir)
    (outdir / "segments.json").write_text(
        json.dumps(segments, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (outdir / "words.json").write_text(
        json.dumps(words_flat, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_srt(segments, outdir / "transcript.srt")

    gpu_name = ""
    try:
        import torch

        if torch.cuda.is_available():
            gpu_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    meta = {
        "tool": "TMP Studio Colab",
        "model": model_name,
        "language": "zh",
        "device": "cuda",
        "gpu": gpu_name,
        "compute_type": "float16",
        "beam_size": 5,
        "vad_min_silence_ms": 300,
        "audio": audio_path,
        "duration_sec": round(float(info.duration), 3),
        "n_segments": len(segments),
        "n_words": len(words_flat),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    (outdir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    log("XONG: %d cau, %d tu, %.1f giay audio, lam trong %.1f giay." % (
        len(segments), len(words_flat), float(info.duration), time.time() - t0
    ))
    log("File: segments.json, words.json, transcript.srt, meta.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
