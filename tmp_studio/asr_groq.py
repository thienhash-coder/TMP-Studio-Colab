"""Nhận dạng giọng nói tiếng Trung qua API Groq (TMP Studio Colab).

Đây là backend thay thế cho faster-whisper local trong ``tmp_studio/asr.py``
và cho backend Colab trong ``tmp_studio/asr_colab.py``. Nó có cùng chữ ký
và cùng kiểu trả về với ``asr.transcribe_words`` nên pipeline không cần
sửa gì khác:

    words = transcribe_words_groq(job / "asr.wav", cfg.asr)
    # -> [(start, end, word, brk), ...]
    #    brk 2 = hết đoạn Whisper, 1 = ranh giới cụm từ, 0 = tiếp tục
    # Sau đó pipeline ghi words.json, rồi fuse(words, ocr_events)
    # hoặc resegment(words, cfg.asr) như cũ, rồi dịch + lồng tiếng local.

Luồng chạy — chỉ HTTP thuần từ Python trên Windows, KHÔNG cần WSL,
không cần Linux, không cần cài thêm gì ngoài Python chuẩn:

  POST https://api.groq.com/openai/v1/audio/transcriptions
  (multipart: file, model=whisper-large-v3-turbo, language=zh,
   response_format=verbose_json, timestamp_granularities[]=word)
  Header: Authorization: Bearer <GROQ_API_KEY>

Giới hạn gói miễn phí (theo tài liệu Groq): tối đa 25 MB / request,
20 request / phút, 2000 request / ngày. WAV 16kHz mono ~1,9 MB/phút
nên audio dài hơn ~10 phút được cắt thành từng đoạn 10 phút bằng ffmpeg
rồi gửi từng đoạn; giờ từng từ được cộng thêm giờ bắt đầu của đoạn đó.

API key: lấy từ cfg.asr.groq_api_key, nếu trống thì từ biến môi trường
GROQ_API_KEY. Tạo key miễn phí tại https://console.groq.com/keys
(không cần thẻ). Không có key thì TỰ RƠI VỀ nhận dạng local
(faster-whisper trên máy, hàm asr.transcribe_words) và ghi cảnh báo
vào log — theo yêu cầu của Thiên 2026-11-29: tool vẫn chạy được khi
chưa dán key. Lưu ý: trên máy GT 1030 2GB, large-v3 local chạy int8
gần như điếc, nên muốn nhận dạng chuẩn thì dán key Groq vào Cài đặt.
Key sai (401) hay lỗi mạng vẫn báo lỗi như cũ, không rơi về local.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

from .util import check_cancel, ffmpeg, log, progress

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODELS = ("whisper-large-v3-turbo", "whisper-large-v3")
# Config local luu ten model ngan ("large-v3-turbo"); Groq API can ten day du.
_GROQ_MODEL_ALIASES = {
    "large-v3-turbo": "whisper-large-v3-turbo",
    "large-v3": "whisper-large-v3",
    "whisper-large-v3-turbo": "whisper-large-v3-turbo",
    "whisper-large-v3": "whisper-large-v3",
}
# WAV 16kHz mono 16-bit ~32.000 byte/giây: 600 giây ~19,2 MB < 25 MB.
MAX_CHUNK_SECONDS = 600.0
MAX_ATTEMPTS = 5            # 1 lần gửi + 4 lần thử lại khi 429 / lỗi mạng
REQUEST_TIMEOUT = 300       # giây cho 1 request (Groq chạy ~200x thời gian thật)


def _cfg_get(acfg, key, default):
    """cfg.asr là dict cho phép truy cập kiểu thuộc tính; đọc an toàn cả 2 kiểu."""
    try:
        val = acfg.get(key, default)
    except AttributeError:
        val = getattr(acfg, key, default)
    return default if val in (None, "") else val


def available(acfg=None) -> bool:
    """Đã có Groq API key để chạy backend này chưa (config hoặc biến môi trường)."""
    try:
        return bool(_api_key(acfg))
    except RuntimeError:
        return False


def _api_key(acfg=None) -> str:
    key = ""
    if acfg is not None:
        key = _cfg_get(acfg, "groq_api_key", "") or ""
    if not key:
        key = os.environ.get("GROQ_API_KEY", "") or ""
    if not key:
        raise RuntimeError(
            "Chưa có Groq API key. Tạo key miễn phí tại "
            "https://console.groq.com/keys (không cần thẻ), rồi dán vào "
            "config.yaml ở mục asr.groq_api_key (hoặc đặt biến môi trường "
            "GROQ_API_KEY), sau đó chạy lại."
        )
    return key.strip()


def _audio_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _chunk_wav(wav_path: Path, tmpdir: Path) -> list[tuple[Path, float]]:
    """Cắt asr.wav thành từng đoạn <= 10 phút bằng ffmpeg, trả về [(file, giờ bắt đầu)]."""
    total = _audio_duration(wav_path)
    if total <= MAX_CHUNK_SECONDS:
        return [(wav_path, 0.0)]
    chunks: list[tuple[Path, float]] = []
    n = int(total // MAX_CHUNK_SECONDS) + 1
    for i in range(n):
        start = i * MAX_CHUNK_SECONDS
        dur = min(MAX_CHUNK_SECONDS, total - start)
        if dur <= 0:
            break
        chunk = tmpdir / f"chunk_{i:03d}.wav"
        ffmpeg(["-i", str(wav_path), "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
                "-ac", "1", "-ar", "16000", str(chunk)])
        chunks.append((chunk, start))
    return chunks


def _encode_multipart(fields: list[tuple[str, str]], file_path: Path) -> tuple[bytes, str]:
    boundary = "----tmpstudio" + uuid.uuid4().hex
    body = bytearray()
    for name, value in fields:
        body += (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        ).encode("utf-8")
    body += (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        "Content-Type: audio/wav\r\n\r\n"
    ).encode("utf-8")
    body += file_path.read_bytes()
    body += f"\r\n--{boundary}--\r\n".encode("utf-8")
    return bytes(body), boundary


def _post_transcription(chunk_path: Path, api_key: str, model: str,
                        language: str, prompt: str) -> dict:
    """Gửi 1 đoạn audio lên Groq, thử lại với backoff khi 429 / lỗi 5xx / lỗi mạng."""
    fields = [
        ("model", model),
        ("language", language),
        ("response_format", "verbose_json"),
        ("timestamp_granularities[]", "word"),
        ("timestamp_granularities[]", "segment"),
    ]
    if prompt:
        fields.append(("prompt", prompt))
    body, boundary = _encode_multipart(fields, chunk_path)
    req = urllib.request.Request(
        GROQ_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            # Cloudflare dung truoc API Groq chan request co User-Agent
            # mac dinh cua Python ("Python-urllib/...") voi loi 1010;
            # gui kem User-Agent cua trinh duyet de khong bi chan.
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
        },
        method="POST",
    )
    last_err: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        check_cancel()
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            if e.code == 401:
                raise RuntimeError(
                    "Groq API key không đúng hoặc đã bị thu hồi (HTTP 401). "
                    "Tạo key mới tại https://console.groq.com/keys rồi dán lại "
                    f"vào config.yaml (asr.groq_api_key). ({detail})"
                ) from e
            if e.code == 403:
                raise RuntimeError(
                    "Groq từ chối kết nối (HTTP 403, thường là Cloudflare chặn). "
                    "Kiểm tra lại API key trong Cài đặt, rồi chạy lại job này. "
                    f"({detail})"
                ) from e
            retryable = e.code == 429 or e.code >= 500
            if not retryable or attempt == MAX_ATTEMPTS - 1:
                raise RuntimeError(
                    f"Groq trả lỗi HTTP {e.code}. Chạy lại job này; nếu vẫn lỗi "
                    f"thì kiểm tra key và hạn mức miễn phí (20 request/phút, "
                    f"2000 request/ngày). ({detail})"
                ) from e
            last_err = e
            retry_after = e.headers.get("Retry-After") if e.headers else None
            wait = float(retry_after) if retry_after else min(2 ** attempt, 30)
            log("asr", f"Groq giới hạn tần suất (HTTP {e.code}), chờ {wait:.0f}s rồi gửi lại...")
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            if attempt == MAX_ATTEMPTS - 1:
                raise RuntimeError(
                    f"Không gọi được API Groq sau {MAX_ATTEMPTS} lần thử "
                    f"(lỗi mạng: {e}). Kiểm tra mạng rồi chạy lại."
                ) from e
            last_err = e
            wait = min(2 ** attempt, 30)
            log("asr", f"Lỗi mạng khi gọi Groq, chờ {wait:.0f}s rồi gửi lại... ({e})")
            time.sleep(wait)
    raise RuntimeError(f"Không gọi được API Groq: {last_err}")


def _words_with_brk(payload: dict, offset: float, total: float) -> list[tuple]:
    """Đổi verbose_json của Groq thành danh sách từ như asr.transcribe_words.

    brk theo đúng asr.py: từ cuối mỗi đoạn Whisper là 2, từ mà từ sau nó
    bắt đầu bằng dấu cách là 1, còn lại là 0. Chữ Trung thường không có
    dấu cách nên hầu hết brk là 0, chỉ ngắt ở cuối đoạn — đúng như local.
    offset = giờ bắt đầu của đoạn audio này trong file gốc (0 nếu không cắt).
    """
    words_raw = payload.get("words") or []
    segments = payload.get("segments") or []
    words: list[tuple] = []
    if words_raw:
        # Từ cuối đoạn = từ mà giờ kết thúc trùng giờ kết thúc của 1 đoạn
        # (giờ đoạn cũng phải cộng offset như giờ từ, nếu không đoạn sau
        # khi cắt audio sẽ không bao giờ nhận ra từ cuối đoạn).
        # Gio ket thuc that cua Groq lech nhau vai chuc ms giua tu va doan
        # (vi du tu ket thuc 14.08, doan ket thuc 14.10) nen so sanh
        # dung sai so 0.05 giay thay vi doi khop tuyet doi.
        seg_ends = [round(float(s["end"]) + offset, 3) for s in segments
                    if isinstance(s, dict) and "end" in s]
        for j, w in enumerate(words_raw):
            text = (w.get("word") or "")
            if not text.strip():
                continue
            start = float(w["start"]) + offset
            end = float(w["end"]) + offset
            if total and start >= total - 0.15:
                continue
            end = min(end, total) if total else end
            if any(abs(round(end, 3) - se) <= 0.05 for se in seg_ends):
                brk = 2
            elif j + 1 < len(words_raw) and str(words_raw[j + 1].get("word") or "").startswith(" "):
                brk = 1
            else:
                brk = 0
            words.append((round(start, 3), round(end, 3), text, brk))
        words.sort(key=lambda t: t[0])
        return words
    # Không có giờ từng từ: chia giờ theo chữ trong từng đoạn (như asr.py).
    from .asr import _spread_words
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        s_start = float(seg["start"]) + offset
        s_end = float(seg["end"]) + offset
        if total and s_start >= total - 0.15:
            continue
        s_end = min(s_end, total) if total else s_end
        spread = _spread_words(text, s_start, s_end)
        for k, (a, b, t) in enumerate(spread):
            words.append((round(a, 3), round(b, 3), t, 2 if k == len(spread) - 1 else 0))
    words.sort(key=lambda t: t[0])
    return words


def transcribe_words_groq(wav16k: str | Path, acfg) -> list[tuple]:
    """Thay thế trực tiếp cho asr.transcribe_words khi cfg.asr.backend == "groq"."""
    wav_path = Path(wav16k)
    if not wav_path.is_file():
        raise RuntimeError(f"Không tìm thấy file audio để gửi lên Groq: {wav_path}")
    check_cancel()

    # Chưa có key thì rơi về nhận dạng local thay vì báo lỗi dừng job:
    # kiểm tra key TRƯỚC khi kiểm tra model để mọi cấu hình model đều
    # rơi về được. Key sai (401) hay lỗi mạng vẫn báo lỗi như cũ.
    try:
        api_key = _api_key(acfg)
    except RuntimeError:
        log("asr", "Không có Groq API key — chuyển sang nhận dạng local "
                   "trên máy (chậm hơn; model large-v3 trên card yếu có thể "
                   "kém chính xác). Dán key vào Cài đặt › API key Groq để dùng lại Groq.")
        from .asr import transcribe_words
        return transcribe_words(wav16k, acfg)

    model = _cfg_get(acfg, "model", "large-v3-turbo")
    model = _GROQ_MODEL_ALIASES.get(model, model)
    if model not in GROQ_MODELS:
        raise RuntimeError(
            f"Backend Groq chỉ nhận model whisper-large-v3-turbo hoặc "
            f"whisper-large-v3, đã cấu hình: {model}"
        )
    language = _cfg_get(acfg, "language", "zh")
    prompt = _cfg_get(acfg, "initial_prompt", "")

    total = _audio_duration(wav_path)
    log("asr", f"Nhận dạng qua Groq API: model {model}, audio {total:.1f} giây")
    progress("asr", None)

    words: list[tuple] = []
    with tempfile.TemporaryDirectory(prefix="groq_asr_") as tmp:
        chunks = _chunk_wav(wav_path, Path(tmp))
        if len(chunks) > 1:
            log("asr", f"Audio dài, cắt thành {len(chunks)} đoạn <= 10 phút (giới hạn 25 MB/request)")
        for i, (chunk_path, offset) in enumerate(chunks):
            check_cancel()
            log("asr", f"[groq] Gửi đoạn {i + 1}/{len(chunks)} ({offset:.0f}s–{offset + MAX_CHUNK_SECONDS:.0f}s)...")
            payload = _post_transcription(chunk_path, api_key, model, language, prompt)
            words.extend(_words_with_brk(payload, offset, total))
            progress("asr", (i + 1) / len(chunks))
    if not words:
        raise RuntimeError("Groq trả về 0 từ — video này có thể không có lời thoại, hoặc audio gửi lên bị rỗng.")
    log("asr", f"Groq / {model}: {len(words)} từ")
    return words
