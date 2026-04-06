"""Application entrypoint for Discord Codex Gateway."""

from __future__ import annotations

import argparse
import asyncio
from contextlib import suppress
import logging
from pathlib import Path
import signal

from .appserver_client import AppServerClient
from .bot import GatewayBot
from .config import GatewaySettings, load_settings
from .event_router import EventRouter
from .mention_router import MentionRouter
from .panel_service import PanelService
from .session_store import SessionStore
from .stream_state import StreamStateManager
from .workspace_registry import WorkspaceRegistry


LOGGER = logging.getLogger(__name__)


class GatewayApplication:
    """Owns process-level lifecycle for the gateway."""

    def __init__(self, settings: GatewaySettings) -> None:
        self.settings = settings
        self.session_store = SessionStore(settings.database.path)
        self.workspace_registry = WorkspaceRegistry.from_configs(settings.workspaces.values())
        self.appserver_client = AppServerClient(settings.codex)
        self.event_router = EventRouter()
        self.stream_state = StreamStateManager()
        self.panel_service = PanelService(
            session_store=self.session_store,
            workspace_registry=self.workspace_registry,
            appserver_client=self.appserver_client,
            event_router=self.event_router,
        )
        self.mention_router = MentionRouter(
            session_store=self.session_store,
            appserver_client=self.appserver_client,
            panel_service=self.panel_service,
            event_router=self.event_router,
            stream_state=self.stream_state,
            mention_only=settings.discord.mention_only,
        )
        self.bot: GatewayBot | None = None
        self._bot_task: asyncio.Task[None] | None = None

    async def start(self, *, start_bot: bool) -> None:
        self.settings.ensure_runtime_directories()
        await self.session_store.initialize()
        await self.session_store.sync_workspaces(self.settings.workspaces.values())
        self.appserver_client.add_notification_handler(self.event_router.handle_notification)
        self.appserver_client.add_notification_handler(self.stream_state.handle_notification)
        await self.appserver_client.start()

        if start_bot:
            token = self.settings.discord.require_token()
            self.bot = GatewayBot(
                self.settings.discord,
                self.panel_service,
                self.mention_router,
            )
            self._bot_task = asyncio.create_task(self.bot.start(token))

    async def wait_until_stopped(self) -> None:
        if self._bot_task is None:
            return
        await self._bot_task

    async def stop(self) -> None:
        if self.bot is not None:
            await self.bot.close()
        if self._bot_task is not None:
            self._bot_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._bot_task
            self._bot_task = None
        await self.appserver_client.stop()
        await self.session_store.close()


async def run(settings: GatewaySettings, *, check_only: bool) -> None:
    _configure_logging(settings.log_level)
    app = GatewayApplication(settings)
    stop_event = asyncio.Event()
    _install_signal_handlers(stop_event)

    await app.start(start_bot=not check_only)
    LOGGER.info('Gateway runtime started')

    if check_only:
        await app.stop()
        LOGGER.info('Gateway check completed successfully')
        return

    stop_task = asyncio.create_task(stop_event.wait())
    app_task = asyncio.create_task(app.wait_until_stopped())
    try:
        done, pending = await asyncio.wait(
            {stop_task, app_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in done:
            await task
        for task in pending:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
    finally:
        await app.stop()
        LOGGER.info('Gateway runtime stopped')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='Discord Codex Gateway')
    parser.add_argument(
        '--config',
        type=Path,
        default=None,
        help='Path to gateway config TOML',
    )
    parser.add_argument(
        '--check',
        action='store_true',
        help='Initialize storage and app-server, then exit without starting Discord',
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = load_settings(args.config)
    asyncio.run(run(settings, check_only=args.check))


def _configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format='%(asctime)s %(levelname)s %(name)s %(message)s',
    )


def _install_signal_handlers(stop_event: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            return
