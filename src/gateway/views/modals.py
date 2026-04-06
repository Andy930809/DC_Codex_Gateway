"""Discord modal components for session management."""

from __future__ import annotations

from typing import Any

import discord

from ..panel_service import PanelService
from . import send_ephemeral


class NewSessionModal(discord.ui.Modal):
    """Collects a new session name."""

    def __init__(self, panel_service: PanelService, channel_id: int) -> None:
        super().__init__(title='新会话')
        self.panel_service = panel_service
        self.channel_id = channel_id
        self.name = discord.ui.TextInput(
            label='Session Name',
            required=False,
            max_length=80,
            placeholder='Optional. Auto-generated when empty.',
        )
        self.add_item(self.name)

    async def on_submit(self, interaction: discord.Interaction[Any]) -> None:
        try:
            result = await self.panel_service.create_session(
                self.channel_id,
                str(self.name.value or '').strip() or None,
            )
            await send_ephemeral(interaction, result.message)
        except Exception as exc:
            await send_ephemeral(interaction, f'Failed to create session: {exc}')


class ForkSessionModal(discord.ui.Modal):
    """Collects a forked session name."""

    def __init__(self, panel_service: PanelService, channel_id: int) -> None:
        super().__init__(title='Fork 会话')
        self.panel_service = panel_service
        self.channel_id = channel_id
        self.name = discord.ui.TextInput(
            label='Fork Name',
            required=False,
            max_length=80,
            placeholder='Optional. Defaults to current-session-fork.',
        )
        self.add_item(self.name)

    async def on_submit(self, interaction: discord.Interaction[Any]) -> None:
        try:
            result = await self.panel_service.fork_session(
                self.channel_id,
                str(self.name.value or '').strip() or None,
            )
            await send_ephemeral(interaction, result.message)
        except Exception as exc:
            await send_ephemeral(interaction, f'Failed to fork session: {exc}')
