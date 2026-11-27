"""API phụ cho giao diện web: Giọng của tôi (mẫu giọng tự thu cho VieNeu), Trang chủ, Thư viện và Thumbnail.
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path
from urllib.parse import quote

from fastapi import Body, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from ..util import ROOT

MAX_UPLOAD = 25 * 1024 * 1024


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(404, (e.args[0] if e.args else "") or "Không tìm thấy")


async def _read_body(request: Request, limit: int = MAX_UPLOAD) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "File quá lớn (tối đa 25 MB)")
    if not data:
        raise HTTPException(400, "File rỗng")
    return bytes(data)


def mount(app, st) -> None:
    """Gắn các API vào app. st là Studio (cấu hình, hàng đợi)."""

    # ------------------------------------------------------------------ Giọng của tôi (mẫu giọng tự thu cho VieNeu)
    @app.get("/api/myvoices")
    def myvoices_list():
        from .. import myvoice
        return {"items": myvoice.list_voices()}

    @app.post("/api/myvoices")
    async def myvoices_add(request: Request, name: str = "", gender: str = ""):
        from .. import myvoice
        data = await _read_body(request)
        try:
            return await run_in_threadpool(myvoice.add, data, name, gender)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.put("/api/myvoices/{vid}")
    def myvoices_rename(vid: str, body: dict = Body(...)):
        from .. import myvoice
        try:
            return myvoice.rename(vid, str(body.get("name") or ""))
        except FileNotFoundError as e:
            raise _not_found(e) from None

    @app.delete("/api/myvoices/{vid}")
    def myvoices_delete(vid: str):
        from .. import myvoice
        if not myvoice.delete(vid):
            raise HTTPException(404, "Không có giọng này")
        return {"ok": True}

    @app.get("/api/myvoices/{vid}/sample")
    def myvoices_sample(vid: str):
        from .. import myvoice
        f = myvoice.path_of(vid)
        if f is None:
            raise HTTPException(404, "Không có giọng này")
        return FileResponse(f, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    # ------------------------------------------------------------------ Trang chủ
    gpu_cache: dict[str, str] = {}

    def gpu_name() -> str:
        if "name" not in gpu_cache:
            try:
                r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True, timeout=8)
                gpu_cache["name"] = r.stdout.strip().splitlines()[0].replace(", ", " · ") if r.returncode == 0 and r.stdout.strip() else ""
            except (OSError, subprocess.SubprocessError, IndexError):
                gpu_cache["name"] = ""
        return gpu_cache["name"]

    def _merges():
        from ..montage import MergeStore
        return MergeStore(st.work() / ".merges")

    def _collect(limit: int | None = 40, sizes: bool = False) -> list[dict]:
        """Mọi thứ đã làm, mới nhất trước. limit: số mục tối đa của mỗi loại (Trang chủ chỉ cần ít). sizes: kèm dung lượng (Thư viện)."""
        from .. import library as lib
        q = lambda x: quote(str(x), safe="")      # noqa: E731
        out_dir = Path(st.cfg().output_dir)
        cut = (lambda xs: xs[:limit]) if limit else (lambda xs: xs)
        items = []
        w = st.work()
        if w.exists():
            busy = st.busy_jobs()
            jobs = cut(sorted(lib.job_dirs(w), key=lambda p: -(p / "meta.json").stat().st_mtime))
            for p in jobs:
                try:
                    j = st.job_summary(p, busy)
                except Exception:      # noqa: BLE001 — một video hỏng không làm hỏng trang chủ
                    continue
                title = j.get("title_vi") or ""
                if not title:
                    try:
                        title = thumbs_mod.job_text(p)[0]
                    except Exception:      # noqa: BLE001
                        title = ""
                done = bool(j.get("output"))
                updated = max((p / f).stat().st_mtime for f in ("meta.json", "final.mp4", "segments.json") if (p / f).exists())
                it = {"kind": "job", "id": j["id"], "title": title or j.get("title") or j["id"], "updated": updated, "thumb": j["thumb"],
                      "status": "Đang xử lý" if j.get("busy") else ("Đã xuất video" if done else "Chưa xong"), "done": done,
                      "href": f"#/studio/{q(j['id'])}", "busy": bool(j.get("busy"))}
                if sizes:
                    outs = lib.job_outputs(p, out_dir)
                    it.update(size=lib.tree_size(p), out_size=sum(lib.tree_size(f) for f in outs), outputs=len(outs),
                              video=f"/api/jobs/{q(j['id'])}/media/final.mp4" if (p / "final.mp4").exists() else "",
                              thumb_href=f"#/thumb/job/{q(j['id'])}", duration=j.get("duration") or 0, platform=j.get("platform") or "",
                              original=j.get("title") or "")
                items.append(it)
        if sizes:      # Trang chủ không hiện bản ghép (đã có trang Ghép video); Thư viện thì phải đủ để dọn được
            for m in _merges().items():
                p = Path(m["path"])
                items.append({"kind": "merge", "id": m["id"], "title": m.get("name") or p.stem, "updated": m.get("created") or 0,
                              "thumb": f"/api/merges/{q(m['id'])}/thumb", "status": "Video ghép", "done": True, "href": "#/merge",
                              "video": f"/api/merges/{q(m['id'])}/video", "size": lib.tree_size(p), "duration": m.get("duration") or 0})
        items.sort(key=lambda x: -(x.get("updated") or 0))
        return items

    @app.get("/api/home")
    def home():
        import shutil as _sh
        from .. import editor as ed
        from .. import imagegen
        from .. import myvoice
        q = lambda x: quote(str(x), safe="")      # noqa: E731
        items = _collect(40)
        w = st.work()
        running = []
        with st.lock:
            for it in st.items:
                if it["state"] in ("queued", "running"):
                    running.append({"kind": "queue", "prefetch": it.get("kind") == "prefetch", "title": it.get("title") or "", "state": it["state"], "progress": it.get("progress"),
                                    "message": it.get("message") or "", "href": f"#/studio/{q(it['job'])}" if it.get("job") else ("#/home" if it.get("kind") == "prefetch" else "#/library")})
        try:
            du = _sh.disk_usage(w if w.exists() else ROOT)
            disk = {"free_gb": round(du.free / 1e9, 1), "total_gb": round(du.total / 1e9, 1), "path": str((w if w.exists() else ROOT).resolve().anchor)}
        except OSError:
            disk = None
        return {"items": items[:24], "counts": {k: sum(1 for x in items if x["kind"] == k) for k in ("job",)},
                "running": running, "image_providers": imagegen.public(), "editor": ed.available(), "gpu": gpu_name(), "disk": disk,
                "my_voices": len(myvoice.list_voices()), "first_run": not items}

    # ------------------------------------------------------------------ Thư viện: xem, xóa, dọn dung lượng
    from .. import library as lib_mod
    models_size: dict[str, tuple[float, int]] = {}

    def busy_stories() -> set[str]:
        """Không còn câu chuyện hay quy trình nào chạy nữa nên không có gì phải giữ lại khi dọn dẹp."""
        return set()

    def _disk() -> dict | None:
        import shutil as _sh
        w = st.work()
        try:
            du = _sh.disk_usage(w if w.exists() else ROOT)
            return {"free": du.free, "total": du.total, "path": str((w if w.exists() else ROOT).resolve().anchor)}
        except OSError:
            return None

    @app.get("/api/library")
    def library():
        items = _collect(None, sizes=True)
        return {"items": items, "counts": {k: sum(1 for x in items if x["kind"] == k) for k in ("job", "merge")},
                "output_dir": str(Path(st.cfg().output_dir).resolve())}

    @app.get("/api/library/storage")
    def library_storage():
        from ..util import hf_cache_dir
        cfg = st.cfg()
        hf = hf_cache_dir()
        # mô hình AI vài GB, ít khi đổi: tính lại sau 10 phút
        at, size = models_size.get("hf", (0.0, -1))
        parts = lib_mod.storage(st.work(), Path(cfg.output_dir), None)
        if time.time() - at > 600 or size < 0:
            size = lib_mod.tree_size(hf) if hf.is_dir() else 0
            models_size["hf"] = (time.time(), size)
        if size:
            parts.append({"id": "models", "label": "Mô hình AI (dùng chung)", "bytes": size})
        plan = lib_mod.cleanup_plan(st.work(), Path(cfg.output_dir), st.busy_jobs(), busy_stories())
        return {"parts": parts, "cleanable": lib_mod.plan_summary(plan), "disk": _disk()}

    @app.post("/api/library/cleanup")
    def library_cleanup(body: dict = Body(default={})):
        groups = [g for g in body.get("groups") or [] if g in lib_mod.GROUPS]
        if not groups:
            raise HTTPException(400, "Chưa chọn mục nào để dọn")
        plan = lib_mod.cleanup_plan(st.work(), Path(st.cfg().output_dir), st.busy_jobs(), busy_stories())
        freed = failed = 0
        for g in groups:
            f, n = lib_mod.remove_paths(plan[g])
            freed, failed = freed + f, failed + n
        return {"freed": freed, "failed": failed, "disk": _disk()}

    @app.post("/api/library/delete")
    def library_delete(body: dict = Body(...)):
        """Xóa nhiều mục một lần. outputs: xóa luôn video đã xuất trong thư mục output (mặc định giữ lại)."""
        items = body.get("items")
        if not isinstance(items, list) or not items:
            raise HTTPException(400, "Chưa chọn mục nào")
        with_outputs = bool(body.get("outputs"))
        out_dir = Path(st.cfg().output_dir)
        bjobs = st.busy_jobs()
        freed, done, errors = 0, [], []
        for it in items[:500]:
            kind, iid = str((it or {}).get("kind") or ""), str((it or {}).get("id") or "")
            try:
                if kind == "job":
                    p = st.job_dir(iid)
                    if iid in bjobs:
                        raise RuntimeError("đang xử lý")
                    paths = [p] + (lib_mod.job_outputs(p, out_dir) if with_outputs else [])
                elif kind == "merge":
                    rec = _merges().get(iid)
                    if not rec:
                        raise RuntimeError("không còn")
                    size = lib_mod.tree_size(Path(rec["path"]))
                    try:
                        _merges().remove(iid)
                    except PermissionError:
                        raise RuntimeError("file đang được mở") from None
                    freed += size
                    done.append({"kind": kind, "id": iid})
                    continue
                else:
                    raise RuntimeError("không rõ loại")
            except HTTPException as e:
                errors.append({"kind": kind, "id": iid, "error": str(e.detail)})
                continue
            except RuntimeError as e:
                errors.append({"kind": kind, "id": iid, "error": str(e)})
                continue
            f, n = lib_mod.remove_paths(paths)
            freed += f
            if n:
                errors.append({"kind": kind, "id": iid, "error": "một vài file đang được mở, chưa xóa hết"})
            else:
                done.append({"kind": kind, "id": iid})
        return {"freed": freed, "deleted": done, "errors": errors, "disk": _disk()}

    # ------------------------------------------------------------------ Thumbnail (trang thay cho Sửa ảnh)
    from .. import thumbs as thumbs_mod

    def _thumb_target(kind: str, tid: str) -> tuple[Path, dict]:
        """Thư mục lưu thumbnail và thông tin của video nguồn."""
        if kind == "job":
            from ..pipeline import load_json
            p = st.job_dir(tid)
            if not (p / "meta.json").exists():
                raise HTTPException(404, "Không có video này")
            meta = load_json(p / "meta.json") or {}
            title, _ = thumbs_mod.job_text(p)
            return p, {"title": title, "aspect": "9:16" if (meta.get("height") or 0) > (meta.get("width") or 0) else "16:9",
                       "video": f"/api/jobs/{quote(tid, safe='')}/media/final.mp4" if (p / "final.mp4").exists() else None,
                       "duration": meta.get("duration") or 0}
        raise HTTPException(404, "Không rõ loại video")

    @app.get("/api/thumbs/sources")
    def thumbs_sources():
        items = thumbs_mod.job_sources(st)
        items.sort(key=lambda x: x.get("updated") or 0, reverse=True)
        return {"items": items}

    @app.get("/api/thumbs/{kind}/{tid}")
    def thumbs_get(kind: str, tid: str):
        folder, info = _thumb_target(kind, tid)
        bgs = thumbs_mod.job_backgrounds(folder)
        img = folder / "cover.jpg"
        q = f"/api/thumbs/{kind}/{quote(tid, safe='')}"
        return {**info, "kind": kind, "id": tid, "backgrounds": bgs, "project": thumbs_mod.load_project(folder),
                "image": f"{q}/image?v={int(img.stat().st_mtime)}" if img.is_file() else None}

    @app.get("/api/thumbs/{kind}/{tid}/image")
    def thumbs_image(kind: str, tid: str):
        folder, _ = _thumb_target(kind, tid)
        img = folder / "cover.jpg"
        if not img.is_file():
            raise HTTPException(404, "Chưa có thumbnail")
        return FileResponse(img, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})

    @app.put("/api/thumbs/{kind}/{tid}")
    async def thumbs_save(kind: str, tid: str, request: Request, aspect: str = ""):
        folder, _ = _thumb_target(kind, tid)
        data = await _read_body(request)
        try:
            dst = await run_in_threadpool(thumbs_mod.save_job_thumb, folder, data, aspect)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return {"path": str(dst.resolve()), "url": f"/api/thumbs/{kind}/{quote(tid, safe='')}/image?v={int(time.time() * 1000)}"}

    @app.put("/api/thumbs/{kind}/{tid}/project")
    def thumbs_project(kind: str, tid: str, body: dict = Body(...)):
        folder, _ = _thumb_target(kind, tid)
        try:
            thumbs_mod.save_project(folder, body)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return {"ok": True}

    @app.post("/api/thumbs/{kind}/{tid}/suggest")
    def thumbs_suggest(kind: str, tid: str):
        folder, _ = _thumb_target(kind, tid)
        title, text = thumbs_mod.job_text(folder)
        try:
            return {"items": thumbs_mod.suggest_texts(st.cfg(), title, text)}
        except RuntimeError as e:      # chưa kết nối AI, hoặc AI trả rỗng
            raise HTTPException(400, str(e)) from None

    THUMB_BG = re.compile(r"[0-9a-f]{16}\.jpg")

    @app.put("/api/thumb-bg")
    async def thumbs_bg_upload(request: Request):
        """Ảnh nền tự tải lên: lưu lại để mở bản thiết kế lần sau vẫn có ảnh."""
        import hashlib
        data = await _read_body(request)
        try:
            im = thumbs_mod._check_image(data)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        d = st.work() / ".thumbs"
        d.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha1(data).hexdigest()[:16] + ".jpg"
        if not (d / name).exists():
            im.thumbnail((3840, 3840))
            im.save(d / name, "JPEG", quality=93)
        return {"url": f"/api/thumb-bg/{name}"}

    @app.get("/api/thumb-bg/{name}")
    def thumbs_bg(name: str):
        f = st.work() / ".thumbs" / name
        if not THUMB_BG.fullmatch(name) or not f.is_file():
            raise HTTPException(404, "Không có ảnh này")
        return FileResponse(f, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

__all__ = ["mount", "ROOT"]
