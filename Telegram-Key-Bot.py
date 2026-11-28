# Bot Telegram tự động cấp key TMP Studio Colab.
#
# Cách dùng (chi tiết trong tin nhắn hướng dẫn):
#   1. Lấy token của bot @key_TMP_bot từ @BotFather (/mybots -> API Token),
#      lưu vào file %LOCALAPPDATA%\TMP-Studio-Colab\telegram_bot_token.txt (một dòng).
#   2. Chép file này và Chay-Bot.cmd vào thư mục gốc của repo TMP Studio Colab
#      (chỗ có tmp_studio\, setup.ps1), rồi bấm đúp Chay-Bot.cmd.
#   3. Bot chạy trên CHÍNH máy này (nơi giữ license_private.key), ký key bằng
#      lệnh `tmp-studio-colab-cli.cmd keygen sign` có sẵn trong repo.
#
# Chỉ dùng thư viện chuẩn của Python, không cần cài thêm gì.
# Bot chỉ trả lời tin nhắn riêng (private chat), giới hạn 2 máy cho mỗi
# tài khoản Telegram, xin lại key cho cùng một mã máy thì gửi lại key cũ.
# Sổ cấp key lưu ở %LOCALAPPDATA%\TMP-Studio-Colab\bot_issued.json.

import html
import json
import logging
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# Uu tien IPv4: mot so mang IPv6 chap chon lam Python cho rat lau khi noi
# toi api.telegram.org, trong khi trinh duyet tu chuyen sang IPv4 ngay.
_orig_getaddrinfo = socket.getaddrinfo


def _getaddrinfo_ipv4_first(*args, **kwargs):
    infos = _orig_getaddrinfo(*args, **kwargs)
    return sorted(infos, key=lambda info: info[0] != socket.AF_INET)


socket.getaddrinfo = _getaddrinfo_ipv4_first

MAX_MACHINES_PER_USER = 2
DAYS = 365
FP_RE = re.compile(r"^[0-9a-f]{32}$")
API_URL = "https://api.telegram.org/bot{token}/{method}"


def repo_root() -> Path:
    here = Path(__file__).resolve().parent
    if (here / "tmp_studio").is_dir():
        return here
    if (here.parent / "tmp_studio").is_dir():
        return here.parent
    return here


ROOT = repo_root()


def data_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "TMP-Studio-Colab"


DATA = data_dir()
TOKEN_FILE = DATA / "telegram_bot_token.txt"
RECORDS_FILE = DATA / "bot_issued.json"
LOG_FILE = DATA / "bot.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("key-bot")


TOKEN_RE = re.compile(r"^\d+:[A-Za-z0-9_-]{30,}$")


def load_token() -> str:
    token = os.environ.get("TMP_STUDIO_COLAB_BOT_TOKEN", "").strip()
    if token:
        return token
    if TOKEN_FILE.is_file():
        # Doc dong dau tien khac rong, bo BOM (Notepad doi khi luu kem BOM
        # lam token dinh ky tu la o dau va Telegram tu choi).
        text = TOKEN_FILE.read_text(encoding="utf-8-sig")
        for line in text.splitlines():
            line = line.strip()
            if line:
                return line
    return ""


def load_records() -> dict:
    if RECORDS_FILE.is_file():
        try:
            return json.loads(RECORDS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("Không đọc được %s, tạo sổ mới.", RECORDS_FILE)
    return {"fps": {}, "users": {}}


def save_records(records: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = RECORDS_FILE.with_name(RECORDS_FILE.name + ".part")
    tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, RECORDS_FILE)


def retry_after_seconds(exc, default: int = 30) -> int:
    """Đọc số giây Telegram yêu cầu đợi trong lỗi 429 (mặc định 30 giây)."""
    try:
        body = json.loads(exc.read().decode("utf-8"))
        return int(body.get("parameters", {}).get("retry_after", default))
    except Exception:
        return default


def api(token: str, method: str, payload: dict | None = None, timeout: int = 35) -> dict:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        API_URL.format(token=token, method=method),
        data=body,
        headers={"Content-Type": "application/json"} if body else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send(token: str, chat_id: int, text: str) -> None:
    try:
        api(token, "sendMessage", {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        })
    except Exception as exc:  # noqa: BLE001 - bot không được chết vì một tin gửi lỗi
        log.warning("Không gửi được tin cho %s: %s", chat_id, exc)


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


def sign_key(fingerprint: str, customer: str) -> str:
    """Ký key bằng lệnh keygen có sẵn trong repo (dùng đúng .venv python đang chạy bot)."""
    cmd = [sys.executable, "-m", "tmp_studio", "keygen", "sign",
           "--fingerprint", fingerprint, "--customer", customer,
           "--days", str(DAYS)]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip() or "keygen sign lỗi không rõ nguyên nhân")
    return proc.stdout.strip()


def handle_issue(token: str, chat_id: int, user: dict, fingerprint: str) -> None:
    fp = fingerprint.strip().lower()
    if not FP_RE.match(fp):
        send(token, chat_id,
             "Mã máy không đúng dạng: phải là 32 ký tự gồm chữ số và chữ a-f. "
             "Bạn mở TMP Studio Colab xem lại mã máy trên màn hình kích hoạt rồi gửi lại nhé.")
        return
    records = load_records()
    fps = records.setdefault("fps", {})
    users = records.setdefault("users", {})
    uid = str(user["id"])
    if fp in fps:
        log.info("Cấp lại key cũ cho %s (tg %s).", fp, uid)
        send(token, chat_id, key_message(fps[fp]["key"], again=True))
        return
    mine = users.get(uid, [])
    if len(mine) >= MAX_MACHINES_PER_USER:
        log.info("Từ chối %s: tg %s đã có %d máy.", fp, uid, len(mine))
        send(token, chat_id,
             "Tài khoản Telegram này đã được cấp key cho 2 máy rồi. "
             "Muốn cấp thêm máy nữa thì liên hệ trực tiếp tác giả nhé.")
        return
    customer = ("@" + user["username"]) if user.get("username") else ("tg" + uid)
    try:
        key = sign_key(fp, customer)
    except Exception as exc:  # noqa: BLE001 - báo lỗi cho khách, bot vẫn chạy tiếp
        log.exception("Ký key lỗi cho %s (%s)", fp, customer)
        send(token, chat_id,
             "Bot ký key lỗi, bạn thử gửi lại mã máy sau vài phút. "
             "Nếu vẫn lỗi thì liên hệ trực tiếp tác giả nhé.")
        return
    fps[fp] = {
        "key": key,
        "customer": customer,
        "tg_id": user["id"],
        "issued": time.strftime("%Y-%m-%d %H:%M:%S"),
        "days": DAYS,
    }
    mine.append(fp)
    users[uid] = mine
    save_records(records)
    log.info("Đã cấp key cho %s (%s).", fp, customer)
    send(token, chat_id, key_message(key))


def handle_update(token: str, update: dict) -> None:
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
        if payload.startswith("tmp-studio_"):
            fp = payload[len("tmp-studio_"):]
        elif FP_RE.match(payload):
            fp = payload
        if fp:
            handle_issue(token, chat_id, user, fp)
        else:
            send(token, chat_id, WELCOME)
    elif FP_RE.match(text):
        handle_issue(token, chat_id, user, text)
    else:
        send(token, chat_id, WELCOME)


def main() -> int:
    token = load_token()
    if not token:
        print("Chưa có token bot. Tạo file sau rồi dán token vào (một dòng):")
        print(f"  {TOKEN_FILE}")
        print("Lấy token ở @BotFather: /mybots -> @key_TMP_bot -> API Token.")
        return 1
    if not TOKEN_RE.match(token):
        print("Token trong file không đúng dạng. Token phải là một dòng dạng:")
        print("  123456789:AAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")
        print("(dãy số, dấu hai chấm, rồi khoảng 35 ký tự).")
        print("Bạn lấy lại token ở @BotFather: /mybots -> @key_TMP_bot -> API Token,")
        print("dán đúng một dòng đó vào file, lưu lại rồi chạy bot lại.")
        print(f"File token: {TOKEN_FILE}")
        return 1
    me = None
    last_err = None
    limited = False
    for attempt in range(5):
        try:
            me = api(token, "getMe", timeout=30)
            break
        except urllib.error.HTTPError as exc:
            # Telegram trả mã lỗi HTTP: 401 là token sai, còn lại là lỗi phía Telegram.
            if exc.code == 401:
                print("Token không đúng: Telegram trả về 401 Unauthorized.")
                print("Lấy lại token ở @BotFather: /mybots -> @key_TMP_bot -> API Token,")
                print("dán đúng một dòng vào file telegram_bot_token.txt rồi chạy lại.")
                return 1
            if exc.code == 429:
                limited = True
                wait = retry_after_seconds(exc, 30)
                print(f"Telegram đang giới hạn tốc độ (429), đợi {wait} giây rồi thử lại... (lần {attempt + 1}/5)")
                last_err = "Telegram giới hạn tốc độ (lỗi 429)"
                time.sleep(wait + 1)
            else:
                last_err = f"Telegram trả về lỗi HTTP {exc.code}"
                time.sleep(10)
        except Exception as exc:  # noqa: BLE001 - hết thời gian chờ, mất mạng, tường lửa...
            last_err = str(exc)
            time.sleep(5)
    if me is None:
        if limited:
            print("Telegram vẫn đang giới hạn tốc độ (lỗi 429). Đây KHÔNG phải lỗi token.")
            print("Bạn tắt hết các cửa sổ bot đang mở, đợi 5-10 phút, rồi chỉ chạy")
            print("lại MỘT cửa sổ Chay-Bot.cmd duy nhất. Chạy nhiều cửa sổ cùng lúc")
            print("hoặc chạy thử liên tục là nguyên nhân hay gặp nhất của lỗi này.")
        else:
            print("Không tới được máy chủ Telegram, đây KHÔNG phải lỗi token.")
            print(f"Lỗi gặp phải: {last_err}")
            print("Bạn kiểm tra theo thứ tự:")
            print("  1. Mở https://api.telegram.org trên trình duyệt xem có mở được không.")
            print("     Không mở được thì mạng đang chặn Telegram, thử mạng khác hoặc VPN.")
            print("  2. Tường lửa Windows có chặn python.exe không: lần đầu chạy bot,")
            print("     Windows hỏi cho phép mạng thì phải bấm Cho phép (Allow).")
            print("  3. Mạng chập chờn thì đợi vài phút rồi chạy lại Chay-Bot.cmd.")
        return 1
    log.info("Bot đang chạy: @%s (repo: %s)", me["result"]["username"], ROOT)
    log.info("Nhấn Ctrl+C để dừng bot.")
    offset = 0
    while True:
        try:
            data = api(token, "getUpdates", {"offset": offset, "timeout": 30}, timeout=40)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                wait = retry_after_seconds(exc, 30)
                log.warning("Telegram giới hạn tốc độ (429), đợi %s giây.", wait)
                time.sleep(wait + 1)
            elif exc.code == 409:
                log.warning("Có vẻ bot đang chạy ở một cửa sổ khác (409). Tắt bớt, chỉ để một cửa sổ.")
                time.sleep(30)
            else:
                log.warning("getUpdates lỗi HTTP %s.", exc.code)
                time.sleep(10)
            continue
        except Exception as exc:  # noqa: BLE001 - mạng chập chờn thì đợi rồi hỏi lại
            log.warning("getUpdates lỗi: %s", exc)
            time.sleep(5)
            continue
        for update in data.get("result", []):
            offset = update["update_id"] + 1
            try:
                handle_update(token, update)
            except Exception:  # noqa: BLE001 - một tin lỗi không được làm chết bot
                log.exception("Lỗi xử lý update %s", update.get("update_id"))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nĐã dừng bot.")
