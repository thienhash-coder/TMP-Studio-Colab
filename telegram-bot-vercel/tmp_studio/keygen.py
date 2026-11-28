"""Tạo và giữ khoá ký bản quyền trên máy của tác giả.

Trước đây khoá riêng (để ký key kích hoạt) nằm trên VPS, trong container
iKey-bot, và chỉ khoá công khai mới nằm trong repo (`license_pubkey.txt`).
Từ nay tác giả tự giữ khoá riêng:

  1. Chạy trên CHÍNH máy của tác giả (không chạy trên máy khác, không chạy
     trên cloud), lệnh này sinh một cặp khoá Ed25519 mới:
         tmp-studio-colab-cli.cmd keygen generate
     - Khoá RIÊNG (seed 32 byte, base64url 43 ký tự) chỉ lưu ở
       ``%LOCALAPPDATA%\\TMP Studio Colab\\license_private.key`` — ngoài thư mục
       repo, ngoài gói phát hành, không bao giờ commit lên git.
       Mất file này là mất khả năng ký key mới cho cặp khoá đó: sao lưu
       nó vào chỗ an toàn (USB / trình quản lý mật khẩu), chỉ mình bạn giữ.
     - Khoá CÔNG KHAI (43 ký tự) ghi vào ``tmp_studio/license_pubkey.txt``,
       file này được commit, và `tmp_studio release` sẽ nhúng nó vào bản
       phát hành để app kiểm key.
  2. Ký key cho một máy bằng khoá riêng đó, cũng trên máy của tác giả:
         tmp-studio-colab-cli.cmd keygen sign --fingerprint <mã máy 32 ký tự hex> --customer <tên khách> --days 365
     Key trả về có đúng định dạng mà `tmp_studio/license.py` kiểm:
     ``<payload>.<chữ ký>``, payload là JSON
     {"app": "TMP-Studio-Colab", "license_id", "customer", "issued",
      "features": ["full"], "fingerprint": ..., "expires": ...}.

CẢNH BÁO: tạo cặp khoá mới làm khoá công khai trong bản phát hành đổi,
nên mọi key cũ do cặp khoá trước (bot trên VPS) cấp sẽ KHÔNG còn chạy
nữa và phải cấp lại bằng khoá mới. Chỉ tạo cặp mới khi bạn đã sẵn sàng
cấp lại key cho các máy đang dùng.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import _ed25519 as ed
from . import license as lic

PRIVATE_FILE = "license_private.key"
PUBKEY_FILE = "license_pubkey.txt"
FP_RE = re.compile(r"^[0-9a-f]{32}$")


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_private_path() -> Path:
    """Khoá riêng mặc định: ngoài repo, cùng chỗ với key kích hoạt đã lưu."""
    return lic.data_dir() / PRIVATE_FILE


def default_pubkey_path() -> Path:
    return repo_root() / "tmp_studio" / PUBKEY_FILE


def _read_seed(path: Path) -> bytes:
    """Đọc seed 32 byte từ file khoá riêng (bỏ dòng # và khoảng trắng)."""
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.strip().startswith("#")]
    if len(lines) != 1:
        raise RuntimeError(f"File khoá riêng {path} không đúng dạng: phải có đúng một dòng khoá.")
    try:
        seed = _b64d(lines[0])
    except ValueError:
        raise RuntimeError(f"File khoá riêng {path} không đọc được: không phải base64url.")
    if len(seed) != 32:
        raise RuntimeError(f"File khoá riêng {path} không đúng dạng: seed phải đúng 32 byte.")
    return seed


def _write_private(path: Path, seed: bytes) -> None:
    path = path.resolve()
    root = repo_root()
    if path == root or root in path.parents:
        raise RuntimeError(
            f"Không ghi khoá riêng vào trong repo ({path}). "
            "Khoá riêng phải nằm ngoài repo, ví dụ %LOCALAPPDATA%\\TMP Studio Colab\\license_private.key, "
            "để nó không bao giờ lọt lên git hay vào gói phát hành.")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(
        "# KHOÁ RIÊNG ký bản quyền TMP Studio Colab — CHỈ MÌNH BẠN GIỮ, KHÔNG BAO GIỜ GỬI CHO AI, KHÔNG COMMIT LÊN GIT.\n"
        "# Mất file này là mất khả năng ký key mới cho cặp khoá này. Sao lưu vào chỗ an toàn.\n"
        + _b64e(seed) + "\n",
        encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def _write_pubkey(path: Path, pub_b64: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(
        "# Dán vào dòng dưới cùng khoá CÔNG KHAI TMP Studio Colab mà lệnh keygen sinh ra trên máy tác giả:\n"
        "#     tmp-studio-colab-cli.cmd keygen generate\n"
        "# Một dòng 43 ký tự. Khoá công khai đưa lên git được. Không bao giờ dán khoá bí mật vào đây.\n"
        "# Có dòng khoá thì `tmp-studio-colab-cli.cmd release` ra bản khoá bản quyền; chưa có thì lệnh đó từ chối (trừ khi thêm --free).\n"
        "# LƯU Ý: tạo cặp khoá mới làm mọi key cũ do cặp khoá trước cấp hết hiệu lực, phải cấp lại.\n"
        + pub_b64 + "\n",
        encoding="utf-8")
    os.replace(tmp, path)


def generate(private_path: Path | None = None, pubkey_path: Path | None = None,
             force: bool = False) -> tuple[str, str]:
    """Sinh cặp khoá mới. Trả về (khoá riêng base64url, khoá công khai base64url)."""
    private_path = (private_path or default_private_path()).resolve()
    pubkey_path = (pubkey_path or default_pubkey_path()).resolve()
    if private_path.is_file() and not force:
        raise RuntimeError(
            f"Đã có khoá riêng ở {private_path}. Tạo cặp mới sẽ làm mọi key cũ hết hiệu lực. "
            "Muốn ghi đè thật thì thêm --force, và nhớ sao lưu khoá riêng cũ trước.")
    seed = secrets.token_bytes(32)
    pub = ed.publickey(seed)
    _write_private(private_path, seed)
    _write_pubkey(pubkey_path, _b64e(pub))
    return _b64e(seed), _b64e(pub)


def public_key_of(seed: bytes) -> str:
    return _b64e(ed.publickey(seed))


def build_token(seed: bytes, fingerprint: str, customer: str, days: int = 365,
                license_id: str | None = None, expires: str | None = None,
                features: list[str] | None = None) -> str:
    """Ký một key kích hoạt cho đúng một mã máy, đúng định dạng license.py kiểm."""
    fingerprint = fingerprint.strip().lower()
    if not FP_RE.match(fingerprint):
        raise RuntimeError("Mã máy phải đúng 32 ký tự hex (0-9a-f), lấy bằng: tmp-studio-colab-cli.cmd license")
    if not customer.strip():
        raise RuntimeError("Thiếu tên khách (--customer).")
    now = datetime.now(timezone.utc)
    if expires:
        exp = datetime.fromisoformat(expires)
        exp = exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc)
    elif days and days > 0:
        exp = now + timedelta(days=days)
    else:
        exp = None
    claims = {
        "app": "TMP-Studio-Colab",
        "license_id": license_id or uuid.uuid4().hex[:12],
        "customer": customer.strip(),
        "issued": now.isoformat(timespec="seconds"),
        "features": features or ["full"],
        "fingerprint": fingerprint,
        "expires": exp.isoformat(timespec="seconds") if exp else None,
    }
    payload = json.dumps(claims, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = ed.sign(seed, payload)
    return _b64e(payload) + "." + _b64e(sig)


def cmd_generate(a) -> int:
    _seed, pub = generate(
        Path(a.private_out) if a.private_out else None,
        Path(a.pubkey_out) if a.pubkey_out else None,
        force=a.force)
    print(f"Đã tạo cặp khoá mới. Khoá công khai (đã ghi vào tmp_studio/{PUBKEY_FILE}):\n{pub}")
    print("Khoá RIÊNG chỉ nằm trên máy này, không in ra đây, không commit lên git. Sao lưu file khoá riêng ngay.")
    print("CẢNH BÁO: từ bản phát hành dùng khoá công khai mới trở đi, mọi key cũ đều hết hiệu lực và phải cấp lại.")
    return 0


def cmd_public(a) -> int:
    seed = _read_seed(Path(a.private) if a.private else default_private_path())
    pub = public_key_of(seed)
    if a.write_pubkey:
        _write_pubkey(Path(a.pubkey_out) if a.pubkey_out else default_pubkey_path(), pub)
        print(f"Đã ghi khoá công khai vào tmp_studio/{PUBKEY_FILE}.")
    print(pub)
    return 0


def cmd_sign(a) -> int:
    seed = _read_seed(Path(a.private) if a.private else default_private_path())
    token = build_token(seed, a.fingerprint, a.customer, days=a.days,
                        license_id=a.license_id, expires=a.expires)
    print(token)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tmp_studio keygen",
                                description="Tạo cặp khoá ký bản quyền và ký key — chỉ chạy trên máy tác giả.")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="tạo cặp khoá Ed25519 mới, khoá riêng giữ trên máy này")
    g.add_argument("--private-out", help="chỗ lưu khoá riêng (mặc định: %%LOCALAPPDATA%%\\TMP Studio Colab\\license_private.key)")
    g.add_argument("--pubkey-out", help="chỗ ghi khoá công khai (mặc định: tmp_studio/license_pubkey.txt)")
    g.add_argument("--force", action="store_true", help="ghi đè khoá riêng đã có (làm key cũ hết hiệu lực)")
    g.set_defaults(fn=cmd_generate)

    u = sub.add_parser("public", help="in khoá công khai của khoá riêng đang giữ")
    u.add_argument("--private", help="file khoá riêng (mặc định như trên)")
    u.add_argument("--write-pubkey", action="store_true", help="ghi lại khoá công khai vào tmp_studio/license_pubkey.txt")
    u.add_argument("--pubkey-out", help="chỗ ghi khoá công khai khi dùng --write-pubkey")
    u.set_defaults(fn=cmd_public)

    s = sub.add_parser("sign", help="ký một key kích hoạt cho một mã máy")
    s.add_argument("--private", help="file khoá riêng (mặc định như trên)")
    s.add_argument("--fingerprint", required=True, help="mã máy 32 ký tự hex của máy cần cấp key")
    s.add_argument("--customer", required=True, help="tên khách / tài khoản Telegram")
    s.add_argument("--days", type=int, default=365, help="số ngày hiệu lực (mặc định 365)")
    s.add_argument("--expires", help="ngày hết hạn YYYY-MM-DD, ưu tiên hơn --days")
    s.add_argument("--license-id", help="mã key, mặc định sinh ngẫu nhiên 12 ký tự")
    s.set_defaults(fn=cmd_sign)
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return a.fn(a)
    except (OSError, RuntimeError, ValueError) as e:
        print(f"LỖI: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
