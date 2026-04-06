"""Main control panel view."""

from __future__ import annotations

from typing import Any

import discord

from ..panel_service import PanelService
from . import send_ephemeral
from .modals import ForkSessionModal, NewSessionModal


class ControlPanelView(discord.ui.View):
    """Control panel buttons for ephemeral or channel-bound entrypoints."""

    def __init__(self, panel_service: PanelService, channel_id: int, *, timeout: float | None = 300) -> None:
        super().__init__(timeout=timeout)
        self.panel_service = panel_service
        self.channel_id = channel_id

    @discord.ui.button(label='工作区', style=discord.ButtonStyle.secondary, row=0)
    async def workspace_button(
        self,
        interaction: discord.Interaction[Any],
        _button: discord.ui.Button[Any],
    ) -> None:
        view = await self.panel_service.build_workspace_select_view(self.channel_id)
        await send_ephemeral(interaction, '请选择默认工作区。', view=view)

    @discord.ui.button(label='新会话', style=discord.ButtonStyle.primary, row=0)
    async def new_session_button(
        self,
        interaction: discord.Interaction[Any],
        _button: discord.ui.Button[Any],
    ) -> None:
        await interaction.response.send_modal(NewSessionModal(self.panel_service, self.channel_id))

    @discord.ui.button(label='会话列表', style=discord.ButtonStyle.secondary, row=0)
    async def session_list_button(
        self,
        interaction: discord.Interaction[Any],
        _button: discord.ui.Button[Any],
    ) -> None:
        sessions = await self.panel_service.list_sessions(self.channel_id)
        if not sessions:
            await send_ephemeral(interaction, '当前频道还没有可切换的会话。')
            return
        view = await self.panel_service.build_session_select_view(self.channel_id)
        await send_ephemeral(interaction, '请选择要切换的会话。', view=view)

    @discord.ui.button(label='Fork', style=discord.ButtonStyle.secondary, row=1)
    async def fork_button(
        self,
        interaction: discord.Interaction[Any],
        _button: discord.ui.Button[Any],
    ) -> None:
        await interaction.response.send_modal(ForkSessionModal(self.panel_service, self.channel_id))

    @discord.ui.button(label='停止', style=discord.ButtonStyle.danger, row=1)
    async def stop_button(
        self,
        interaction: discord.Interaction[Any],
        _button: discord.ui.Button[Any],
    ) -> None:
        try:
            result = await self.panel_service.stop_active_turn(
                self.channel_id,
            )
            await send_ephemeral(interaction, result.message)
        except Exception as exc:
            await send_ephemeral(interaction, f'Failed to stop active turn: {exc}')
