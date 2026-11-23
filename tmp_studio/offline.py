"""Dịch offline: model Hy-MT (Tencent, Apache-2.0) chạy qua Ollama ngay trên máy.

Không cần API key, không cần mạng khi dịch, câu thoại không rời khỏi máy. Model 1,1 GB, cần khoảng 1,3 GB VRAM
(không có GPU thì Ollama tự chạy bằng CPU, chậm hơn).

Ghi chú đã kiểm chứng trên Ollama 0.40:
  - Mẫu hội thoại Ollama tự sinh cho GGUF này bị hỏng (làm mất câu cần dịch) -> phải gọi raw với đúng mẫu của hãng.
  - temperature 0.3 ổn định hơn mức 0.7 hãng gợi ý: bớt hẳn lỗi dịch nhầm tên món.
  - Không mồi bằng các câu vừa dịch (kể cả qua mẫu "tham khảo"): model chép lại câu cũ vào câu mới.
  - Không kèm câu bên cạnh cho câu ngắn: 3/10 câu bị dịch lẫn cả câu bên cạnh. Câu chỉ có một từ xưng hô thì tra bảng.
  - Bản 7B (4,6 GB) không dùng được: tràn VRAM 6 GB và kết quả lẫn ký tự rác. qwen3:4b không dịch tốt hơn 1.8B
    (sót chữ Trung, sai tên món) và không đủ sức chọn đoạn hay để cắt clip (tự bịa số liệu).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .util import log

MODEL = "hf.co/tencent/Hy-MT2-1.8B-GGUF:Q4_K_M"
MODEL_MB = 1130
INSTALL_MB = 3300            # Ollama sau khi cài trên Windows
_BOS, _USER, _ASST = "<｜hy_begin▁of▁sentence｜>", "<｜hy_User｜>", "<｜hy_Assistant｜>"
_start_lock = threading.Lock()


def host() -> str:
    h = (os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434").strip().rstrip("/")
    h = h.replace("0.0.0.0", "127.0.0.1")
    return h if h.startswith("http") else "http://" + h


# Ollama chạy trên chính máy này: không đi qua proxy hệ thống (hay gặp khi bật VPN), nếu không sẽ tưởng Ollama chưa chạy
_local = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _call(path: str, body: dict | None = None, timeout: float = 5.0) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(host() + path, data, {"Content-Type": "application/json"})
    with _local.open(req, timeout=timeout) as r:
        return json.load(r)


def find_exe() -> str | None:
    """Trình cài của Ollama cập nhật PATH nhưng cửa sổ đang mở chưa thấy -> tìm cả chỗ cài mặc định."""
    p = shutil.which("ollama")
    if p:
        return p
    local = os.environ.get("LOCALAPPDATA")
    if local:
        f = Path(local, "Programs", "Ollama", "ollama.exe")
        if f.exists():
            return str(f)
    return None


def is_running() -> bool:
    try:
        return bool(_call("/api/version", timeout=1.5).get("version"))
    except (OSError, ValueError):
        return False


def start(wait: float = 30.0) -> bool:
    """Bật dịch vụ Ollama nếu đang tắt (chạy ẩn, không mở cửa sổ)."""
    if is_running():
        return True
    exe = find_exe()
    if not exe:
        return False
    with _start_lock:
        if is_running():
            return True
        flags = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if os.name == "nt" else 0
        subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags)
        end = time.time() + wait
        while time.time() < end:
            if is_running():
                return True
            time.sleep(0.4)
    return False


def _models_dir() -> Path:
    custom = os.environ.get("OLLAMA_MODELS")
    return Path(custom) if custom else Path.home() / ".ollama" / "models"


def has_model(model: str | None = None) -> bool:
    """Đọc thẳng manifest trên đĩa để biết đã tải chưa, không cần bật dịch vụ."""
    name, _, tag = (model or MODEL).partition(":")
    parts = name.split("/")
    if len(parts) == 1:
        parts = ["registry.ollama.ai", "library", parts[0]]
    elif len(parts) == 2:
        parts = ["registry.ollama.ai", *parts]
    return _models_dir().joinpath("manifests", *parts, tag or "latest").exists()


def ready(model: str | None = None) -> bool:
    return bool(find_exe() or is_running()) and has_model(model)


def status(model: str | None = None) -> dict:
    return {"installed": bool(find_exe()) or is_running(), "running": is_running(), "model": model or MODEL,
            "has_model": has_model(model), "ready": ready(model), "winget": bool(shutil.which("winget")),
            "install_mb": INSTALL_MB, "model_mb": MODEL_MB}


def generate(prompt: str, model: str | None = None, temperature: float = 0.3, max_tokens: int = 256,
             timeout: float = 300.0) -> str:
    body = {"model": model or MODEL, "stream": False, "raw": True, "keep_alive": "45s",
            "prompt": _BOS + _USER + prompt + _ASST,
            "options": {"temperature": temperature, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05,
                        "num_ctx": 2048, "num_predict": max_tokens}}
    return (_call("/api/generate", body, timeout=timeout).get("response") or "").strip()


# --------------------------------------------------------------------------- dịch

MT_LANG = {"vi": "越南语", "en": "英语", "th": "泰语", "id": "印尼语", "ko": "韩语", "ja": "日语"}
_CJK = re.compile(r"[一-鿿]")
_LEAK = re.compile(r"(phong cách|kết quả dịch|văn bản|đầu ra)", re.IGNORECASE)
_VAN_WORDS = {
    "một trăm": "một triệu", "năm mươi": "năm trăm nghìn", "ba mươi": "ba trăm nghìn", "hai mươi": "hai trăm nghìn",
    "mười": "một trăm nghìn", "chín": "chín mươi nghìn", "tám": "tám mươi nghìn", "bảy": "bảy mươi nghìn",
    "sáu": "sáu mươi nghìn", "năm": "năm mươi nghìn", "bốn": "bốn mươi nghìn", "ba": "ba mươi nghìn",
    "hai": "hai mươi nghìn", "một": "mười nghìn",
}
_VAN_RE = re.compile(r"(?<!\w)(" + "|".join(_VAN_WORDS) + r")\s+vạn(?!\w)", re.IGNORECASE)
_VAN_NUM = re.compile(r"(?<![\d.,])(\d+)\s*vạn(?!\w)", re.IGNORECASE)


def vi_numbers(text: str) -> str:
    """Model hay giữ đơn vị 万 thành "vạn" -> đổi về cách nói người Việt quen: mười vạn = một trăm nghìn."""
    def num(m: re.Match) -> str:
        n = int(m.group(1)) * 10
        return f"{n // 1000} triệu" if n >= 1000 and n % 1000 == 0 else f"{n} nghìn"

    return _VAN_NUM.sub(num, _VAN_RE.sub(lambda m: _VAN_WORDS[m.group(1).lower()], text))


# câu chỉ có một từ gọi nhau: dịch rời thì ra nghĩa từ điển (老板 -> "Chủ doanh nghiệp"), trong khi đây là lời gọi
ADDRESS_VI = {"老板": "Ông chủ ơi", "兄弟": "Anh bạn ơi", "大哥": "Đại ca", "哥": "Anh ơi", "姐": "Chị ơi", "大姐": "Chị ơi",
              "妈": "Mẹ ơi", "爸": "Bố ơi", "老公": "Anh ơi", "老婆": "Em ơi", "师傅": "Bác ơi", "帅哥": "Anh đẹp trai ơi",
              "美女": "Người đẹp ơi", "小姐": "Cô ơi", "先生": "Thưa anh", "老师": "Thưa thầy"}


def address_word(text: str, lang: str) -> str:
    if lang != "vi":
        return ""
    return ADDRESS_VI.get(re.sub(r"[\W_]+", "", text), "")


def task_prompt(text: str, lang: str, glossary: dict | None = None) -> str:
    name = MT_LANG.get(lang, lang)
    used = {k: v for k, v in (glossary or {}).items() if k and v and k in text}
    head = ""
    if used:     # chỉ đưa thuật ngữ thực sự có trong câu, đưa dư model sẽ chép vào câu không liên quan
        head = "参考下面的翻译：\n" + "".join(f"{k} 翻译成 {v}\n" for k, v in used.items()) + "\n"
    return f"{head}将以下文本翻译为{name}，注意只需要输出翻译后的结果，不要额外解释：\n\n{text}"


def short_prompt(text: str, lang: str) -> str:
    return (f"请将以下文本翻译为{MT_LANG.get(lang, lang)}。\n"
            f"注意翻译的风格要严格符合【简短、口语化】，只需要输出翻译后的结果。\n\n{text}")


def clean_output(text: str, lang: str) -> str:
    t = text.strip().strip('"“”').strip()
    t = re.sub(r"\s*\n+\s*", " ", t)
    return vi_numbers(t) if lang == "vi" else t


def looks_broken(out: str, src: str) -> bool:
    """Bản dịch còn chữ Trung, lộ câu lệnh, hoặc dài bất thường so với câu gốc."""
    return (not out or bool(_CJK.search(out)) or bool(_LEAK.search(out))
            or len(out) > max(90, len(src) * 9))


# --------------------------------------------------------------------------- cài đặt, có tiến độ, hủy được

class SetupState:
    """Trạng thái một lượt cài cho trang Cài đặt hỏi lại."""

    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.cancel = threading.Event()
        self.proc: subprocess.Popen | None = None
        self.data = {"step": "", "message": "", "progress": None, "error": "", "done": False}

    def set(self, **kw) -> None:
        with self.lock:
            self.data.update(kw)

    def view(self) -> dict:
        with self.lock:
            return dict(self.data, running=self.running)


SETUP = SetupState()


def _install(state: SetupState) -> None:
    if not shutil.which("winget"):
        raise RuntimeError("Máy này chưa có winget. Tải Ollama tại ollama.com/download, cài xong bấm lại nút này.")
    state.set(step="install", progress=None, message="Đang tải và cài Ollama, thường mất vài phút tới hơn 10 phút")
    log("offline", "Cài Ollama bằng winget ...")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    state.proc = subprocess.Popen(
        ["winget", "install", "--id", "Ollama.Ollama", "-e", "--silent", "--accept-package-agreements",
         "--accept-source-agreements", "--disable-interactivity"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
        errors="replace", creationflags=flags)
    tail: list[str] = []

    def drain():
        for line in state.proc.stdout:
            if line.strip():
                tail.append(line.strip())
                del tail[:-8]

    threading.Thread(target=drain, daemon=True, name="ui-winget-log").start()
    while state.proc.poll() is None:
        if state.cancel.is_set():
            state.proc.kill()
            raise InterruptedError
        time.sleep(0.5)
    if not find_exe():
        raise RuntimeError("Cài Ollama chưa xong: " + (" ".join(tail)[-300:] or "winget không báo lý do")
                           + ". Có thể tải tại ollama.com/download.")


def _pull(model: str, state: SetupState) -> None:
    state.set(step="model", progress=0.0, message="Đang tải model dịch")
    body = json.dumps({"model": model, "stream": True}).encode("utf-8")
    req = urllib.request.Request(host() + "/api/pull", body, {"Content-Type": "application/json"})
    with _local.open(req, timeout=120) as r:
        seen: dict[str, tuple[int, int]] = {}
        for line in r:
            if state.cancel.is_set():
                raise InterruptedError
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("error"):
                raise RuntimeError(str(d["error"]))
            if d.get("digest") and d.get("total"):
                seen[d["digest"]] = (int(d.get("completed") or 0), int(d["total"]))
            total = sum(t for _, t in seen.values())
            if total:
                done = sum(c for c, _ in seen.values())
                state.set(progress=done / total,
                          message=f"Đang tải model dịch: {done / 1048576:,.0f} / {total / 1048576:,.0f} MB".replace(",", "."))
            if d.get("status") == "success":
                return


def run_setup(model: str | None = None, state: SetupState = SETUP) -> None:
    """Cài Ollama nếu thiếu -> bật dịch vụ -> tải model -> dịch thử 1 câu. Chạy trong luồng nền."""
    model = model or MODEL
    state.cancel.clear()
    state.set(step="start", message="Đang chuẩn bị", progress=None, error="", done=False)
    try:
        if not find_exe() and not is_running():
            _install(state)
        state.set(step="start", message="Đang bật Ollama", progress=None)
        if not start():
            raise RuntimeError("Không bật được Ollama. Thử mở ứng dụng Ollama trên máy rồi bấm lại.")
        if not has_model(model):
            _pull(model, state)
        state.set(step="test", message="Đang dịch thử", progress=None)
        sample = clean_output(generate(task_prompt("你好，朋友们", "vi"), model, max_tokens=64, timeout=240), "vi")
        if looks_broken(sample, "你好，朋友们"):
            raise RuntimeError(f"Model trả về kết quả lạ: {sample[:120]}")
        state.set(step="done", done=True, progress=1.0, message=f"Sẵn sàng. Dịch thử: “{sample}”")
        log("offline", f"Dịch offline sẵn sàng: {sample}")
    except InterruptedError:
        state.set(step="", message="Đã hủy", progress=None)
    except (urllib.error.URLError, OSError) as e:
        state.set(error=f"Không kết nối được: {str(e)[:200]}. Kiểm tra mạng rồi bấm lại.", progress=None)
    except Exception as e:
        state.set(error=str(e)[:400], progress=None)
    finally:
        state.running = False
        state.proc = None


def begin_setup(model: str | None = None) -> bool:
    """Bắt đầu cài ở luồng nền. False nếu đang cài."""
    with SETUP.lock:
        if SETUP.running:
            return False
        SETUP.running = True
    threading.Thread(target=run_setup, args=(model,), daemon=True, name="ui-offline-setup").start()
    return True

