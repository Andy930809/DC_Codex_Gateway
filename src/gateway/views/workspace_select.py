"""Workspace selection views."""

from __future__ import annotations

from typing import Any

import discord

from ..panel_service import PanelService
from . import send_ephemeral


class WorkspaceSelect(discord.ui.Select):
    """Allows choosing the default workspace for a channel."""

    def __init__(self, panel_service: PanelService, channel_id: int, selected_alias: str | None) -> None:
        self.panel_service = panel_service
        self.channel_id = channel_id
        options = [discord.SelectOption(**item) for item in panel_service.workspace_registry.to_select_options(selected_alias)]
        super().__init__(placeholder='Choose a workspace', min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction[Any]) -> None:
        try:
            result = await self.panel_service.set_workspace(
                self.channel_id,
                self.values[0],
            )
            await send_ephemeral(interaction, result.message)
        except Exception as exc:
            await send_ephemeral(interaction, f'Failed to set workspace: {exc}')


class WorkspaceSelectView(discord.ui.View):
    """Ephemeral wrapper view for workspace selection."""

    def __init__(self, panel_service: PanelService, channel_id: int, selected_alias: str | None) -> None:
        super().__init__(timeout=300)
        self.add_item(WorkspaceSelect(panel_service, channel_id, selected_alias))
