"""SQLite-хранилище: подключения, чаты, история, настройки, форварды."""
import aiosqlite
import json
import os
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS connections (
    conn_id       TEXT PRIMARY KEY,
    user_id       INTEGER NOT NULL,
    user_chat_id  INTEGER NOT NULL,
    is_enabled    INTEGER NOT NULL DEFAULT 1,
    rights_json   TEXT,
    date          INTEGER,
    updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chats (
    conn_id       TEXT NOT NULL,
    chat_id       INTEGER NOT NULL,
    counterpart_name    TEXT,
    counterpart_username TEXT,
    state         TEXT NOT NULL DEFAULT 'active',  -- active | paused
    last_message_at TIMESTAMP,
    PRIMARY KEY (conn_id, chat_id)
);

CREATE TABLE IF NOT EXISTS history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    conn_id     TEXT NOT NULL,
    chat_id     INTEGER NOT NULL,
    role        TEXT NOT NULL,   -- user | assistant
    text        TEXT NOT NULL,
    tg_msg_id   INTEGER,
    ts          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_history_chat ON history(conn_id, chat_id, id);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS forwards (
    msg_id      INTEGER NOT NULL,
    conn_id     TEXT NOT NULL,
    chat_id     INTEGER NOT NULL,
    sender_id   INTEGER,
    ts          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (conn_id, msg_id)
);

-- копии авто-ответов, отправленные владельцу на оценку (самообучение персоны)
CREATE TABLE IF NOT EXISTS outbox (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    conn_id      TEXT NOT NULL,
    chat_id      INTEGER NOT NULL,
    text         TEXT NOT NULL,
    owner_msg_id INTEGER,
    verdict      TEXT,            -- ok | no | var_pending | variant
    ts           TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- примеры для дообучения персоны: ok = нравилось, no = не нравилось
CREATE TABLE IF NOT EXISTS feedback (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    kind    TEXT NOT NULL,
    text    TEXT NOT NULL,
    chat_id INTEGER,
    ts      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ответы, заблокированные guard'ом: ждут решения владельца
CREATE TABLE IF NOT EXISTS review (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    conn_id      TEXT NOT NULL,
    chat_id      INTEGER NOT NULL,
    text         TEXT NOT NULL,
    reason       TEXT,
    owner_msg_id INTEGER,
    verdict      TEXT,            -- sent | skipped
    ts           TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


class Storage:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def init(self) -> None:
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._db = await aiosqlite.connect(self.db_path)
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(SCHEMA)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()

    @property
    def db(self) -> aiosqlite.Connection:
        assert self._db is not None, "Storage.init() не вызван"
        return self._db

    # --- connections ---

    async def upsert_connection(
        self,
        conn_id: str,
        user_id: int,
        user_chat_id: int,
        is_enabled: bool,
        rights: Any | None = None,
        date: int | None = None,
    ) -> None:
        await self.db.execute(
            """
            INSERT INTO connections (conn_id, user_id, user_chat_id, is_enabled, rights_json, date)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(conn_id) DO UPDATE SET
                user_id = excluded.user_id,
                user_chat_id = excluded.user_chat_id,
                is_enabled = excluded.is_enabled,
                rights_json = excluded.rights_json,
                date = excluded.date,
                updated_at = CURRENT_TIMESTAMP
            """,
            (conn_id, user_id, user_chat_id, int(is_enabled),
             json.dumps(rights) if rights is not None else None, date),
        )
        await self.db.commit()

    async def get_connection(self, conn_id: str) -> aiosqlite.Row | None:
        cur = await self.db.execute("SELECT * FROM connections WHERE conn_id = ?", (conn_id,))
        return await cur.fetchone()

    async def all_connections(self) -> list[aiosqlite.Row]:
        cur = await self.db.execute("SELECT * FROM connections ORDER BY updated_at")
        return list(await cur.fetchall())

    async def delete_connection(self, conn_id: str) -> None:
        await self.db.execute("DELETE FROM connections WHERE conn_id = ?", (conn_id,))
        await self.db.commit()

    # --- chats ---

    async def ensure_chat(self, conn_id: str, chat_id: int,
                          name: str | None = None, username: str | None = None) -> None:
        await self.db.execute(
            """
            INSERT INTO chats (conn_id, chat_id, counterpart_name, counterpart_username)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(conn_id, chat_id) DO UPDATE SET
                counterpart_name = COALESCE(excluded.counterpart_name, counterpart_name),
                counterpart_username = COALESCE(excluded.counterpart_username, counterpart_username)
            """,
            (conn_id, chat_id, name, username),
        )
        await self.db.commit()

    async def touch_chat(self, conn_id: str, chat_id: int) -> None:
        await self.db.execute(
            "UPDATE chats SET last_message_at = CURRENT_TIMESTAMP WHERE conn_id = ? AND chat_id = ?",
            (conn_id, chat_id),
        )
        await self.db.commit()

    async def set_chat_state(self, conn_id: str, chat_id: int, state: str) -> None:
        await self.ensure_chat(conn_id, chat_id)
        await self.db.execute(
            "UPDATE chats SET state = ? WHERE conn_id = ? AND chat_id = ?",
            (state, conn_id, chat_id),
        )
        await self.db.commit()

    async def get_chat(self, conn_id: str, chat_id: int) -> aiosqlite.Row | None:
        cur = await self.db.execute(
            "SELECT * FROM chats WHERE conn_id = ? AND chat_id = ?", (conn_id, chat_id)
        )
        return await cur.fetchone()

    async def chats_for_connection(self, conn_id: str) -> list[aiosqlite.Row]:
        cur = await self.db.execute(
            "SELECT * FROM chats WHERE conn_id = ? ORDER BY last_message_at DESC", (conn_id,)
        )
        return list(await cur.fetchall())

    async def all_chats(self) -> list[aiosqlite.Row]:
        cur = await self.db.execute(
            """
            SELECT c.*, k.user_id, k.user_chat_id
            FROM chats c JOIN connections k ON k.conn_id = c.conn_id
            ORDER BY c.last_message_at DESC
            """
        )
        return list(await cur.fetchall())

    # --- history ---

    async def add_message(self, conn_id: str, chat_id: int, role: str, text: str,
                          tg_msg_id: int | None = None) -> None:
        await self.db.execute(
            "INSERT INTO history (conn_id, chat_id, role, text, tg_msg_id) VALUES (?, ?, ?, ?, ?)",
            (conn_id, chat_id, role, text, tg_msg_id),
        )
        await self.db.commit()

    async def delete_messages(self, conn_id: str, chat_id: int, tg_msg_ids: list[int]) -> None:
        q = ",".join("?" * len(tg_msg_ids))
        await self.db.execute(
            f"DELETE FROM history WHERE conn_id = ? AND chat_id = ? AND tg_msg_id IN ({q})",
            (conn_id, chat_id, *tg_msg_ids),
        )
        await self.db.commit()

    async def get_history(self, conn_id: str, chat_id: int, limit: int) -> list[aiosqlite.Row]:
        cur = await self.db.execute(
            """
            SELECT role, text FROM (
                SELECT role, text, id FROM history
                WHERE conn_id = ? AND chat_id = ?
                ORDER BY id DESC LIMIT ?
            ) ORDER BY id
            """,
            (conn_id, chat_id, limit),
        )
        return list(await cur.fetchall())

    async def clear_history(self, conn_id: str, chat_id: int | None = None) -> None:
        if chat_id is None:
            await self.db.execute("DELETE FROM history WHERE conn_id = ?", (conn_id,))
        else:
            await self.db.execute(
                "DELETE FROM history WHERE conn_id = ? AND chat_id = ?", (conn_id, chat_id)
            )
        await self.db.commit()

    # --- settings ---

    async def get_setting(self, key: str, default: str | None = None) -> str | None:
        cur = await self.db.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = await cur.fetchone()
        return row["value"] if row else default

    async def set_setting(self, key: str, value: str) -> None:
        await self.db.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        await self.db.commit()

    # --- forwards ---

    async def save_forward(self, conn_id: str, msg_id: int, chat_id: int, sender_id: int | None) -> None:
        await self.db.execute(
            """
            INSERT INTO forwards (msg_id, conn_id, chat_id, sender_id) VALUES (?, ?, ?, ?)
            ON CONFLICT(conn_id, msg_id) DO UPDATE SET ts = CURRENT_TIMESTAMP
            """,
            (conn_id, msg_id, chat_id, sender_id),
        )
        await self.db.commit()

    async def get_forward(self, conn_id: str, msg_id: int) -> aiosqlite.Row | None:
        cur = await self.db.execute(
            "SELECT * FROM forwards WHERE conn_id = ? AND msg_id = ?", (conn_id, msg_id)
        )
        return await cur.fetchone()

    # --- outbox (копии авто-ответов владельцу для фидбека) ---

    async def add_outbox(self, conn_id: str, chat_id: int, text: str) -> int:
        cur = await self.db.execute(
            "INSERT INTO outbox (conn_id, chat_id, text) VALUES (?, ?, ?)",
            (conn_id, chat_id, text),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def get_outbox(self, outbox_id: int) -> aiosqlite.Row | None:
        cur = await self.db.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,))
        return await cur.fetchone()

    async def get_outbox_by_owner_msg(self, owner_msg_id: int) -> aiosqlite.Row | None:
        cur = await self.db.execute(
            "SELECT * FROM outbox WHERE owner_msg_id = ?", (owner_msg_id,)
        )
        return await cur.fetchone()

    async def set_outbox_owner_msg(self, outbox_id: int, owner_msg_id: int) -> None:
        await self.db.execute(
            "UPDATE outbox SET owner_msg_id = ? WHERE id = ?", (owner_msg_id, outbox_id)
        )
        await self.db.commit()

    async def set_outbox_verdict(self, outbox_id: int, verdict: str) -> None:
        await self.db.execute(
            "UPDATE outbox SET verdict = ? WHERE id = ?", (verdict, outbox_id)
        )
        await self.db.commit()

    # --- feedback (примеры для дообучения персоны) ---

    async def add_feedback(self, kind: str, text: str, chat_id: int | None = None) -> None:
        await self.db.execute(
            "INSERT INTO feedback (kind, text, chat_id) VALUES (?, ?, ?)",
            (kind, text, chat_id),
        )
        await self.db.commit()

    async def get_feedback(self, kind: str, limit: int) -> list[aiosqlite.Row]:
        cur = await self.db.execute(
            "SELECT text FROM feedback WHERE kind = ? ORDER BY id DESC LIMIT ?",
            (kind, limit),
        )
        return list(await cur.fetchall())

    async def feedback_counts(self) -> dict[str, int]:
        cur = await self.db.execute(
            "SELECT kind, COUNT(*) AS n FROM feedback GROUP BY kind"
        )
        return {r["kind"]: int(r["n"]) for r in await cur.fetchall()}

    # --- review (ответы под блокировкой guard'а) ---

    async def add_review(self, conn_id: str, chat_id: int, text: str,
                         reason: str | None) -> int:
        cur = await self.db.execute(
            "INSERT INTO review (conn_id, chat_id, text, reason) VALUES (?, ?, ?, ?)",
            (conn_id, chat_id, text, reason),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def get_review(self, review_id: int) -> aiosqlite.Row | None:
        cur = await self.db.execute("SELECT * FROM review WHERE id = ?", (review_id,))
        return await cur.fetchone()

    async def set_review_owner_msg(self, review_id: int, owner_msg_id: int) -> None:
        await self.db.execute(
            "UPDATE review SET owner_msg_id = ? WHERE id = ?", (owner_msg_id, review_id)
        )
        await self.db.commit()

    async def set_review_verdict(self, review_id: int, verdict: str) -> None:
        await self.db.execute(
            "UPDATE review SET verdict = ? WHERE id = ?", (verdict, review_id)
        )
        await self.db.commit()


