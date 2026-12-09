"""Administrator operations that the dashboard needs but the assistant router
does not own: backups and update information.

The module intentionally depends only on ``auth``, ``db`` and the database URL,
so it can be mounted on both the current checkout and an older pocket snapshot
(where ``Settings`` has no ``version`` field yet).
"""

from __future__ import annotations

import asyncio
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request

from . import auth
from .config import settings
from .db import db

router = APIRouter()

BACKUP_DIR = Path(os.getenv("HYDRA_BACKUP_DIR", "/var/backups/hydra"))
API_DIR = Path(__file__).resolve().parent
DASHBOARD_DIR = API_DIR.parent.parent / "dashboard"
# Inside the container the dashboard is copied to /opt/hydra/dashboard, which is
# not a sibling of the venv, so keep a second candidate.
DASHBOARD_CANDIDATES = [DASHBOARD_DIR, Path("/opt/hydra/dashboard")]


def _db_parts() -> dict:
    url = urlsplit(settings.database_url)
    return {
        "host": url.hostname or "127.0.0.1",
        "port": url.port or 5432,
        "user": url.username or "hydra",
        "password": url.password or "",
        "database": (url.path or "/hydra").lstrip("/") or "hydra",
    }


def _pg_dump() -> str | None:
    return shutil.which("pg_dump")


def _backup_files() -> list[dict]:
    if not BACKUP_DIR.is_dir():
        return []
    files = []
    for path in sorted(BACKUP_DIR.glob("*.dump"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = path.stat()
        files.append({
            "name": path.name,
            "size_bytes": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        })
    return files


@router.get("/admin/api/backups")
async def list_backups(request: Request):
    auth.require_admin(request)
    return {
        "dir": str(BACKUP_DIR),
        "dir_exists": BACKUP_DIR.is_dir(),
        "pg_dump_available": _pg_dump() is not None,
        "files": _backup_files(),
    }


@router.post("/admin/api/backups")
async def create_backup(request: Request):
    auth.require_admin(request)
    binary = _pg_dump()
    if binary is None:
        raise HTTPException(
            status_code=503,
            detail="pg_dump is not installed on this hub; install postgresql-client to enable backups",
        )
    if not BACKUP_DIR.is_dir():
        try:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"cannot create {BACKUP_DIR}: {exc}") from exc

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = BACKUP_DIR / f"hydra-{stamp}.dump"
    parts = _db_parts()
    env = {**os.environ, "PGPASSWORD": parts["password"]}
    args = [
        binary, "--no-owner", "--no-acl", "-Fc",
        "-h", parts["host"], "-p", str(parts["port"]),
        "-U", parts["user"], "-d", parts["database"],
        "-f", str(target),
    ]
    proc = await asyncio.create_subprocess_exec(
        *args, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=600)
    except asyncio.TimeoutError:
        proc.kill()
        raise HTTPException(status_code=504, detail="pg_dump did not finish in 10 minutes")
    if proc.returncode != 0:
        detail = (stderr or b"").decode("utf-8", "replace")[-400:]
        raise HTTPException(status_code=500, detail=f"pg_dump failed: {detail}")
    stat = target.stat()
    return {
        "ok": True,
        "file": {"name": target.name, "size_bytes": stat.st_size},
    }


def _mtime(path: Path) -> str | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return None


@router.get("/admin/api/updates")
async def update_info(request: Request):
    auth.require_admin(request)
    version = os.getenv("HYDRA_VERSION", "dev")
    tables = None
    schema_error = None
    try:
        row = db.fetch_one(
            "SELECT count(*) AS n FROM information_schema.tables WHERE table_schema = 'public'"
        )
        tables = int((row or {}).get("n") or 0)
    except Exception as exc:  # noqa: BLE001 - the screen must render even with a broken DB
        schema_error = str(exc)[:200]

    dashboard = next((p for p in DASHBOARD_CANDIDATES if p.is_dir()), None)
    git_head = None
    try:
        git_dir = API_DIR.parent.parent / ".git"
        if git_dir.exists():
            head = (git_dir / "HEAD").read_text().strip()
            if head.startswith("ref: "):
                ref = head.split(" ", 1)[1]
                ref_file = git_dir / ref
                if ref_file.exists():
                    git_head = ref_file.read_text().strip()[:12]
            else:
                git_head = head[:12]
    except OSError:
        git_head = None

    return {
        "version": version,
        "git_head": git_head,
        "schema_tables": tables,
        "schema_error": schema_error,
        "api_mtime": _mtime(API_DIR / "main.py"),
        "dashboard_mtime": _mtime(dashboard / "app.js") if dashboard else None,
        "backup_dir": str(BACKUP_DIR),
        "update_method": "files copied from the development checkout; no auto-update",
        "notes": [
            "The hub never updates itself. A new version is a deliberate deploy.",
            "Run install.sh again to refresh the code copy inside the container.",
            "Backups are dumps of the live database taken by this panel.",
        ],
    }
