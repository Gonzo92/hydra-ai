from __future__ import annotations

import json
import sqlite3  # noqa: F401  (kept out of use; psycopg only)
from pathlib import Path
from typing import Any, Iterable

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

SCHEMA = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(self) -> None:
        self.pool: ConnectionPool | None = None

    def connect(self) -> None:
        self.pool = ConnectionPool(
            settings.database_url,
            min_size=1,
            max_size=8,
            kwargs={"row_factory": dict_row, "autocommit": True},
            open=True,
        )

    def wait_ready(self, attempts: int = 30, delay: float = 2.0) -> None:
        import time

        last: Exception | None = None
        for _ in range(attempts):
            try:
                with self.conn() as c:
                    c.execute("SELECT 1")
                return
            except Exception as exc:  # pragma: no cover
                last = exc
                time.sleep(delay)
        raise RuntimeError(f"database not ready: {last}")

    def migrate(self) -> None:
        sql = SCHEMA.read_text(encoding="utf-8-sig").lstrip("\ufeff")
        with self.conn() as c:
            c.execute(sql)

    def conn(self):
        assert self.pool is not None, "database pool not initialised"
        return self.pool.connection()

    # ---- helpers ----
    def fetch_all(self, query: str, params: Iterable[Any] = ()) -> list[dict]:
        with self.conn() as c:
            return list(c.execute(query, tuple(params)).fetchall())

    def fetch_one(self, query: str, params: Iterable[Any] = ()) -> dict | None:
        with self.conn() as c:
            return c.execute(query, tuple(params)).fetchone()

    def execute(self, query: str, params: Iterable[Any] = ()) -> None:
        with self.conn() as c:
            c.execute(query, tuple(params))

    def get_config(self, key: str) -> str | None:
        row = self.fetch_one("SELECT v FROM app_config WHERE k = %s", (key,))
        return row["v"] if row else None

    def set_config(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO app_config (k, v) VALUES (%s, %s) "
            "ON CONFLICT (k) DO UPDATE SET v = EXCLUDED.v",
            (key, value),
        )

    def as_json(self, value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, default=str)


db = Database()
