"""Shared Java Edition resource pack library. Uploads never change a running server."""
from __future__ import annotations

import json
import ipaddress
import os
import re
import stat
import tempfile
import zipfile
import zlib
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from threading import Lock
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import jar_cache
from ..config import DATA_DIR
from ..database import get_db
from ..deps import require_helper
from ..models import SystemSettings
from ..server_files import _parts

router = APIRouter(prefix="/resource-packs", tags=["resource-packs"], dependencies=[Depends(require_helper)])
public_router = APIRouter(prefix="/resource-packs/public", tags=["resource-packs"])
LIBRARY = DATA_DIR / "library" / "resource-packs"
MAX_BYTES = 512 * 1024 ** 2
MAX_METADATA = 1024 ** 2
_lock = Lock()


class Pack(BaseModel):
    file_name: str
    size: int
    sha1: str
    uploaded_at: datetime
    description: str
    pack_format: str
    public_url: str | None = None


def validate_url(value: str, *, base: bool = False) -> str:
    """Only validate syntax. The panel never fetches an administrator's external pack URL."""
    try:
        if (len(value) > 8192 or re.search(r"[\s\\#\x00-\x1f\x7f]", value)
                or re.search(r"%(?![0-9a-fA-F]{2})", value)):
            raise ValueError
        parts = urlsplit(value)
        if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
                or parts.port == 0 or parts.netloc.endswith(":") or "%" in parts.hostname):
            raise ValueError
        if base:
            host = parts.hostname.rstrip(".")
            if "?" in value or host == "localhost" or host.endswith((".localhost", ".local")):
                raise ValueError
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                if "." not in host or re.fullmatch(r"[0-9.]+", host):
                    raise ValueError
            else:
                if not address.is_global or address.is_multicast:
                    raise ValueError
        return value
    except ValueError as exc:
        raise HTTPException(400, "请填写有效的 HTTP 或 HTTPS 资源包直链，不含账号、密码或片段") from exc


def public_base(db: Session = Depends(get_db)) -> str | None:
    settings = db.get(SystemSettings, 1)
    base = (settings.base_url or "").strip().rstrip("/") if settings else ""
    # Never use a request's Host header to construct persistent player downloads.
    try:
        return validate_url(base, base=True) if base else None
    except HTTPException:
        return None


def _file(name: str) -> Path:
    if (len(_parts(name)) != 1 or not name.lower().endswith(".zip")
            or not name[:-4].strip() or len(name.encode()) > 240):
        raise HTTPException(400, "请使用有效的 ZIP 文件名")
    path = LIBRARY / name
    if LIBRARY.is_symlink() or path.is_symlink():
        raise HTTPException(400, "资源包目录和文件不能是链接")
    return path


def _description(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(_description(part) for part in value)
    if isinstance(value, dict):
        return _description(value.get("text", value.get("translate"))) + _description(value.get("extra"))
    return ""


def _format(value) -> str:
    if isinstance(value, list) and 1 <= len(value) <= 2 and all(type(v) is int and v >= 0 for v in value):
        return ".".join(map(str, value))
    if type(value) is int and value >= 0:
        return str(value)
    raise HTTPException(400, "pack.mcmeta 中的资源包格式编号无效")


def _metadata(path: Path) -> tuple[str, str]:
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 100_000:
                raise HTTPException(400, "资源包中的文件过多")
            for entry in entries:
                parts = entry.filename.replace("\\", "/").split("/")
                if (parts[0] == "" or ".." in parts or ":" in parts[0] or entry.flag_bits & 1
                        or stat.S_ISLNK(entry.external_attr >> 16)):
                    raise HTTPException(400, "资源包包含不安全路径、链接或加密文件")
            meta = [e for e in entries if e.filename == "pack.mcmeta"]
            if len(meta) != 1 or meta[0].file_size > MAX_METADATA:
                raise HTTPException(400, "ZIP 根目录需要一个不超过 1 MiB 的 pack.mcmeta")
            pack = json.loads(archive.read(meta[0]).decode("utf-8-sig"))["pack"]
            if not isinstance(pack, dict):
                raise ValueError
            if "min_format" in pack and "max_format" in pack:
                lo, hi = _format(pack["min_format"]), _format(pack["max_format"])
                fmt = lo if lo == hi else f"{lo} – {hi}"
            else:
                fmt = _format(pack.get("pack_format"))
            description = re.sub(r"§[0-9a-fk-orx]", "", _description(pack.get("description")), flags=re.I)
            return fmt, description.strip()[:500]
    except (zipfile.BadZipFile, ValueError, TypeError, KeyError, RecursionError,
            RuntimeError, EOFError, zlib.error) as exc:
        raise HTTPException(400, "无法读取资源包，请检查 ZIP 和 pack.mcmeta") from exc


@lru_cache(maxsize=256)
def _inspect(path: Path, size: int, modified: int, inode: int) -> Pack:
    fmt, description = _metadata(path)
    return Pack(file_name=path.name, size=size, sha1=jar_cache.compute(path),
                uploaded_at=datetime.fromtimestamp(modified / 1e9, timezone.utc),
                description=description, pack_format=fmt)


def _existing(name: str) -> Path:
    path = _file(name)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise HTTPException(404, "资源包不存在")
    return path


def pack_info(name: str, base: str | None) -> Pack:
    path = _existing(name)
    info = path.stat()
    pack = _inspect(path, info.st_size, info.st_mtime_ns, info.st_ino)
    if base:
        url = f"{base}/api/resource-packs/public/{pack.sha1}/{quote(name, safe='')}"
        return pack.model_copy(update={"public_url": url})
    return pack


@public_router.head("/{sha1}/{file_name}", summary="查看公开资源包的下载信息", name="head_public_pack")
@public_router.get("/{sha1}/{file_name}", summary="玩家直链下载资源包")
def public_pack(sha1: str, file_name: str) -> FileResponse:
    """玩家无需登录。请使用资源包库返回的 public_url，删除或更换文件后原地址失效。"""
    if not re.fullmatch(r"[0-9a-f]{40}", sha1):
        raise HTTPException(404, "资源包不存在")
    try:
        pack = pack_info(file_name, None)
    except (HTTPException, FileNotFoundError):
        raise HTTPException(404, "资源包不存在") from None
    if pack.sha1 != sha1:
        raise HTTPException(404, "资源包已更换")
    return FileResponse(LIBRARY / file_name, media_type="application/zip", filename=file_name,
                        headers={"Cache-Control": "public, no-cache", "X-Content-Type-Options": "nosniff"})


@router.get("", summary="列出资源包")
def list_resource_packs(base: str | None = Depends(public_base)) -> list[Pack]:
    if not LIBRARY.is_dir():
        return []
    packs = []
    for path in LIBRARY.iterdir():
        if not path.name.lower().endswith(".zip"):
            continue
        try:
            packs.append(pack_info(path.name, base))
        except (FileNotFoundError, HTTPException):
            continue
    return sorted(packs, key=lambda p: p.uploaded_at, reverse=True)


@router.post("/upload", status_code=201, summary="上传材质包 ZIP")
def upload_resource_pack(file: UploadFile = File(...), base: str | None = Depends(public_base)) -> Pack:
    """文件上限 512 MiB。ZIP 根目录必须包含 pack.mcmeta，同名文件返回 409。持有直链的玩家均可下载。"""
    target = _file(file.filename or "")
    LIBRARY.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(dir=LIBRARY, delete=False, suffix=".part")
    temp = Path(stream.name)
    try:
        with stream:
            while chunk := file.file.read(1024 ** 2):
                if stream.tell() + len(chunk) > MAX_BYTES:
                    raise HTTPException(413, "资源包不能超过 512 MiB")
                stream.write(chunk)
        _metadata(temp)
        with _lock:
            if any(p.name.casefold() == target.name.casefold() for p in LIBRARY.iterdir()):
                raise HTTPException(409, "同名资源包已存在，请重命名后再上传")
            os.replace(temp, target)
        return pack_info(target.name, base)
    finally:
        temp.unlink(missing_ok=True)


@router.get("/{file_name}/download", summary="下载资源包 ZIP")
def download_resource_pack(file_name: str) -> FileResponse:
    return FileResponse(_existing(file_name), media_type="application/zip", filename=file_name)


@router.delete("/{file_name}", summary="删除资源包")
def delete_resource_pack(file_name: str) -> dict:
    with _lock:
        _existing(file_name).unlink()
    return {"ok": True}
