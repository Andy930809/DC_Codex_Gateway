"""SQLite-backed storage for Discord Codex Gateway."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

import aiosqlite


@dataclass(slots=True)
class WorkspaceRecord:
    alias: str
    path: str
    description: str
    enabled: bool
    created_at: str
    updated_at: str


@dataclass(slots=True)
class SessionRecord:
    session_id: str
    channel_id: str
    session_name: str
    thread_id: str
    workspace_alias: str
    archived: bool
    created_at: str
    updated_at: str


@dataclass(slots=True)
class ChannelStateRecord:
    channel_id: str
    default_workspace_alias: str | None
    active_session_id: str | None
    panel_message_id: str | None
    updated_at: str


@dataclass(slots=True)
class PendingRequestRecord:
    request_id: str
    thread_id: str
    turn_id: str | None
    channel_id: str
    session_id: str | None
    kind: str
    status: str
    discord_message_id: str | None
    request_payload_json: str
    response_payload_json: str | None
    created_at: str
    updated_at: str


class SessionStore:
    """Async sqlite repository for gateway state."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._db: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.path)
        self._db.row_factory = aiosqlite.Row
        await self._db.execute('PRAGMA foreign_keys = ON')
        await self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS workspaces (
                alias TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                description TEXT,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                session_name TEXT NOT NULL,
                thread_id TEXT NOT NULL,
                workspace_alias TEXT NOT NULL,
                archived INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(channel_id, session_name)
            );

            CREATE TABLE IF NOT EXISTS channel_state (
                channel_id TEXT PRIMARY KEY,
                default_workspace_alias TEXT,
                active_session_id TEXT,
                panel_message_id TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pending_requests (
                request_id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL,
                turn_id TEXT,
                channel_id TEXT NOT NULL,
                session_id TEXT,
                kind TEXT NOT NULL,
                status TEXT NOT NULL,
                discord_message_id TEXT,
                request_payload_json TEXT NOT NULL,
                response_payload_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        await self._db.commit()

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None

    async def sync_workspaces(self, workspaces: Iterable[Any]) -> None:
        db = self._require_db()
        now = _utc_now()
        for workspace in workspaces:
            item = _workspace_mapping(workspace)
            await db.execute(
                """
                INSERT INTO workspaces (alias, path, description, enabled, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(alias) DO UPDATE SET
                    path = excluded.path,
                    description = excluded.description,
                    enabled = excluded.enabled,
                    updated_at = excluded.updated_at
                """,
                (
                    item['alias'],
                    item['path'],
                    item['description'],
                    1 if item['enabled'] else 0,
                    now,
                    now,
                ),
            )
        await db.commit()

    async def list_workspaces(self) -> list[WorkspaceRecord]:
        db = self._require_db()
        cursor = await db.execute(
            'SELECT alias, path, description, enabled, created_at, updated_at FROM workspaces ORDER BY alias'
        )
        rows = await cursor.fetchall()
        return [
            WorkspaceRecord(
                alias=row['alias'],
                path=row['path'],
                description=row['description'] or '',
                enabled=bool(row['enabled']),
                created_at=row['created_at'],
                updated_at=row['updated_at'],
            )
            for row in rows
        ]

    async def list_channel_states(self) -> list[ChannelStateRecord]:
        db = self._require_db()
        cursor = await db.execute(
            'SELECT channel_id, default_workspace_alias, active_session_id, panel_message_id, updated_at FROM channel_state ORDER BY channel_id'
        )
        rows = await cursor.fetchall()
        return [_channel_state_from_row(row) for row in rows]

    async def get_channel_state(self, channel_id: str | int) -> ChannelStateRecord | None:
        db = self._require_db()
        cursor = await db.execute(
            'SELECT channel_id, default_workspace_alias, active_session_id, panel_message_id, updated_at FROM channel_state WHERE channel_id = ?',
            (str(channel_id),),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return _channel_state_from_row(row)

    async def set_channel_workspace(self, channel_id: str | int, alias: str) -> ChannelStateRecord:
        db = self._require_db()
        now = _utc_now()
        await db.execute(
            """
            INSERT INTO channel_state (channel_id, default_workspace_alias, active_session_id, panel_message_id, updated_at)
            VALUES (?, ?, NULL, NULL, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                default_workspace_alias = excluded.default_workspace_alias,
                updated_at = excluded.updated_at
            """,
            (str(channel_id), alias, now),
        )
        await db.commit()
        state = await self.get_channel_state(channel_id)
        assert state is not None
        return state

    async def set_panel_message(
        self,
        channel_id: str | int,
        panel_message_id: str | int | None,
    ) -> ChannelStateRecord:
        db = self._require_db()
        now = _utc_now()
        await db.execute(
            """
            INSERT INTO channel_state (channel_id, default_workspace_alias, active_session_id, panel_message_id, updated_at)
            VALUES (?, NULL, NULL, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                panel_message_id = excluded.panel_message_id,
                updated_at = excluded.updated_at
            """,
            (str(channel_id), None if panel_message_id is None else str(panel_message_id), now),
        )
        await db.commit()
        state = await self.get_channel_state(channel_id)
        assert state is not None
        return state

    async def create_session(
        self,
        *,
        session_id: str,
        channel_id: str | int,
        session_name: str,
        thread_id: str,
        workspace_alias: str,
        archived: bool = False,
    ) -> SessionRecord:
        db = self._require_db()
        now = _utc_now()
        channel_key = str(channel_id)
        await db.execute('BEGIN')
        try:
            await db.execute(
                """
                INSERT INTO sessions (
                    session_id, channel_id, session_name, thread_id, workspace_alias, archived, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    channel_key,
                    session_name,
                    thread_id,
                    workspace_alias,
                    1 if archived else 0,
                    now,
                    now,
                ),
            )
            await db.execute(
                """
                INSERT INTO channel_state (channel_id, default_workspace_alias, active_session_id, panel_message_id, updated_at)
                VALUES (?, ?, ?, NULL, ?)
                ON CONFLICT(channel_id) DO UPDATE SET
                    default_workspace_alias = COALESCE(channel_state.default_workspace_alias, excluded.default_workspace_alias),
                    active_session_id = excluded.active_session_id,
                    updated_at = excluded.updated_at
                """,
                (channel_key, workspace_alias, session_id, now),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        session = await self.get_session(session_id)
        assert session is not None
        return session

    async def list_channel_sessions(
        self,
        channel_id: str | int,
        include_archived: bool = False,
    ) -> list[SessionRecord]:
        db = self._require_db()
        query = (
            'SELECT session_id, channel_id, session_name, thread_id, workspace_alias, archived, created_at, updated_at '
            'FROM sessions WHERE channel_id = ?'
        )
        params: list[Any] = [str(channel_id)]
        if not include_archived:
            query += ' AND archived = 0'
        query += ' ORDER BY updated_at DESC, session_name ASC'
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        return [_session_record_from_row(row) for row in rows]

    async def get_session(self, session_id: str) -> SessionRecord | None:
        db = self._require_db()
        cursor = await db.execute(
            'SELECT session_id, channel_id, session_name, thread_id, workspace_alias, archived, created_at, updated_at FROM sessions WHERE session_id = ?',
            (session_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return _session_record_from_row(row)

    async def get_session_by_thread(self, thread_id: str) -> SessionRecord | None:
        db = self._require_db()
        cursor = await db.execute(
            'SELECT session_id, channel_id, session_name, thread_id, workspace_alias, archived, created_at, updated_at FROM sessions WHERE thread_id = ? ORDER BY updated_at DESC LIMIT 1',
            (thread_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return _session_record_from_row(row)

    async def set_active_session(self, channel_id: str | int, session_id: str) -> ChannelStateRecord:
        db = self._require_db()
        session = await self.get_session(session_id)
        if session is None:
            raise ValueError(f'unknown session_id: {session_id}')
        if session.channel_id != str(channel_id):
            raise ValueError('session does not belong to channel')

        now = _utc_now()
        await db.execute('BEGIN')
        try:
            await db.execute(
                """
                INSERT INTO channel_state (channel_id, default_workspace_alias, active_session_id, panel_message_id, updated_at)
                VALUES (?, ?, ?, NULL, ?)
                ON CONFLICT(channel_id) DO UPDATE SET
                    default_workspace_alias = COALESCE(channel_state.default_workspace_alias, excluded.default_workspace_alias),
                    active_session_id = excluded.active_session_id,
                    updated_at = excluded.updated_at
                """,
                (str(channel_id), session.workspace_alias, session_id, now),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        state = await self.get_channel_state(channel_id)
        assert state is not None
        return state

    async def get_active_session(self, channel_id: str | int) -> SessionRecord | None:
        state = await self.get_channel_state(channel_id)
        if state is None or state.active_session_id is None:
            return None
        return await self.get_session(state.active_session_id)

    async def save_pending_request(
        self,
        *,
        request_id: str,
        thread_id: str,
        channel_id: str | int,
        kind: str,
        request_payload: Mapping[str, Any],
        turn_id: str | None = None,
        session_id: str | None = None,
        status: str = 'open',
        discord_message_id: str | None = None,
    ) -> PendingRequestRecord:
        db = self._require_db()
        now = _utc_now()
        request_payload_json = json.dumps(dict(request_payload), ensure_ascii=False, sort_keys=True)
        await db.execute(
            """
            INSERT INTO pending_requests (
                request_id, thread_id, turn_id, channel_id, session_id, kind, status,
                discord_message_id, request_payload_json, response_payload_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
            ON CONFLICT(request_id) DO UPDATE SET
                thread_id = excluded.thread_id,
                turn_id = excluded.turn_id,
                channel_id = excluded.channel_id,
                session_id = excluded.session_id,
                kind = excluded.kind,
                status = excluded.status,
                discord_message_id = excluded.discord_message_id,
                request_payload_json = excluded.request_payload_json,
                updated_at = excluded.updated_at
            """,
            (
                request_id,
                thread_id,
                turn_id,
                str(channel_id),
                session_id,
                kind,
                status,
                discord_message_id,
                request_payload_json,
                now,
                now,
            ),
        )
        await db.commit()
        pending = await self._get_pending_request(request_id)
        assert pending is not None
        return pending

    async def resolve_pending_request(
        self,
        request_id: str,
        *,
        status: str = 'resolved',
        response_payload: Mapping[str, Any] | None = None,
        discord_message_id: str | None = None,
    ) -> PendingRequestRecord:
        db = self._require_db()
        now = _utc_now()
        response_payload_json = None
        if response_payload is not None:
            response_payload_json = json.dumps(dict(response_payload), ensure_ascii=False, sort_keys=True)
        await db.execute(
            """
            UPDATE pending_requests
            SET status = ?,
                response_payload_json = COALESCE(?, response_payload_json),
                discord_message_id = COALESCE(?, discord_message_id),
                updated_at = ?
            WHERE request_id = ?
            """,
            (status, response_payload_json, discord_message_id, now, request_id),
        )
        await db.commit()
        pending = await self._get_pending_request(request_id)
        if pending is None:
            raise ValueError(f'unknown request_id: {request_id}')
        return pending

    async def _get_pending_request(self, request_id: str) -> PendingRequestRecord | None:
        db = self._require_db()
        cursor = await db.execute(
            'SELECT request_id, thread_id, turn_id, channel_id, session_id, kind, status, discord_message_id, request_payload_json, response_payload_json, created_at, updated_at FROM pending_requests WHERE request_id = ?',
            (request_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return _pending_request_from_row(row)

    def _require_db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError('SessionStore is not initialized')
        return self._db


def _channel_state_from_row(row: aiosqlite.Row) -> ChannelStateRecord:
    return ChannelStateRecord(
        channel_id=row['channel_id'],
        default_workspace_alias=row['default_workspace_alias'],
        active_session_id=row['active_session_id'],
        panel_message_id=row['panel_message_id'],
        updated_at=row['updated_at'],
    )


def _session_record_from_row(row: aiosqlite.Row) -> SessionRecord:
    return SessionRecord(
        session_id=row['session_id'],
        channel_id=row['channel_id'],
        session_name=row['session_name'],
        thread_id=row['thread_id'],
        workspace_alias=row['workspace_alias'],
        archived=bool(row['archived']),
        created_at=row['created_at'],
        updated_at=row['updated_at'],
    )


def _pending_request_from_row(row: aiosqlite.Row) -> PendingRequestRecord:
    return PendingRequestRecord(
        request_id=row['request_id'],
        thread_id=row['thread_id'],
        turn_id=row['turn_id'],
        channel_id=row['channel_id'],
        session_id=row['session_id'],
        kind=row['kind'],
        status=row['status'],
        discord_message_id=row['discord_message_id'],
        request_payload_json=row['request_payload_json'],
        response_payload_json=row['response_payload_json'],
        created_at=row['created_at'],
        updated_at=row['updated_at'],
    )


def _workspace_mapping(workspace: Any) -> dict[str, Any]:
    if isinstance(workspace, Mapping):
        item = workspace
    else:
        item = {
            'alias': getattr(workspace, 'alias'),
            'path': getattr(workspace, 'path'),
            'description': getattr(workspace, 'description', ''),
            'enabled': getattr(workspace, 'enabled', True),
        }
    return {
        'alias': str(item['alias']),
        'path': str(item['path']),
        'description': str(item.get('description', '')),
        'enabled': bool(item.get('enabled', True)),
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
