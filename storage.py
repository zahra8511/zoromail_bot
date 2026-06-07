"""Tiny SQLite-backed storage for per-user active email address."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager

import config

_lock = threading.Lock()


def init_db() -> None:
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id     INTEGER PRIMARY KEY,
                email       TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                email       TEXT NOT NULL,
                created_at  TEXT DEFAULT (datetime('now'))
            )
            """
        )


@contextmanager
def _conn():
    with _lock:
        conn = sqlite3.connect(config.DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


def set_email(user_id: int, email: str) -> None:
    with _conn() as c:
        c.execute(
            """
            INSERT INTO users (user_id, email) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET email = excluded.email
            """,
            (user_id, email),
        )
        c.execute(
            "INSERT INTO history (user_id, email) VALUES (?, ?)",
            (user_id, email),
        )


def get_email(user_id: int) -> str | None:
    with _conn() as c:
        row = c.execute(
            "SELECT email FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row["email"] if row and row["email"] else None


def clear_email(user_id: int) -> None:
    with _conn() as c:
        c.execute("UPDATE users SET email = NULL WHERE user_id = ?", (user_id,))


def recent_history(user_id: int, limit: int = 5) -> list[str]:
    with _conn() as c:
        rows = c.execute(
            """
            SELECT DISTINCT email FROM history
            WHERE user_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [r["email"] for r in rows]
