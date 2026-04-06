"""Session selection views."""

from __future__ import annotations

from typing import Any

import discord

from ..panel_service import PanelService
from ..session_store import SessionRecord
from . import send_ephemeral


class SessionSelect(discord.ui.Select):
    """Allows switching to an existing session."""

    def __init__(
        self,
        panel_service: PanelService,
        channel_id: int,
        sessions: list[SessionRecord],
        active_session_id: str | None,
    ) -> None:
        self.panel_service = panel_service
        self.channel_id = channel_id
        options = [
            discord.SelectOption(
                label=item.session_name,
                value=item.session_id,
                description=item.thread_id,
                default=item.session_id == active_session_id,
            )
            for item in sessions[:25]
        ]
        super().__init__(placeholder='Choose a session', min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction[Any]) -> None:
        try:
            result = await self.panel_service.switch_session(
                self.channel_id,
                self.values[0],
            )
            await send_ephemeral(interaction, result.message)
        except Exception as exc:
            await send_ephemeral(interaction, f'Failed to switch session: {exc}')


class SessionSelectView(discord.ui.View):
    """Ephemeral wrapper view for session switching."""

    def __init__(
        self,
        panel_service: PanelService,
        channel_id: int,
        sessions: list[SessionRecord],
        active_session_id: str | None,
    ) -> None:
        super().__init__(timeout=300)
        self.add_item(SessionSelect(panel_service, channel_id, sessions, active_session_id))
