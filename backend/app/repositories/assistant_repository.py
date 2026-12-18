"""SQLite persistence for assistant conversations, messages and settings.

Full datasets are never stored here - only conversation text, compact tool
arguments/results and the non-secret provider configuration.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.models.assistant import AssistantSettingsRecord, ConversationRecord, MessageRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS assistant_conversations (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    dataset_id  TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assistant_messages (
    id                  TEXT PRIMARY KEY,
    conversation_id     TEXT NOT NULL,
    role                TEXT NOT NULL,
    content             TEXT NOT NULL,
    tool_name           TEXT,
    tool_arguments_json TEXT,
    tool_result_json    TEXT,
    provider            TEXT,
    model               TEXT,
    position            INTEGER NOT NULL,
    created_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assistant_messages_conversation
    ON assistant_messages (conversation_id, position);

CREATE TABLE IF NOT EXISTS assistant_settings (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    provider    TEXT NOT NULL,
    model       TEXT NOT NULL,
    base_url    TEXT,
    temperature REAL NOT NULL,
    max_tokens  INTEGER NOT NULL,
    updated_at  TEXT NOT NULL
);
"""

_UNSET: Any = object()


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _loads(value: str | None) -> Any:
    return json.loads(value) if value else None


class AssistantRepository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        return conn

    def init(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    # ----------------------------------------------------------- conversations
    def create_conversation(self, record: ConversationRecord) -> ConversationRecord:
        now = _now()
        record.created_at = record.created_at or now
        record.updated_at = record.updated_at or now
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO assistant_conversations (id, title, dataset_id, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.title,
                    record.dataset_id,
                    _iso(record.created_at),
                    _iso(record.updated_at),
                ),
            )
        return record

    def list_conversations(
        self, limit: int = 50, offset: int = 0, dataset_id: str | None = None
    ) -> list[ConversationRecord]:
        query = "SELECT * FROM assistant_conversations"
        params: list[Any] = []
        if dataset_id is not None:
            query += " WHERE dataset_id = ?"
            params.append(dataset_id)
        query += " ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._conversation(row) for row in rows]

    def get_conversation(self, conversation_id: str) -> ConversationRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM assistant_conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
        return self._conversation(row) if row else None

    def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        dataset_id: str | None = _UNSET,
        touch: bool = True,
    ) -> ConversationRecord | None:
        assignments: list[str] = []
        values: list[Any] = []
        if title is not None:
            assignments.append("title = ?")
            values.append(title)
        if dataset_id is not _UNSET:
            assignments.append("dataset_id = ?")
            values.append(dataset_id)
        if touch:
            assignments.append("updated_at = ?")
            values.append(_iso(_now()))
        if not assignments:
            return self.get_conversation(conversation_id)
        values.append(conversation_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE assistant_conversations SET {', '.join(assignments)} WHERE id = ?",
                values,
            )
        return self.get_conversation(conversation_id)

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM assistant_messages WHERE conversation_id = ?", (conversation_id,)
            )
            cursor = conn.execute(
                "DELETE FROM assistant_conversations WHERE id = ?", (conversation_id,)
            )
        return cursor.rowcount > 0

    # ---------------------------------------------------------------- messages
    def add_message(self, record: MessageRecord) -> MessageRecord:
        record.created_at = record.created_at or _now()
        with self._connect() as conn:
            if record.position <= 0:
                row = conn.execute(
                    "SELECT COALESCE(MAX(position), 0) + 1 FROM assistant_messages "
                    "WHERE conversation_id = ?",
                    (record.conversation_id,),
                ).fetchone()
                record.position = int(row[0])
            conn.execute(
                "INSERT INTO assistant_messages (id, conversation_id, role, content, tool_name, "
                "tool_arguments_json, tool_result_json, provider, model, position, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.conversation_id,
                    record.role,
                    record.content,
                    record.tool_name,
                    json.dumps(record.tool_arguments) if record.tool_arguments is not None else None,
                    json.dumps(record.tool_result) if record.tool_result is not None else None,
                    record.provider,
                    record.model,
                    record.position,
                    _iso(record.created_at),
                ),
            )
            conn.execute(
                "UPDATE assistant_conversations SET updated_at = ? WHERE id = ?",
                (_iso(record.created_at), record.conversation_id),
            )
        return record

    def list_messages(
        self,
        conversation_id: str,
        limit: int = 200,
        offset: int = 0,
        ascending: bool = True,
    ) -> list[MessageRecord]:
        order = "ASC" if ascending else "DESC"
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM assistant_messages WHERE conversation_id = ? "
                f"ORDER BY position {order} LIMIT ? OFFSET ?",
                (conversation_id, limit, offset),
            ).fetchall()
        return [self._message(row) for row in rows]

    def count_messages(self, conversation_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM assistant_messages WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
        return int(row[0])

    # ---------------------------------------------------------------- settings
    def get_settings(self) -> AssistantSettingsRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assistant_settings WHERE id = 1").fetchone()
        if row is None:
            return None
        return AssistantSettingsRecord(
            provider=row["provider"],
            model=row["model"],
            base_url=row["base_url"],
            temperature=row["temperature"],
            max_tokens=row["max_tokens"],
            updated_at=_parse(row["updated_at"]),
        )

    def save_settings(self, record: AssistantSettingsRecord) -> AssistantSettingsRecord:
        record.updated_at = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO assistant_settings (id, provider, model, base_url, temperature, "
                "max_tokens, updated_at) VALUES (1, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET provider = excluded.provider, "
                "model = excluded.model, base_url = excluded.base_url, "
                "temperature = excluded.temperature, max_tokens = excluded.max_tokens, "
                "updated_at = excluded.updated_at",
                (
                    record.provider,
                    record.model,
                    record.base_url,
                    record.temperature,
                    record.max_tokens,
                    _iso(record.updated_at),
                ),
            )
        return record

    # ----------------------------------------------------------------- mapping
    @staticmethod
    def _conversation(row: sqlite3.Row) -> ConversationRecord:
        return ConversationRecord(
            id=row["id"],
            title=row["title"],
            dataset_id=row["dataset_id"],
            created_at=_parse(row["created_at"]),
            updated_at=_parse(row["updated_at"]),
        )

    @staticmethod
    def _message(row: sqlite3.Row) -> MessageRecord:
        return MessageRecord(
            id=row["id"],
            conversation_id=row["conversation_id"],
            role=row["role"],
            content=row["content"],
            tool_name=row["tool_name"],
            tool_arguments=_loads(row["tool_arguments_json"]),
            tool_result=_loads(row["tool_result_json"]),
            provider=row["provider"],
            model=row["model"],
            position=row["position"],
            created_at=_parse(row["created_at"]),
        )
