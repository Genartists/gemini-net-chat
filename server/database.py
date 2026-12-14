from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

DEFAULT_DB_PATH = Path(os.getenv("CHAT_DB_PATH", "chat_history.db"))


@contextmanager
def _connect(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                last_interaction_id TEXT
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id),
                client_ip TEXT NOT NULL,
                prompt TEXT NOT NULL,
                reply TEXT NOT NULL,
                model TEXT NOT NULL,
                interaction_id TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                input_tokens INTEGER,
                output_tokens INTEGER,
                total_tokens INTEGER,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_messages_session_id
                ON messages(session_id);
            """
        )


def get_last_interaction_id(
    session_id: str,
    db_path: Path | str | None = None,
) -> str | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT last_interaction_id FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
    return row["last_interaction_id"] if row else None


def save_exchange(
    *,
    session_id: str,
    client_ip: str,
    prompt: str,
    reply: str,
    model: str,
    interaction_id: str,
    latency_ms: float,
    usage: dict[str, int | None] | None = None,
    db_path: Path | str | None = None,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    input_tokens = usage.get("input_tokens") if usage else None
    output_tokens = usage.get("output_tokens") if usage else None
    total_tokens = usage.get("total_tokens") if usage else None

    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO sessions (id, created_at, last_interaction_id)
            VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET last_interaction_id = excluded.last_interaction_id
            """,
            (session_id, now, interaction_id),
        )
        cursor = conn.execute(
            """
            INSERT INTO messages (
                session_id, client_ip, prompt, reply, model,
                interaction_id, latency_ms, input_tokens,
                output_tokens, total_tokens, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                client_ip,
                prompt,
                reply,
                model,
                interaction_id,
                latency_ms,
                input_tokens,
                output_tokens,
                total_tokens,
                now,
            ),
        )
        return int(cursor.lastrowid)


def get_history(
    session_id: str | None = None,
    limit: int = 50,
    db_path: Path | str | None = None,
) -> dict[str, object]:
    with _connect(db_path) as conn:
        if session_id:
            rows = conn.execute(
                """
                SELECT id, session_id, client_ip, prompt, reply, model,
                       interaction_id, latency_ms, input_tokens,
                       output_tokens, total_tokens, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
            stats = conn.execute(
                """
                SELECT COUNT(*) AS count,
                       COALESCE(AVG(latency_ms), 0) AS avg_latency_ms,
                       COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM messages
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        else:
            rows = conn.execute(
                """
                SELECT id, session_id, client_ip, prompt, reply, model,
                       interaction_id, latency_ms, input_tokens,
                       output_tokens, total_tokens, created_at
                FROM messages
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            stats = conn.execute(
                """
                SELECT COUNT(*) AS count,
                       COALESCE(AVG(latency_ms), 0) AS avg_latency_ms,
                       COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM messages
                """
            ).fetchone()

    return {
        "total_messages": int(stats["count"]),
        "avg_latency_ms": round(float(stats["avg_latency_ms"]), 2),
        "total_tokens": int(stats["total_tokens"]),
        "messages": [dict(row) for row in rows],
    }
