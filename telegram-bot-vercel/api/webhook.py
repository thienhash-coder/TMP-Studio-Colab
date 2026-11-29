# Webhook Telegram cap key TMP Studio Colab — chay tren Vercel (Python serverless).
#
# Telegram gui moi tin nhan den day bang HTTPS POST, ham xu ly xong tra ve
# 200 ngay. Khong chay lien tuc nhu ban long-polling nen khong ton tien
# khi khong co ai xin key. Gioi han 10 giay cua goi mien phi: ham nay chi
# lam 2-3 tac vu HTTP nhe (doc/ghi Upstash, gui tin), xong trong 1-2 giay.
#
# Bien moi truong can dat tren Vercel (Settings -> Environment Variables):
#   TELEGRAM_BOT_TOKEN       token cua bot cap key Colab (lay tu @BotFather)
#   LICENSE_PRIVATE_KEY      dong khoa rieng 43 ky tu trong file
#                            %LOCALAPPDATA%\TMP-Studio-Colab\license_private.key
#                            (chi dong khoa, khong lay 2 dong chu thich #)
#   UPSTASH_REDIS_REST_URL   REST URL cua database Upstash Redis mien phi
#   UPSTASH_REDIS_REST_TOKEN REST token cua database do
#   WEBHOOK_SECRET           chuoi bat ky ban tu dat, dung de Telegram
#                            chung minh tin gui den that la tu Telegram
# Khong co Upstash thi bot van chay (moi lan xin la ky key moi), nhung
# khong giu duoc gioi han 2 may/tai khoan va khong gui lai key cu.
# KHONG BAO GIO ghi token hay khoa rieng vao code hay commit len git.

import base64
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tmp_studio import keygen as kg  # noqa: E402

MAX_MACHINES_PER_USER = 2
DAYS = 365
FP_RE = re.compile(r"^[0-9a-f]{32}$")

def _clean(value: str) -> str:
    # Nguoi dung hay copy gia tri kem dau nhay kep ("https://...") hoac khoang
    # trang thua; cat sach de urlopen khong bao "unknown url type".
    return value.strip().strip('"').strip("'").strip()


TOKEN = _clean(os.environ.get("TELEGRAM_BOT_TOKEN", ""))
UPSTASH_URL = _clean(os.environ.get("UPSTASH_REDIS_REST_URL", "")).rstrip("/")
UPSTASH_TOKEN = _clean(os.environ.get("UPSTASH_REDIS_REST_TOKEN", ""))
WEBHOOK_SECRET = _clean(os.environ.get("WEBHOOK_SECRET", ""))


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ Upstash
# Loi o day KHONG duoc lam bot im lang: neu khong doc/ghi duoc so cap key
# (vd sai URL/token, Upstash loi) thi van cap key cho khach va chi ghi
# canh bao vao log — gioi han 2 may tam thoi khong ap duoc, nhung khach
# khong bi bo roi nhu truoc.
def kv_get(key: str):
    if not UPSTASH_URL or not UPSTASH_TOKEN:
        return None
    try:
        url = f"{UPSTASH_URL}/get/{urllib.parse.quote(key, safe='')}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8")).get("result")
    except Exception as exc:  # noqa: BLE001 - chi ghi log, de bot van cap key
        log(f"Cảnh báo: không đọc được Upstash ({key}): {exc}")
        return None


def kv_set(key: str, value: str) -> None:
    if not UPSTASH_URL or not UPSTASH_TOKEN:
        return
    try:
        url = (f"{UPSTASH_URL}/set/{urllib.parse.quote(key, safe='')}"
               f"/{urllib.parse.quote(value, safe='')}")
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except Exception as exc:  # noqa: BLE001 - chi ghi log, de bot van cap key
        log(f"Cảnh báo: không ghi được Upstash ({key}): {exc}")


# ------------------------------------------------------------------ Telegram
def tg_api(method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send(chat_id: int, text: str) -> None:
    tg_api("sendMessage", {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    })


WELCOME = (
    "Chào bạn, đây là bot cấp key TMP Studio Colab.\n\n"
    "Để lấy key, bạn gửi mã máy của mình vào đây: mở TMP Studio Colab, màn hình "
    "kích hoạt hiện <b>MÃ MÁY</b> (32 ký tự), bấm <b>Nhận key qua Telegram</b> "
    "là bot tự nhận mã máy, hoặc bạn tự gửi 32 ký tự đó vào khung chat này.\n\n"
    "Key có hạn 365 ngày, dùng cho đúng một máy đó. Mỗi tài khoản Telegram "
    "được cấp key cho tối đa 2 máy."
)


def key_message(key: str, *, again: bool = False) -> str:
    head = "Key của máy này đã cấp trước đây, gửi lại cho bạn:" if again else "Key của bạn đây:"
    return (
        f"{head}\n\n<code>{html.escape(key)}</code>\n\n"
        "Cách dùng: mở TMP Studio Colab, dán key vào ô kích hoạt rồi bấm Kích hoạt. "
        "Key có hạn 365 ngày, chỉ dùng được trên đúng máy đã xin key."
    )


# ------------------------------------------------------------------ ký key
def sign_key(fingerprint: str, customer: str) -> str:
    seed_b64 = _clean(os.environ.get("LICENSE_PRIVATE_KEY", ""))
    seed = base64.urlsafe_b64decode(seed_b64 + "=" * (-len(seed_b64) % 4))
    if len(seed) != 32:
        raise RuntimeError("LICENSE_PRIVATE_KEY không đúng dạng: seed phải đúng 32 byte.")
    return kg.build_token(seed, fingerprint, customer, days=DAYS)


def handle_issue(chat_id: int, user: dict, fingerprint: str) -> None:
    fp = fingerprint.strip().lower()
    if not FP_RE.match(fp):
        send(chat_id,
             "Mã máy không đúng dạng: phải là 32 ký tự gồm chữ số và chữ a-f. "
             "Bạn mở TMP Studio Colab xem lại mã máy trên màn hình kích hoạt rồi gửi lại nhé.")
        return
    uid = str(user["id"])
    # Khoa Redis co tien to "colab:" de khong lan voi bot TMP-Studio
    # (hai bot dung chung mot database Upstash).
    rec = kv_get(f"fp:colab:{fp}")
    if rec:
        log(f"Cấp lại key cũ cho {fp} (tg {uid}).")
        send(chat_id, key_message(json.loads(rec)["key"], again=True))
        return
    mine = json.loads(kv_get(f"user:colab:{uid}") or "[]")
    if len(mine) >= MAX_MACHINES_PER_USER:
        log(f"Từ chối {fp}: tg {uid} đã có {len(mine)} máy.")
        send(chat_id,
             "Tài khoản Telegram này đã được cấp key cho 2 máy rồi. "
             "Muốn cấp thêm máy nữa thì liên hệ trực tiếp tác giả nhé.")
        return
    customer = ("@" + user["username"]) if user.get("username") else ("tg" + uid)
    try:
        key = sign_key(fp, customer)
    except Exception:  # noqa: BLE001 - báo lỗi cho khách, lần sau vẫn nhận tin
        log(f"Ký key lỗi cho {fp} ({customer}).")
        send(chat_id,
             "Bot ký key lỗi, bạn thử gửi lại mã máy sau vài phút. "
             "Nếu vẫn lỗi thì liên hệ trực tiếp tác giả nhé.")
        return
    record = {
        "key": key,
        "customer": customer,
        "tg_id": user["id"],
        "issued": time.strftime("%Y-%m-%d %H:%M:%S"),
        "days": DAYS,
    }
    kv_set(f"fp:colab:{fp}", json.dumps(record, ensure_ascii=False))
    mine.append(fp)
    kv_set(f"user:colab:{uid}", json.dumps(mine))
    log(f"Đã cấp key cho {fp} ({customer}).")
    send(chat_id, key_message(key))


def handle_update(update: dict) -> None:
    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    if chat.get("type") != "private":
        return
    text = (msg.get("text") or "").strip()
    if not text:
        return
    chat_id = chat["id"]
    user = msg.get("from") or {}
    if text.startswith("/start"):
        payload = text[len("/start"):].strip()
        fp = ""
        if payload.startswith("tmp-studio-colab_"):
            fp = payload[len("tmp-studio-colab_"):]
        elif payload.startswith("tmp-studio_"):
            fp = payload[len("tmp-studio_"):]
        elif FP_RE.match(payload):
            fp = payload
        if fp:
            handle_issue(chat_id, user, fp)
        else:
            send(chat_id, WELCOME)
    elif FP_RE.match(text):
        handle_issue(chat_id, user, text)
    else:
        send(chat_id, WELCOME)


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"ok": True, "bot": "tmp-studio-colab-key-bot"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            if WEBHOOK_SECRET:
                got = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
                if got != WEBHOOK_SECRET:
                    self.send_response(403)
                    self.end_headers()
                    return
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            update = json.loads(raw.decode("utf-8"))
            handle_update(update)
        except Exception as exc:  # noqa: BLE001 - tra 200 de Telegram khong gui lai lien tuc
            log(f"Lỗi xử lý update: {exc}")
        body = json.dumps({"ok": True}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # tắt log mặc định của BaseHTTPRequestHandler
        pass
