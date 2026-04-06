"""Runtime event projection for active thread and turn state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class ActiveTurnState:
    thread_id: str
    turn_id: str
    status: str
    updated_at: str


class EventRouter:
    """Tracks lightweight runtime state from app-server notifications."""

    def __init__(self) -> None:
        self._active_turns: dict[str, ActiveTurnState] = {}
        self._thread_status: dict[str, str] = {}

    async def handle_notification(self, method: str, params: dict[str, Any]) -> None:
        if method == 'thread/started':
            thread = _mapping(params.get('thread'))
            thread_id = _string(thread.get('id'))
            status = _status(thread.get('status')) or 'idle'
            if thread_id:
                self._thread_status[thread_id] = status
            return

        if method == 'thread/status/changed':
            thread_id = _string(params.get('threadId'))
            status = _status(params.get('status'))
            if thread_id and status:
                self._thread_status[thread_id] = status
            return

        if method == 'turn/started':
            thread_id = _string(params.get('threadId'))
            turn = _mapping(params.get('turn'))
            turn_id = _string(turn.get('id'))
            status = _status(turn.get('status')) or 'running'
            if thread_id and turn_id:
                self._active_turns[thread_id] = ActiveTurnState(
                    thread_id=thread_id,
                    turn_id=turn_id,
                    status=status,
                    updated_at=_utc_now(),
                )
                self._thread_status[thread_id] = 'running'
            return

        if method == 'turn/completed':
            thread_id = _string(params.get('threadId'))
            turn = _mapping(params.get('turn'))
            status = _status(turn.get('status')) or 'completed'
            if thread_id:
                self._active_turns.pop(thread_id, None)
                self._thread_status[thread_id] = status
            return

    def get_active_turn(self, thread_id: str) -> ActiveTurnState | None:
        return self._active_turns.get(thread_id)

    def get_active_turn_id(self, thread_id: str) -> str | None:
        item = self.get_active_turn(thread_id)
        return item.turn_id if item else None

    def get_thread_status(self, thread_id: str) -> str:
        if thread_id in self._active_turns:
            return 'running'
        return self._thread_status.get(thread_id, 'idle')

    def is_thread_busy(self, thread_id: str) -> bool:
        if thread_id in self._active_turns:
            return True
        return self.get_thread_status(thread_id) in {'active', 'busy', 'running', 'inProgress'}


def _mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return {}


def _string(value: Any) -> str:
    if value is None:
        return ''
    return str(value)


def _status(value: Any) -> str:
    if isinstance(value, dict):
        text = value.get('type')
        if text is None:
            return ''
        return str(text)
    return _string(value)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
