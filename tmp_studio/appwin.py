"""Mở TMP Studio Colab như một phần mềm riêng: cửa sổ không có thanh địa chỉ và tab, biểu tượng riêng trên thanh tác vụ, đóng cửa
sổ là phần mềm tự tắt (nếu không còn video đang xử lý). Dùng Edge hoặc Chrome có sẵn trên máy ở chế độ ứng dụng, nên không
phải đóng gói thêm cả một trình duyệt.
"""
from __future__ import annotations

import http.client
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import quote

from .util import ROOT, log

IDLE_GRACE = 180        # giây không còn trang nào hỏi thăm thì tắt. Trình duyệt chỉ cho tab ẩn chạy một lần mỗi phút nên phải dư


def windowless_setup() -> bool:
    """Chạy bằng pythonw: không có cửa sổ dòng lệnh. Ghi nhật ký ra file, và không để ffmpeg nháy cửa sổ đen mỗi lần chạy."""
    if sys.stdout is not None and sys.stderr is not None:
        return False
    d = ROOT / "workspace"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "studio.log"
    if f.exists() and f.stat().st_size > 5_000_000:
        try:
            f.replace(d / "studio.log.old")
        except OSError:      # đang có một TMP Studio Colab khác giữ file: để lần sau xoay vòng, không được làm hỏng việc mở cửa sổ
            pass
    sys.stdout = sys.stderr = open(f, "a", encoding="utf-8", buffering=1)      # noqa: SIM115 — mở suốt đời chương trình
    if os.name == "nt":
        original = subprocess.Popen.__init__

        def init(self, *a, **k):
            k["creationflags"] = k.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
            original(self, *a, **k)

        subprocess.Popen.__init__ = init
    return True


def show_error(msg: str) -> None:
    """Không có dòng lệnh thì lỗi lúc khởi động phải hiện thành hộp thoại, nếu không người dùng chẳng thấy gì."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg[:900], "TMP Studio Colab", 0x10)


def browser_path() -> str | None:
    bases = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")]
    for rel in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
        for b in bases:
            if b and (Path(b) / rel).exists():
                return str(Path(b) / rel)
    return shutil.which("msedge") or shutil.which("chrome")


def open_window(url: str, maximized: bool = False) -> bool:
    """Mở cửa sổ ứng dụng. Hồ sơ trình duyệt riêng để nhớ cỡ cửa sổ và quyền micro. Tắt tiện ích: đã gặp thật trường hợp tiện
    ích cài sẵn trên máy (VPN) tự mở thêm cửa sổ chào mừng khi gặp hồ sơ mới."""
    exe = browser_path()
    if not exe:
        webbrowser.open(url)
        return False
    data = Path(os.environ.get("LOCALAPPDATA") or ROOT) / "TMP Studio Colab" / "window"
    subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={data}", "--start-maximized" if maximized else "--window-size=1440,900",
                      "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--force-dark-mode"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def splash_url(url: str) -> str:
    """Màn hình chờ là file tĩnh, mở được ngay trong lúc máy chủ còn đang nạp thư viện (mất vài giây), rồi tự chuyển vào."""
    page = Path(__file__).parent / "web" / "static" / "splash.html"
    return f"{page.as_uri()}?to={quote(url, safe='')}"


def already_running(host: str, port: int) -> bool:
    """Đã có TMP Studio Colab chạy ở cổng này chưa. Bấm mở lần hai thì chỉ mở thêm cửa sổ, không chạy thêm máy chủ."""
    # không đi qua proxy hệ thống (hay gặp khi bật VPN): đó là máy này, đi qua proxy sẽ tưởng là không có ai
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{_url_host(host)}:{port}/api/about", timeout=2) as r:
            return r.status == 200
    except (OSError, http.client.HTTPException):      # chương trình khác giữ cổng, trả lời không phải HTTP
        return False


def _url_host(host: str) -> str:
    return f"[{host}]" if ":" in host else host


def port_taken(host: str, port: int) -> bool:
    """Cổng đang bị chương trình khác giữ. Phải kiểm tra trước, vì uvicorn gặp lỗi này thì thoát ngang, không qua except."""
    with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return False
        except OSError:
            return True


WINDOW_MARK = "TMP Studio Colab\\window"


def window_open() -> bool:
    """Cửa sổ TMP Studio Colab còn mở không. Trình duyệt có thể cho trang ngủ khi cửa sổ thu nhỏ lâu: khi đó trang không hỏi thăm nữa
    nhưng cửa sổ vẫn còn và có thể còn câu chưa lưu, không được tắt phần mềm."""
    script = ("$n=@(Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' OR Name='chrome.exe'\" | "
              f"Where-Object {{ $_.CommandLine -like '*{WINDOW_MARK}*' }}).Count;$n")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=30)
        return int(r.stdout.strip() or 0) > 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def stop_when_idle(app, server, grace: float = IDLE_GRACE, tick: float = 10.0, has_window=window_open) -> None:
    """Đóng cửa sổ thì tự tắt. Còn video đang xử lý thì làm xong rồi mới tắt."""

    def run() -> None:
        last_tick = time.time()
        app.state.last_seen = last_tick
        while not server.should_exit:
            time.sleep(tick)
            now = time.time()
            if now - last_tick > max(60.0, tick * 6):      # máy vừa ngủ dậy: chưa kịp hỏi thăm, không phải đã đóng cửa sổ
                app.state.last_seen = now
            last_tick = now
            if busy(app):
                app.state.last_seen = now
                continue
            if now - app.state.last_seen > grace:
                if has_window():
                    app.state.last_seen = now
                    continue
                log("ui", "Cửa sổ đã đóng, tắt TMP Studio Colab")
                server.should_exit = True

    threading.Thread(target=run, daemon=True, name="ui-idle-stop").start()


def busy(app) -> bool:
    st = app.state.studio
    with st.lock:
        if any(i["state"] in ("queued", "running") for i in st.items):
            return True
    from . import offline
    return bool(offline.SETUP.view().get("running"))


def _write_lnk(path: Path, target: Path, args: str, workdir: Path, icon: Path, desc: str) -> None:
    """Ghi file .lnk bằng IShellLinkW. Không dùng WScript.Shell: nó chỉ hiểu bảng mã ANSI nên chữ tiếng Việt thành dấu ? và
    hỏng ngay (đo được thật với D:\\Công cụ\\). Gọi thẳng bằng ctypes nên cũng không có chuyện thoát dấu nháy trong tên thư mục."""
    import ctypes
    import uuid

    def guid(s: str):
        return ctypes.create_string_buffer(uuid.UUID(s).bytes_le, 16)

    def method(obj, index: int, *types):
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])

    ole32 = ctypes.OleDLL("ole32")
    try:
        ole32.CoInitialize(None)
    except OSError:      # luồng đã khởi tạo COM kiểu khác: vẫn dùng được
        pass
    link, store = ctypes.c_void_p(), ctypes.c_void_p()
    ole32.CoCreateInstance(guid("00021401-0000-0000-C000-000000000046"), None, 1, guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(link))
    text = ctypes.c_wchar_p
    method(link, 20, text)(link, str(target))              # SetPath
    method(link, 11, text)(link, args)                     # SetArguments
    method(link, 9, text)(link, str(workdir))              # SetWorkingDirectory
    method(link, 17, text, ctypes.c_int)(link, str(icon), 0)      # SetIconLocation
    method(link, 7, text)(link, desc)                      # SetDescription
    method(link, 0, ctypes.c_void_p, ctypes.c_void_p)(link, guid("0000010B-0000-0000-C000-000000000046"), ctypes.byref(store))      # QueryInterface IPersistFile
    method(store, 6, text, ctypes.c_int)(store, str(path), 1)     # Save
    for obj in (store, link):
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[2])(obj)
    if not path.exists():
        raise RuntimeError(f"Không ghi được biểu tượng tại {path}")


def desktop_dir() -> Path:
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    ctypes.OleDLL("shell32").SHGetFolderPathW(None, 0x10, None, 0, buf)      # CSIDL_DESKTOPDIRECTORY, tự theo OneDrive nếu có
    return Path(buf.value)


def create_shortcut(folder: Path | None = None) -> Path:
    """Tạo biểu tượng TMP Studio Colab, mặc định trên màn hình nền."""
    py = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not py.exists():
        py = Path(sys.executable)
    out = Path(folder or desktop_dir()) / "TMP-Studio-Colab.lnk"
    _write_lnk(out, py, "-m tmp_studio ui --app", ROOT, ROOT / "tmp_studio" / "web" / "static" / "icon.ico", "TMP Studio Colab")
    return out
