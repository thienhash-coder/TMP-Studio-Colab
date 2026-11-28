"""Tải video theo link (Douyin, Bilibili, Xiaohongshu, Weibo, Kuaishou, Xigua...) hoặc nhận file có sẵn.

Backend:
  1. yt-dlp  (Bilibili, Douyin*, XiaoHongShu, Weibo, Ixigua, Toutiao, iQiyi, Youku, AcFun, Huya, Douyu, Zhihu...)
     *Douyin: yt-dlp đòi cookie "tươi" -> cấu hình download.cookies_file hoặc cookies_from_browser.
     Không có cookie thì app thử f2 (tự ký msToken/a_bogus, không cần đăng nhập); cài bằng
     `pip install f2` trong .venv của app. Bilibili/Kuaishou/Weibo/Xigua và đa số Xiaohongshu
     không cần cookie.
  2. Kuaishou/Kwai: yt-dlp không có extractor nên đọc thẳng URL video trong trang web
     (window.__APOLLO_STATE__), tải bằng urllib với Referer. Không cần đăng nhập với video công khai.
  3. Lệnh ngoài tùy chọn theo nền tảng (download.external), ví dụ lux / f2 / BBDown khi extractor
     đang hỏng hoặc khi muốn dùng công cụ khác.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .util import check_cancel, ffmpeg, find_ffmpeg, log, probe, progress, safe_name, short_hash

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".flv", ".webm", ".avi", ".m4v", ".ts"}

PLATFORMS = {
    "douyin": ("douyin.com", "iesdouyin.com"),
    "bilibili": ("bilibili.com", "b23.tv"),
    "kuaishou": ("kuaishou.com", "gifshow.com", "kwai.com"),
    "xiaohongshu": ("xiaohongshu.com", "xhslink.com"),
    "weibo": ("weibo.com", "weibo.cn"),
    "xigua": ("ixigua.com",),
    "toutiao": ("toutiao.com",),
}
SHORT_HOSTS = ("v.douyin.com", "b23.tv", "v.kuaishou.com", "k.kwai.com", "xhslink.com", "t.cn")


def extract_url(text: str) -> str:
    """Lấy link từ chuỗi chia sẻ kiểu '7.43 复制打开抖音，看看【...】 https://v.douyin.com/xxxx/ ...'."""
    m = re.search(r"https?://[^\s\u3000-\u303f\uff00-\uffef\u4e00-\u9fff\"'<>]+", text)
    return m.group(0).rstrip(".,;)") if m else text.strip()


def platform_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    for name, hosts in PLATFORMS.items():
        if any(host == h or host.endswith("." + h) for h in hosts):
            return name
    return "web"


def resolve_short(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host not in SHORT_HOSTS:
        return url
    req = urllib.request.Request(url, headers={"User-Agent": UA}, method="GET")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.geturl()


def normalize_url(url: str) -> str:
    url = resolve_short(extract_url(url))
    if platform_of(url) == "douyin":
        # /video/ID, /note/ID, ?modal_id=ID, iesdouyin.com/share/video/ID
        q = parse_qs(urlparse(url).query)
        vid = (q.get("modal_id") or q.get("aweme_id") or [None])[0]
        if not vid:
            m = re.search(r"/(?:video|note|slides)/(\d{8,})", url)
            vid = m.group(1) if m else None
        if vid:
            return f"https://www.douyin.com/video/{vid}"
    return url


# --------------------------------------------------------------------------- main entry

def fetch(src: str, cfg, force: bool = False) -> Path:
    """Tải/nhận nguồn, trả về thư mục job chứa source.mp4 + meta.json. force=True: tải lại."""
    work = Path(cfg.work_dir)
    work.mkdir(parents=True, exist_ok=True)

    p = Path(src.strip().strip('"'))
    if p.is_dir() and (p / "meta.json").exists():          # chạy lại job cũ
        meta = json.loads((p / "meta.json").read_text(encoding="utf-8"))
        if not (force and str(meta.get("source", "")).startswith("http")):
            return p
        src = meta["source"]
    elif p.is_file() and p.suffix.lower() in VIDEO_EXT:
        return _from_local(p, work)

    url = normalize_url(src)
    plat = platform_of(url)
    ext_cmd = (cfg.download.external or {}).get(plat)
    if ext_cmd:
        return _from_external(url, plat, ext_cmd, work, cfg, force)
    if plat == "kuaishou":
        return _from_kuaishou(url, work, cfg, force)
    if plat == "douyin":
        return _from_douyin(url, work, cfg, force)
    return _from_ytdlp(url, plat, work, cfg, force)


def _clear(job: Path) -> None:
    for f in ("source.mp4", "meta.json"):
        (job / f).unlink(missing_ok=True)


def _write_meta(job: Path, meta: dict) -> None:
    info = probe(job / "source.mp4")
    meta.update({k: info[k] for k in ("duration", "width", "height", "has_audio")})
    (job / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def _to_mp4(src: Path, dst: Path) -> None:
    if src.suffix.lower() == ".mp4":
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
    else:
        ffmpeg(["-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", dst])


def _from_local(p: Path, work: Path) -> Path:
    job = work / f"local_{safe_name(p.stem, 40)}_{short_hash(str(p.resolve()), str(p.stat().st_size))[:6]}"
    job.mkdir(exist_ok=True)
    if not (job / "source.mp4").exists():
        log("download", f"Dùng file có sẵn: {p}")
        _to_mp4(p, job / "source.mp4")
    if not (job / "meta.json").exists():
        _write_meta(job, {"source": str(p.resolve()), "platform": "local", "id": p.stem, "title": p.stem, "description": ""})
    return job


def _hook(d: dict) -> None:
    check_cancel()
    if d.get("status") == "downloading":
        tot = d.get("total_bytes") or d.get("total_bytes_estimate")
        if tot:
            progress("download", d.get("downloaded_bytes", 0) / tot)


def _ytdlp_opts(cfg) -> dict:
    d = cfg.download
    ff, _ = find_ffmpeg(cfg.ffmpeg)
    h = int(d.max_height)
    opts = {
        # "res" của yt-dlp = cạnh ngắn -> video dọc 1080x1920 vẫn được tính là 1080p
        "format": "bv*+ba/b",
        "format_sort": [f"res:{h}", "vcodec:h264", "acodec:aac"],
        "merge_output_format": "mp4",
        "ffmpeg_location": str(Path(ff).parent),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "retries": 5,
        "fragment_retries": 5,
        "extractor_retries": 3,
        "socket_timeout": 30,
        "progress_hooks": [_hook],
    }
    if d.cookies_file:
        opts["cookiefile"] = d.cookies_file
    if d.cookies_from_browser:
        opts["cookiesfrombrowser"] = (d.cookies_from_browser,)
    if d.proxy:
        opts["proxy"] = d.proxy
    return opts


def _from_ytdlp(url: str, plat: str, work: Path, cfg, force: bool = False) -> Path:
    import yt_dlp
    from yt_dlp.utils import DownloadError

    opts = _ytdlp_opts(cfg)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except DownloadError as e:
        msg = str(e)
        if plat == "douyin" and "cookies" in msg.lower():
            raise RuntimeError(
                "Douyin yêu cầu cookie. Mở douyin.com trên trình duyệt (không cần đăng nhập), "
                "xuất cookie bằng extension 'Get cookies.txt LOCALLY' thành cookies.txt rồi đặt "
                "download.cookies_file: cookies.txt trong config.yaml (hoặc --cookies cookies.txt).\n"
                f"Chi tiết: {msg}"
            ) from e
        raise RuntimeError(f"yt-dlp không tải được {url}: {msg}") from e

    if info.get("_type") == "playlist":
        entries = [e for e in info.get("entries") or [] if e]
        if not entries:
            raise RuntimeError("Link là playlist rỗng")
        log("download", f"Link là playlist ({len(entries)} video) — chỉ lấy video đầu. Dùng links.txt để chạy nhiều video.")
        info = entries[0]

    vid = str(info.get("id") or short_hash(url))
    job = work / f"{plat}_{safe_name(vid, 40)}"
    job.mkdir(exist_ok=True)
    if force:
        _clear(job)
    if not (job / "source.mp4").exists():
        log("download", f"[{plat}] {info.get('title', '')[:70]}  ({info.get('duration') or '?'}s) ...")
        opts["outtmpl"] = str(job / "dl.%(ext)s")
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.process_ie_result(info, download=True)
        got = sorted((f for f in job.glob("dl.*") if f.suffix.lower() in VIDEO_EXT), key=lambda f: f.stat().st_size)
        if not got:
            raise RuntimeError("yt-dlp chạy xong nhưng không thấy file video")
        _to_mp4(got[-1], job / "source.mp4")
        for f in job.glob("dl.*"):
            f.unlink(missing_ok=True)
    if not (job / "meta.json").exists():
        _write_meta(job, {
            "source": url, "platform": plat, "id": vid,
            "title": info.get("title") or "", "description": (info.get("description") or "")[:1000],
            "uploader": info.get("uploader") or "",
        })
    return job


def _balanced_json(html: str, marker: str) -> str | None:
    """Lấy chuỗi JSON object bắt đầu sau marker, quét ngoặc cân bằng (kể cả chuỗi lồng nhau)."""
    i = html.find(marker)
    if i < 0:
        return None
    j = html.find("{", i)
    if j < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for k in range(j, len(html)):
        c = html[k]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return html[j:k + 1]
    return None


def _kuaishou_extract(html: str) -> tuple[str | None, str]:
    """Tìm URL video trong trang Kuaishou/Kwai: window.__APOLLO_STATE__, dự phòng og:video:url."""
    title = ""
    m = re.search(r'<meta property="og:title" content="([^"]*)"', html)
    if m:
        title = m.group(1).strip()
    mv: list[str] = []     # mainMvUrls: thuong la ban ro nhat
    urls: list[str] = []   # photoUrl / playUrl / videoUrl, du phong og:video:url
    raw = _balanced_json(html, "window.__APOLLO_STATE__")
    if raw:
        try:
            state = json.loads(raw)
        except Exception:
            state = None
        if isinstance(state, dict):
            def walk(o) -> None:
                if isinstance(o, dict):
                    for k, v in o.items():
                        if k == "mainMvUrls" and isinstance(v, list):
                            for it in v:
                                if isinstance(it, dict) and isinstance(it.get("url"), str):
                                    mv.append(it["url"])
                        elif k in ("photoUrl", "playUrl", "videoUrl") and isinstance(v, str) and v.startswith("http"):
                            urls.append(v)
                        else:
                            walk(v)
                elif isinstance(o, list):
                    for it in o:
                        walk(it)
            walk(state)
    if not mv and not urls:
        m = re.search(r'<meta property="og:video(?::secure)?(?::url|_url)" content="([^"]+)"', html)
        if m:
            urls.append(m.group(1))
    for u in mv + urls:
        if u.startswith("http") and ".mp4" in u:
            return u, title
    for u in mv + urls:
        if u.startswith("http"):
            return u, title
    return None, title


def _dl_file(url: str, dst: Path, referer: str = "") -> None:
    """Tải file bằng urllib (có Referer — Kuaishou bắt buộc), báo tiến độ qua progress()."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer or url})
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        with open(dst, "wb") as f:
            while True:
                check_cancel()
                chunk = r.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total:
                    progress("download", got / total)


def _from_kuaishou(url: str, work: Path, cfg, force: bool = False) -> Path:
    """Kuaishou/Kwai: yt-dlp không có extractor nên đọc thẳng URL video trong trang web."""
    m = re.search(r"(?:short-video|video)/([0-9A-Za-z_-]{6,})", url)
    vid = m.group(1) if m else short_hash(url)
    job = work / f"kuaishou_{safe_name(vid, 40)}"
    job.mkdir(exist_ok=True)
    if force:
        _clear(job)
    title = ""
    if not (job / "source.mp4").exists():
        log("download", f"[kuaishou] {url[:90]} ...")
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.kuaishou.com/"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                html = r.read().decode("utf-8", "ignore")
        except Exception as e:
            raise RuntimeError(f"Không mở được trang Kuaishou: {e}") from e
        vurl, title = _kuaishou_extract(html)
        if not vurl:
            raise RuntimeError(
                "Không tìm thấy link video trong trang Kuaishou (video có thể đã xóa, riêng tư, "
                "hoặc Kuaishou đổi giao diện). Thử lại với link mới copy từ nút Chia sẻ, hoặc cấu hình "
                "lệnh ngoài lux trong download.external.kuaishou."
            )
        log("download", f"[kuaishou] {title[:60]} ...")
        _dl_file(vurl, job / "dl.mp4", referer=url)
        if (job / "dl.mp4").stat().st_size < 10_000:
            (job / "dl.mp4").unlink(missing_ok=True)
            raise RuntimeError("File tải về quá nhỏ, có thể Kuaishou đã chặn — thử lại sau hoặc dùng lệnh ngoài lux.")
        _to_mp4(job / "dl.mp4", job / "source.mp4")
        (job / "dl.mp4").unlink(missing_ok=True)
    if not (job / "meta.json").exists():
        _write_meta(job, {"source": url, "platform": "kuaishou", "id": vid, "title": title, "description": ""})
    return job


def _find_f2() -> str | None:
    """Tìm lệnh f2: trên PATH, hoặc trong .venv cạnh python đang chạy (pip install f2)."""
    for cand in (shutil.which("f2"), shutil.which("f2.exe")):
        if cand:
            return cand
    exe = Path(sys.executable).parent / ("f2.exe" if os.name == "nt" else "f2")
    return str(exe) if exe.exists() else None


def _from_f2(url: str, plat: str, work: Path, cfg, force: bool = False) -> Path:
    """Douyin không cần cookie: dùng f2 (tự ký msToken/a_bogus, tải bản không watermark)."""
    f2 = _find_f2()
    if not f2:
        raise RuntimeError(
            "Chưa cài f2 — công cụ tải Douyin không cần cookie. Cài bằng:\n"
            "  .venv\\Scripts\\python.exe -m pip install f2\n"
            "(chạy trong thư mục repo TMP Studio Colab), rồi thử lại."
        )
    m = re.search(r"/video/(\d{8,})", url)
    vid = m.group(1) if m else short_hash(url)
    job = work / f"{plat}_{safe_name(vid, 40)}"
    job.mkdir(exist_ok=True)
    if force:
        _clear(job)
    title = vid
    if not (job / "source.mp4").exists():
        raw = job / "raw"
        raw.mkdir(exist_ok=True)
        log("download", f"[{plat}/f2] {url[:80]} ...")
        cmd = [f2, "dy", "-u", url, "-M", "one", "-p", str(raw), "-f", "false", "-e", "60"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        vids = sorted((f for f in raw.rglob("*") if f.suffix.lower() in VIDEO_EXT), key=lambda f: f.stat().st_size)
        if not vids:
            shutil.rmtree(raw, ignore_errors=True)
            tail = (r.stdout[-800:] + "\n" + r.stderr[-800:]).strip()
            raise RuntimeError(f"f2 không tải được video Douyin (có thể Douyin chặn IP này):\n{tail}")
        if r.returncode != 0:
            log("download", "[douyin/f2] f2 báo lỗi nhưng vẫn có file video, dùng tiếp.")
        title = vids[-1].stem or vid
        _to_mp4(vids[-1], job / "source.mp4")
        shutil.rmtree(raw, ignore_errors=True)
    if not (job / "meta.json").exists():
        _write_meta(job, {"source": url, "platform": plat, "id": vid, "title": title, "description": ""})
    return job


def _from_douyin(url: str, work: Path, cfg, force: bool = False) -> Path:
    """Douyin: có cookie -> yt-dlp trước (chất lượng cao nhất); không có -> f2 trước (không cần cookie)."""
    d = cfg.download
    has_cookies = bool(d.cookies_file or d.cookies_from_browser)
    methods = (_from_ytdlp, _from_f2) if has_cookies else (_from_f2, _from_ytdlp)
    errs: list[str] = []
    for fn in methods:
        try:
            return fn(url, "douyin", work, cfg, force)
        except Exception as e:
            first = str(e).splitlines()[0][:200] if str(e) else type(e).__name__
            errs.append(f"{fn.__name__}: {first}")
            log("download", f"[douyin] {fn.__name__} lỗi, thử cách khác: {first}")
    raise RuntimeError("Không tải được video Douyin bằng cách nào:\n" + "\n".join(errs))


def _from_external(url: str, plat: str, cmd_tpl: str, work: Path, cfg, force: bool = False) -> Path:
    m = re.search(r"(\d{8,}|BV[0-9A-Za-z]{10})", url)
    vid = m.group(1) if m else short_hash(url)
    job = work / f"{plat}_{vid}"
    job.mkdir(exist_ok=True)
    if force:
        _clear(job)
    if not (job / "source.mp4").exists():
        raw = job / "raw"
        raw.mkdir(exist_ok=True)
        cmd = cmd_tpl.format(url=url, dir=str(raw), cookies=cfg.download.cookies_file or "")
        log("download", f"[{plat}] lệnh ngoài: {cmd}")
        r = subprocess.run(shlex.split(cmd, posix=False), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(f"Lệnh tải ngoài lỗi:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
        vids = sorted((f for f in raw.rglob("*") if f.suffix.lower() in VIDEO_EXT), key=lambda f: f.stat().st_size)
        if not vids:
            raise RuntimeError(f"Lệnh ngoài không tạo ra file video trong {raw}")
        _to_mp4(vids[-1], job / "source.mp4")
        shutil.rmtree(raw, ignore_errors=True)
    if not (job / "meta.json").exists():
        _write_meta(job, {"source": url, "platform": plat, "id": vid, "title": vid, "description": ""})
    return job
