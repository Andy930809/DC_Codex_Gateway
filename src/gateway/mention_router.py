"""Discord message routing for active Codex sessions."""

from __future__ import annotations

import logging
import re
from typing import Any

from .appserver_client import AppServerClient
from .event_router import EventRouter
from .panel_service import PanelService
from .session_store import SessionStore
from .stream_state import StreamStateManager


LOGGER = logging.getLogger(__name__)


class MentionRouter:
    """Routes guild mentions and direct messages into the active Codex session."""

    def __init__(
        self,
        *,
        session_store: SessionStore,
        appserver_client: AppServerClient,
        panel_service: PanelService,
        event_router: EventRouter,
        stream_state: StreamStateManager,
        mention_only: bool,
        thinking_text: str = "Thinking...",
    ) -> None:
        self.session_store = session_store
        self.appserver_client = appserver_client
        self.panel_service = panel_service
        self.event_router = event_router
        self.stream_state = stream_state
        self.mention_only = mention_only
        self.thinking_text = thinking_text

    async def handle_message(self, message: Any, bot_user: Any) -> bool:
        """Returns whether the message was handled by the gateway."""

        if getattr(getattr(message, "author", None), "bot", False):
            return False

        is_direct_message = getattr(message, "guild", None) is None
        bot_user_id = getattr(bot_user, "id", None)
        mentioned = self._is_bot_mentioned(message, bot_user_id)
        if not is_direct_message and self.mention_only and not mentioned:
            return False

        prompt = self._extract_prompt(message, bot_user_id if mentioned else None)
        if not prompt:
            await self._reply(
                message,
                "Please include a prompt after mentioning the bot.",
            )
            return True

        channel = getattr(message, "channel", None)
        channel_id = getattr(channel, "id", None)
        if channel_id is None:
            LOGGER.warning("Ignoring message without a channel id")
            return False

        active_session = await self.session_store.get_active_session(channel_id)
        if active_session is None:
            view = self.panel_service.build_control_panel_view(channel_id)
            await self._reply(
                message,
                "No active session for this channel. Open the control panel, select a workspace, and create a session.",
                view=view,
            )
            return True

        if self.event_router.is_thread_busy(active_session.thread_id):
            await self._reply(
                message,
                f"Session `{active_session.session_name}` is already running. Wait for it to finish or stop the active turn first.",
            )
            return True

        reply_message = await self._reply(message, self.thinking_text)
        self.stream_state.begin_stream(thread_id=active_session.thread_id, reply_message=reply_message)
        try:
            await self.appserver_client.turn_start(
                active_session.thread_id,
                [self.appserver_client.make_text_input(prompt)],
            )
        except Exception as exc:
            await self.stream_state.abandon_stream(active_session.thread_id)
            await reply_message.edit(content=f"Failed to start turn: {exc}")
        return True

    def _is_bot_mentioned(self, message: Any, bot_user_id: int | None) -> bool:
        if bot_user_id is None:
            return False
        mentions = getattr(message, "mentions", None) or []
        return any(getattr(user, "id", None) == bot_user_id for user in mentions)

    def _extract_prompt(self, message: Any, bot_user_id: int | None) -> str:
        content = str(getattr(message, "content", "") or "")
        if bot_user_id is not None:
            content = re.sub(rf"<@!?{bot_user_id}>", " ", content)
        return content.strip()

    async def _reply(self, message: Any, content: str, *, view: Any | None = None) -> Any:
        kwargs: dict[str, Any] = {"mention_author": False}
        if view is not None:
            kwargs["view"] = view
        return await message.reply(content, **kwargs)
