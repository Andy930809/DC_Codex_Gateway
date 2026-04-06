"""Discord bot runtime and control panel entrypoints."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from .config import DiscordSettings
from .mention_router import MentionRouter
from .panel_service import PanelService


LOGGER = logging.getLogger(__name__)


class GatewayBot(commands.Bot):
    """Discord bot shell with control panel commands."""

    def __init__(
        self,
        settings: DiscordSettings,
        panel_service: PanelService,
        mention_router: MentionRouter,
    ) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix='!', intents=intents, help_command=None)
        self.settings = settings
        self.panel_service = panel_service
        self.mention_router = mention_router
        self._panels_restored = False

    async def setup_hook(self) -> None:
        await self.add_cog(ControlPanelCog(self))
        await self._sync_app_commands()
        LOGGER.info('Discord setup hook completed')

    async def on_ready(self) -> None:
        if not self._panels_restored:
            await self.panel_service.restore_panels(self)
            self._panels_restored = True
        if self.user:
            LOGGER.info(
                'Discord bot connected as %s (guilds=%s)',
                self.user,
                len(self.guilds),
            )

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return
        if not self.is_allowed_guild(message.guild.id if message.guild else None):
            return
        if self.user is not None:
            await self.mention_router.handle_message(message, self.user)
        await self.process_commands(message)

    def is_allowed_guild(self, guild_id: int | None) -> bool:
        if guild_id is None:
            return True
        if not self.settings.allowed_guild_ids:
            return True
        return str(guild_id) in self.settings.allowed_guild_ids

    async def _sync_app_commands(self) -> None:
        if not self.settings.sync_commands:
            return

        if self.settings.allowed_guild_ids:
            for guild_id in self.settings.allowed_guild_ids:
                guild = discord.Object(id=int(guild_id))
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
                LOGGER.info('Synced %s app commands to guild %s', len(synced), guild_id)
            return

        synced = await self.tree.sync()
        LOGGER.info('Synced %s global app commands', len(synced))


class ControlPanelCog(commands.Cog):
    """Slash-command entrypoint for control panel management."""

    def __init__(self, bot: GatewayBot) -> None:
        self.bot = bot

    @app_commands.command(name='panel', description='Open the Codex control panel for this channel')
    async def panel(self, interaction: discord.Interaction) -> None:
        if not self.bot.is_allowed_guild(interaction.guild_id):
            await interaction.response.send_message('This guild is not allowed.', ephemeral=True)
            return
        if interaction.channel is None:
            await interaction.response.send_message('Control panel requires a message channel.', ephemeral=True)
            return

        content, view = await self.bot.panel_service.build_panel_response(interaction.channel.id)
        await interaction.response.send_message(content, ephemeral=True, view=view)
