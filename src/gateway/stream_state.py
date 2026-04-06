"""Streaming Discord message projection for active Codex turns."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
from typing import Any


LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class StreamState:
    """Tracks the Discord reply bound to a thread's in-flight turn."""

    thread_id: str
    reply_message: Any
    turn_id: str | None = None
    item_id: str | None = None
    buffered_text: str = ""
    last_rendered_text: str = ""
    flush_task: asyncio.Task[None] | None = field(default=None, repr=False)


class StreamStateManager:
    """Projects app-server streaming notifications onto Discord messages."""

    def __init__(
        self,
        *,
        flush_interval_seconds: float = 0.5,
        thinking_text: str = "Thinking...",
        max_message_length: int = 2000,
    ) -> None:
        self.flush_interval_seconds = flush_interval_seconds
        self.thinking_text = thinking_text
        self.max_message_length = max_message_length
        self._streams: dict[str, StreamState] = {}

    def begin_stream(self, *, thread_id: str, reply_message: Any) -> None:
        """Registers a placeholder Discord reply for the next turn on a thread."""

        if thread_id in self._streams:
            raise ValueError(f"thread already has an active stream: {thread_id}")
        self._streams[thread_id] = StreamState(thread_id=thread_id, reply_message=reply_message)

    async def abandon_stream(self, thread_id: str) -> None:
        """Drops an unfinished stream when turn creation fails."""

        state = self._streams.pop(thread_id, None)
        if state is None:
            return
        await self._cancel_flush_task(state)

    async def handle_notification(self, method: str, params: dict[str, Any]) -> None:
        """Consumes app-server notifications relevant to Discord streaming output."""

        if method == "turn/started":
            state = self._get_state(_string(params.get("threadId")))
            if state is None:
                return
            turn = _mapping(params.get("turn"))
            state.turn_id = _string(turn.get("id")) or state.turn_id
            return

        if method == "item/started":
            state = self._get_state(_string(params.get("threadId")))
            if state is None:
                return
            item = _mapping(params.get("item"))
            if _string(item.get("type")) != "agentMessage":
                return
            state.item_id = _string(item.get("id")) or state.item_id
            return

        if method == "item/agentMessage/delta":
            state = self._get_matching_state(
                thread_id=_string(params.get("threadId")),
                turn_id=_string(params.get("turnId")),
            )
            if state is None:
                return
            state.item_id = _string(params.get("itemId")) or state.item_id
            delta = _extract_delta_text(params.get("delta"))
            if not delta:
                return
            state.buffered_text += delta
            self._schedule_flush(state)
            return

        if method == "item/completed":
            state = self._get_matching_state(
                thread_id=_string(params.get("threadId")),
                turn_id=_string(params.get("turnId")),
            )
            if state is None:
                return
            item = _mapping(params.get("item"))
            if _string(item.get("type")) != "agentMessage":
                return
            state.item_id = _string(item.get("id")) or state.item_id
            item_text = _string(item.get("text"))
            if item_text:
                state.buffered_text = item_text
                self._schedule_flush(state)
            return

        if method == "turn/completed":
            state = self._get_matching_state(
                thread_id=_string(params.get("threadId")),
                turn_id=_string(_mapping(params.get("turn")).get("id")),
            )
            if state is None:
                return
            turn = _mapping(params.get("turn"))
            error_message = _extract_turn_error(turn)
            if error_message and not state.buffered_text:
                state.buffered_text = f"Turn failed: {error_message}"
            await self._cancel_flush_task(state)
            await self._flush_state(state)
            self._streams.pop(state.thread_id, None)

    def _get_state(self, thread_id: str) -> StreamState | None:
        if not thread_id:
            return None
        return self._streams.get(thread_id)

    def _get_matching_state(self, *, thread_id: str, turn_id: str) -> StreamState | None:
        state = self._get_state(thread_id)
        if state is None:
            return None
        if state.turn_id and turn_id and state.turn_id != turn_id:
            return None
        if turn_id and not state.turn_id:
            state.turn_id = turn_id
        return state

    def _schedule_flush(self, state: StreamState) -> None:
        if state.flush_task is not None and not state.flush_task.done():
            return
        state.flush_task = asyncio.create_task(self._flush_after_delay(state.thread_id))

    async def _flush_after_delay(self, thread_id: str) -> None:
        try:
            await asyncio.sleep(self.flush_interval_seconds)
            state = self._streams.get(thread_id)
            if state is None:
                return
            await self._flush_state(state)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("Failed to flush stream for thread %s", thread_id)

    async def _flush_state(self, state: StreamState) -> None:
        content = state.buffered_text or self.thinking_text
        rendered = _truncate_for_discord(content, self.max_message_length)
        if rendered == state.last_rendered_text:
            return
        await state.reply_message.edit(content=rendered)
        state.last_rendered_text = rendered

    async def _cancel_flush_task(self, state: StreamState) -> None:
        task = state.flush_task
        state.flush_task = None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


def _extract_delta_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = value.get("text")
        if isinstance(text, str):
            return text
    return ""


def _extract_turn_error(turn: dict[str, Any]) -> str:
    error = turn.get("error")
    if isinstance(error, str):
        return error
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str):
            return message
    return ""


def _truncate_for_discord(text: str, max_length: int) -> str:
    if len(text) <= max_length:
        return text
    suffix = "\n...[truncated]"
    budget = max_length - len(suffix)
    if budget <= 0:
        return text[:max_length]
    return f"{text[:budget]}{suffix}"


def _mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return {}


def _string(value: Any) -> str:
    if value is None:
        return ""
    return str(value)
