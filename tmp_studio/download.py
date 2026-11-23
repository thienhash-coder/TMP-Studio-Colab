"""Tải video theo link (Douyin, Bilibili, Xiaohongshu, Weibo, Kuaishou...) hoặc nhận file có sẵn.

Backend:
  1. yt-dlp  (Bilibili, Douyin*, XiaoHongShu, Weibo, Ixigua, Toutiao, iQiyi, Youku, AcFun, Huya, Douyu, Zhihu...)
     *Douyin: yt-dlp đòi cookie "tươi" -> cấu hình download.cookies_file hoặc cookies_from_browser.
  2. Lệnh ngoài tùy chọn theo nền tảng (download.external), ví dụ lux / f2 / BBDown cho nền tảng
     yt-dlp chưa hỗ trợ (Kuaishou) hoặc khi extractor đang hỏng.
"""
from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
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
    "kuaishou": ("kuaishou.com", "gifshow.com"),
    "xiaohongshu": ("xiaohongshu.com", "xhslink.com"),
    "weibo": ("weibo.com", "weibo.cn"),
    "xigua": ("ixigua.com",),
    "toutiao": ("toutiao.com",),
}
SHORT_HOSTS = ("v.douyin.com", "b23.tv", "v.kuaishou.com", "xhslink.com", "t.cn")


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
