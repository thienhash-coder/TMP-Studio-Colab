"""Nhận dạng giọng nói tiếng Trung trên GPU Google Colab (TMP Studio Colab).

Đây là backend thay thế cho faster-whisper local trong ``tmp_studio/asr.py``.
Nó có cùng chữ ký và cùng kiểu trả về với ``asr.transcribe_words`` nên
pipeline không cần sửa gì khác:

    words = transcribe_words_colab(job / "asr.wav", cfg.asr)
    # -> [(start, end, word, brk), ...]
    #    brk 2 = hết đoạn Whisper, 1 = ranh giới cụm từ, 0 = tiếp tục
    # Sau đó pipeline ghi words.json, rồi fuse(words, ocr_events)
    # hoặc resegment(words, cfg.asr) như cũ, rồi dịch + lồng tiếng local.

Luồng chạy (đã kiểm chứng trong tài liệu chính thức của google-colab-cli):
  Windows (TMP Studio Colab) -> wsl -> run_colab_asr.sh trong WSL
    -> colab new -s <phiên> --gpu T4
    -> colab upload asr.wav
    -> colab install faster-whisper av==13.0.0
    -> colab exec --timeout 0 -f job.py   (job.py = colab-transcribe.py
       với 3 dòng biến môi trường chèn lên đầu)
    -> colab download segments.json / words.json / transcript.srt / meta.json
    -> colab stop

Không dùng ``colab run``: nó chỉ gửi script lên rồi tự tắt máy, không có
cơ chế upload audio lên trước và download kết quả về sau.

Nếu Colab lỗi thì KHÔNG tự rơi về local: trên máy GT 1030 2GB, large-v3
local chạy int8 gần như điếc, rơi về im lặng sẽ cho kết quả sai mà Thiên
không biết vì sao. Lỗi được báo rõ để Thiên chạy lại hoặc đổi GPU.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import wave
from pathlib import Path

from .util import check_cancel, log, progress


def _cfg_get(acfg, key, default):
    """cfg.asr là dict cho phép truy cập kiểu thuộc tính; đọc an toàn cả 2 kiểu."""
    try:
        val = acfg.get(key, default)
    except AttributeError:
        val = getattr(acfg, key, default)
    return default if val in (None, "") else val


def available() -> bool:
    """Máy này có đủ điều kiện chạy backend Colab không (Windows + WSL + colab CLI)."""
    if os.name != "nt":
        return False
    if not shutil.which("wsl"):
        return False
    r = subprocess.run(
        ["wsl", "-d", "Ubuntu", "--", "command", "-v", "colab"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return r.returncode == 0 and bool(r.stdout.strip())


def _wsl_path(win_path: str | Path) -> str:
    r = subprocess.run(
        ["wsl", "wslpath", str(win_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        raise RuntimeError(f"Không đổi được đường dẫn sang WSL: {win_path} ({r.stderr.strip()[:200]})")
    return r.stdout.strip()


def _audio_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _words_with_brk(segments: list[dict], total: float) -> list[tuple]:
    """Đổi segments.json của Colab thành danh sách từ như asr.transcribe_words.

    brk theo đúng asr.py: từ cuối mỗi đoạn Whisper là 2, từ mà từ sau nó
    bắt đầu bằng dấu cách là 1, còn lại là 0. Chữ Trung thường không có
    dấu cách nên hầu hết brk là 0, chỉ ngắt ở cuối đoạn — đúng như local.
    """
    words: list[tuple] = []
    for seg in segments:
        ws = seg.get("words") or []
        for j, w in enumerate(ws):
            text = (w.get("word") or "")
            if not text.strip():
                continue
            start, end = float(w["start"]), float(w["end"])
            if total and start >= total - 0.15:
                continue
            end = min(end, total) if total else end
            if j == len(ws) - 1:
                brk = 2
            elif j + 1 < len(ws) and str(ws[j + 1].get("word") or "").startswith(" "):
                brk = 1
            else:
                brk = 0
            words.append((round(start, 3), round(end, 3), text, brk))
    return words


def transcribe_words_colab(wav16k: str | Path, acfg) -> list[tuple]:
    """Thay thế trực tiếp cho asr.transcribe_words khi cfg.asr.backend == "colab"."""
    wav_path = Path(wav16k)
    if not wav_path.is_file():
        raise RuntimeError(f"Không tìm thấy file audio để gửi lên Colab: {wav_path}")
    check_cancel()

    model = _cfg_get(acfg, "model", "large-v3-turbo")
    gpu = _cfg_get(acfg, "colab_gpu", "T4")
    if model not in ("large-v3-turbo", "large-v3"):
        raise RuntimeError(f"Backend Colab chỉ nhận model large-v3-turbo hoặc large-v3, đã cấu hình: {model}")

    tool_dir = Path(__file__).resolve().parent
    script_wsl = _wsl_path(tool_dir / "colab" / "run_colab_asr.sh")
    transcribe_wsl = _wsl_path(tool_dir / "colab" / "colab-transcribe.py")
    wav_wsl = _wsl_path(wav_path)
    out_dir = wav_path.parent / "colab_asr"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_wsl = _wsl_path(out_dir)
    total = _audio_duration(wav_path)

    log("asr", f"Nhận dạng trên Colab: model {model}, GPU {gpu}, audio {total:.1f} giây")
    log("asr", "Nếu hỏi đăng nhập Google thì mở Ubuntu chạy 'colab new' rồi đăng nhập 1 lần.")
    progress("asr", None)

    cmd = ["wsl", "-d", "Ubuntu", "--", "bash", script_wsl, wav_wsl, model, gpu, out_wsl, transcribe_wsl]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    tail: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip("\n")
        if line.strip():
            tail.append(line)
            if len(tail) > 30:
                tail.pop(0)
            log("asr", f"[colab] {line[:300]}")
        check_cancel()
    rc = proc.wait()
    if rc != 0:
        hint = ("Chạy lại job này; nếu vẫn lỗi thì mở Ubuntu kiểm tra "
                "'colab new --gpu T4' (có thể hết GPU hoặc token Google hết hạn), "
                "hoặc chạy 'Cai-dat-Colab.cmd' để cài lại CLI.")
        raise RuntimeError(
            f"Nhận dạng trên Colab thất bại (mã {rc}). {hint}\n"
            + "\n".join(tail[-10:])
        )

    seg_path = out_dir / "segments.json"
    if not seg_path.is_file():
        raise RuntimeError(f"Colab chạy xong nhưng không có segments.json trong {out_dir} — xem transcript.srt/meta.json trong đó để chẩn đoán.")
    segments = json.loads(seg_path.read_text(encoding="utf-8"))
    words = _words_with_brk(segments, total)
    if not words:
        raise RuntimeError("Colab trả về 0 từ — video này có thể không có lời thoại, hoặc audio gửi lên bị rỗng.")
    log("asr", f"Colab {gpu} / {model}: {len(words)} từ, {len(segments)} câu")
    return words
