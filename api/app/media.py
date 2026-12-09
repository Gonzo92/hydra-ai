"""Per-user media storage for multimodal messages.

Files live outside the database in a private directory owned by the service,
named by a random id; the database keeps the metadata and the SHA-256 so the
same image is never stored twice. Access is always owner-scoped.

Privacy: EXIF is stripped without re-encoding (the JPEG APP1 segment and the PNG
eXIf chunk are removed), so GPS coordinates and camera serials never leave the
phone.
"""
from __future__ import annotations

import hashlib
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

from .db import db

ROOT = Path(os.getenv("HYDRA_MEDIA_DIR", "/data/media"))
MAX_BYTES = int(os.getenv("HYDRA_MEDIA_MAX_BYTES", str(8 * 1024 * 1024)))
MAX_PIXELS = int(os.getenv("HYDRA_MEDIA_MAX_PIXELS", "40000000"))
QUOTA_BYTES = int(os.getenv("HYDRA_MEDIA_QUOTA_BYTES", str(200 * 1024 * 1024)))
QUOTA_ITEMS = int(os.getenv("HYDRA_MEDIA_QUOTA_ITEMS", "500"))
RETENTION_DAYS = int(os.getenv("HYDRA_MEDIA_RETENTION_DAYS", "90"))

ALLOWED = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
}


def _owner_dir(owner: str) -> Path:
    path = ROOT / str(owner)
    path.mkdir(parents=True, exist_ok=True)
    return path


def strip_exif(data: bytes, mime: str) -> bytes:
    """Remove metadata segments without decoding the image."""
    if mime == "image/jpeg":
        out = bytearray(data[:2])
        i = 2
        while i + 4 <= len(data):
            if data[i] != 0xFF:
                out.extend(data[i:])
                break
            marker = data[i + 1]
            if marker in (0xD8, 0xD9):
                out.extend(data[i:i + 2])
                i += 2
                continue
            if i + 4 > len(data):
                out.extend(data[i:])
                break
            length = int.from_bytes(data[i + 2:i + 4], "big")
            segment = data[i:i + 2 + length]
            # APP1 = EXIF/XMP, APP13 = IPTC/Photoshop
            if marker in (0xE1, 0xED):
                i += 2 + length
                continue
            out.extend(segment)
            i += 2 + length
        if i < len(data):
            out.extend(data[i:])
        return bytes(out)
    if mime == "image/png":
        out = bytearray(data[:8])
        i = 8
        while i + 8 <= len(data):
            length = int.from_bytes(data[i:i + 4], "big")
            ctype = data[i + 4:i + 8]
            chunk = data[i:i + 12 + length]
            if ctype not in (b"eXIf", b"tEXt", b"iTXt", b"zTXt"):
                out.extend(chunk)
            i += 12 + length
        if i < len(data):
            out.extend(data[i:])
        return bytes(out)
    return data


def image_size(data: bytes, mime: str) -> tuple[int | None, int | None]:
    """Dimensions straight from the header (no decoding, no dependency)."""
    try:
        if mime == "image/png" and data[12:16] == b"IHDR":
            return (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"))
        if mime == "image/jpeg":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    return (None, None)
                marker = data[i + 1]
                length = int.from_bytes(data[i + 2:i + 4], "big")
                if marker in (0xC0, 0xC1, 0xC2):
                    height = int.from_bytes(data[i + 5:i + 7], "big")
                    width = int.from_bytes(data[i + 7:i + 9], "big")
                    return (width, height)
                i += 2 + length
        if mime == "image/webp" and data[12:16] == b"VP8X":
            width = int.from_bytes(data[24:27], "little") + 1
            height = int.from_bytes(data[27:30], "little") + 1
            return (width, height)
    except Exception:  # noqa: BLE001
        pass
    return (None, None)


def store(owner: str, data: bytes, mime: str, original_name: str | None = None) -> dict:
    if mime not in ALLOWED:
        raise HTTPException(status_code=415, detail={"error": "unsupported_media_type", "mime": mime})
    if not data:
        raise HTTPException(status_code=400, detail="empty file")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail={
            "error": "file_too_large", "limit_bytes": MAX_BYTES})

    if mime.startswith("image/"):
        data = strip_exif(data, mime)
        width, height = image_size(data, mime)
        if width and height and width * height > MAX_PIXELS:
            raise HTTPException(status_code=413, detail={"error": "image_too_large"})
    else:
        width = height = None

    state = quota_state(owner)
    if state["items"] >= QUOTA_ITEMS:
        raise HTTPException(status_code=413, detail={
            "error": "media_quota_items", "limit": QUOTA_ITEMS, "used": state["items"]})
    if state["bytes"] + len(data) > QUOTA_BYTES:
        raise HTTPException(status_code=413, detail={
            "error": "media_quota_bytes", "limit_bytes": QUOTA_BYTES,
            "used_bytes": state["bytes"]})

    digest = hashlib.sha256(data).hexdigest()
    existing = db.fetch_one(
        "SELECT id, mime, width, height FROM media WHERE owner_id = %s AND sha256 = %s",
        (owner, digest))
    if existing:
        return {"id": str(existing["id"]), "mime": existing["mime"],
                "width": existing["width"], "height": existing["height"], "reused": True}

    media_id = uuid.uuid4()
    path = _owner_dir(owner) / f"{media_id}.{ALLOWED[mime]}"
    path.write_bytes(data)
    db.execute(
        "INSERT INTO media (id, owner_id, mime, size_bytes, width, height, sha256, path, original_name) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (media_id, owner, mime, len(data), width, height, digest, str(path), (original_name or "")[:120]))
    return {"id": str(media_id), "mime": mime, "width": width, "height": height, "reused": False}


def get(owner: str, media_id: str) -> dict:
    try:
        uuid.UUID(media_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid media id")
    row = db.fetch_one("SELECT * FROM media WHERE id = %s AND owner_id = %s", (media_id, owner))
    if not row:
        raise HTTPException(status_code=404, detail="media not found")
    return row


def path_of(row: dict) -> str:
    from pathlib import Path as _P
    candidate = _P(str(row["path"]))
    if candidate.exists():
        return str(candidate)
    # path recorded on another host (restore) — fall back to the current root
    fallback = _owner_dir(str(row["owner_id"])) / f"{row['id']}.{ALLOWED.get(row['mime'], 'bin')}"
    if fallback.exists():
        return str(fallback)
    raise HTTPException(status_code=404, detail="media file missing")


def as_data_url(owner: str, media_id: str) -> str:
    """Inline the image for providers that cannot fetch our private URLs."""
    import base64
    row = get(owner, media_id)
    raw = Path(path_of(row)).read_bytes()
    return f"data:{row['mime']};base64,{base64.b64encode(raw).decode()}"


def public(owner: str, media_id: str) -> dict:
    row = get(owner, media_id)
    return {"id": str(row["id"]), "mime": row["mime"], "width": row["width"],
            "height": row["height"], "size_bytes": row["size_bytes"],
            "url": f"/assistant/api/media/{row['id']}"}


def quota_state(owner: str) -> dict:
    row = db.fetch_one(
        "SELECT count(*) AS n, coalesce(sum(size_bytes),0) AS bytes FROM media WHERE owner_id = %s",
        (owner,))
    return {"items": int(row["n"]) if row else 0, "bytes": int(row["bytes"]) if row else 0}


def cleanup_expired(days: int | None = None) -> dict:
    """Delete old media that no message references any more.

    Retention never touches an attachment that is still part of a conversation,
    so history cannot lose an image behind the user's back.
    """
    days = RETENTION_DAYS if days is None else days
    if days <= 0:
        return {"deleted": 0, "skipped": "retention disabled"}
    rows = db.fetch_all(
        "DELETE FROM media m WHERE m.created_at < now() - (%s * interval '1 day') "
        "AND NOT EXISTS (SELECT 1 FROM messages msg WHERE "
        "msg.meta -> 'attachments' @> jsonb_build_array(jsonb_build_object('id', m.id::text))) "
        "RETURNING m.id, m.path", (days,))
    removed = 0
    for row in rows:
        try:
            Path(str(row["path"])).unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass
        removed += 1
    return {"deleted": removed, "retention_days": days}
