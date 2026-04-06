"""Control panel service for Discord session management."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable

from .appserver_client import AppServerClient
from .event_router import EventRouter
from .session_store import ChannelStateRecord, SessionRecord, SessionStore
from .workspace_registry import WorkspaceDefinition, WorkspaceRegistry, WorkspaceRegistryError


LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class PanelSnapshot:
    channel_id: str
    panel_message_id: str | None
    default_workspace: WorkspaceDefinition | None
    active_session: SessionRecord | None
    sessions: list[SessionRecord]
    active_turn_id: str | None
    runtime_status: str


@dataclass(slots=True)
class PanelActionResult:
    message: str
    snapshot: PanelSnapshot


class PanelService:
    """Coordinates workspace, session, and control panel operations."""

    def __init__(
        self,
        *,
        session_store: SessionStore,
        workspace_registry: WorkspaceRegistry,
        appserver_client: AppServerClient,
        event_router: EventRouter,
    ) -> None:
        self.session_store = session_store
        self.workspace_registry = workspace_registry
        self.appserver_client = appserver_client
        self.event_router = event_router

    async def get_snapshot(self, channel_id: str | int) -> PanelSnapshot:
        channel_key = str(channel_id)
        state = await self.session_store.get_channel_state(channel_key)
        active_session = await self.session_store.get_active_session(channel_key)
        sessions = await self.session_store.list_channel_sessions(channel_key)
        default_workspace = None
        active_turn_id = None
        runtime_status = 'idle'
        if state and state.default_workspace_alias:
            default_workspace = self.workspace_registry.get(state.default_workspace_alias)
        if active_session is not None:
            active_turn_id = self.event_router.get_active_turn_id(active_session.thread_id)
            runtime_status = self.event_router.get_thread_status(active_session.thread_id)
        return PanelSnapshot(
            channel_id=channel_key,
            panel_message_id=state.panel_message_id if state else None,
            default_workspace=default_workspace,
            active_session=active_session,
            sessions=sessions,
            active_turn_id=active_turn_id,
            runtime_status=runtime_status,
        )

    def render_panel_text(self, snapshot: PanelSnapshot) -> str:
        workspace_text = snapshot.default_workspace.alias if snapshot.default_workspace else 'not selected'
        active_session_text = snapshot.active_session.session_name if snapshot.active_session else 'none'
        status_text = snapshot.runtime_status
        if snapshot.active_turn_id:
            status_text = f'{status_text} (turn {snapshot.active_turn_id})'
        session_count = len(snapshot.sessions)
        lines = [
            'Discord Codex Gateway Control Panel',
            f'Workspace: {workspace_text}',
            f'Active Session: {active_session_text}',
            f'Status: {status_text}',
            f'Sessions: {session_count}',
        ]
        if snapshot.active_session is not None:
            lines.append(f'Thread: {snapshot.active_session.thread_id}')
        return '\n'.join(lines)

    async def build_panel_response(self, channel_id: str | int) -> tuple[str, Any]:
        snapshot = await self.get_snapshot(channel_id)
        content = self.render_panel_text(snapshot)
        view = self.build_control_panel_view(channel_id)
        return content, view

    async def ensure_panel(self, channel: Any) -> Any:
        snapshot = await self.get_snapshot(channel.id)
        content = self.render_panel_text(snapshot)
        view = self.build_control_panel_view(channel.id, persistent=True)
        message = None
        if snapshot.panel_message_id is not None and hasattr(channel, 'fetch_message'):
            try:
                message = await channel.fetch_message(int(snapshot.panel_message_id))
                await message.edit(content=content, view=view)
            except Exception:
                LOGGER.info('Panel message missing for channel %s, recreating', channel.id)
                message = None
        if message is None:
            message = await channel.send(content=content, view=view)
        await self._pin_panel_message(message)
        await self.session_store.set_panel_message(channel.id, message.id)
        return message

    async def refresh_panel(self, channel: Any) -> Any:
        return await self.ensure_panel(channel)

    async def restore_panels(self, bot: Any) -> None:
        states = await self.session_store.list_channel_states()
        for state in states:
            if state.panel_message_id is None:
                continue
            channel = bot.get_channel(int(state.channel_id))
            if channel is None and hasattr(bot, 'fetch_channel'):
                try:
                    channel = await bot.fetch_channel(int(state.channel_id))
                except Exception:
                    LOGGER.warning('Failed to fetch channel %s during panel restore', state.channel_id)
                    continue
            if channel is None:
                continue
            await self.ensure_panel(channel)

    async def set_workspace(
        self,
        channel_id: str | int,
        alias: str,
        *,
        channel: Any | None = None,
    ) -> PanelActionResult:
        self.workspace_registry.require(alias)
        await self.session_store.set_channel_workspace(channel_id, alias)
        if channel is not None:
            await self.refresh_panel(channel)
        snapshot = await self.get_snapshot(channel_id)
        return PanelActionResult(
            message=f'Default workspace set to `{alias}`.',
            snapshot=snapshot,
        )

    async def create_session(
        self,
        channel_id: str | int,
        name: str | None,
        *,
        channel: Any | None = None,
    ) -> PanelActionResult:
        state = await self._require_channel_state(channel_id)
        workspace = self._require_workspace_from_state(state)
        session_name = await self._build_unique_session_name(channel_id, name)
        result = await self.appserver_client.thread_start(cwd=str(workspace.path))
        thread_id = str(result['thread']['id'])
        session = await self.session_store.create_session(
            session_id=_generate_session_id(),
            channel_id=channel_id,
            session_name=session_name,
            thread_id=thread_id,
            workspace_alias=workspace.alias,
        )
        if channel is not None:
            await self.refresh_panel(channel)
        snapshot = await self.get_snapshot(channel_id)
        return PanelActionResult(
            message=f'Created session `{session.session_name}` in workspace `{workspace.alias}`.',
            snapshot=snapshot,
        )

    async def switch_session(
        self,
        channel_id: str | int,
        session_id: str,
        *,
        channel: Any | None = None,
    ) -> PanelActionResult:
        session = await self._require_session(channel_id, session_id)
        await self.appserver_client.thread_resume(session.thread_id)
        await self.session_store.set_active_session(channel_id, session.session_id)
        if channel is not None:
            await self.refresh_panel(channel)
        snapshot = await self.get_snapshot(channel_id)
        return PanelActionResult(
            message=f'Switched active session to `{session.session_name}`.',
            snapshot=snapshot,
        )

    async def fork_session(
        self,
        channel_id: str | int,
        name: str | None,
        *,
        channel: Any | None = None,
    ) -> PanelActionResult:
        active_session = await self.session_store.get_active_session(channel_id)
        if active_session is None:
            raise ValueError('no active session to fork')
        session_name = await self._build_unique_session_name(channel_id, name or f'{active_session.session_name}-fork')
        result = await self.appserver_client.thread_fork(active_session.thread_id)
        thread_id = str(result['thread']['id'])
        session = await self.session_store.create_session(
            session_id=_generate_session_id(),
            channel_id=channel_id,
            session_name=session_name,
            thread_id=thread_id,
            workspace_alias=active_session.workspace_alias,
        )
        if channel is not None:
            await self.refresh_panel(channel)
        snapshot = await self.get_snapshot(channel_id)
        return PanelActionResult(
            message=f'Forked session into `{session.session_name}`.',
            snapshot=snapshot,
        )

    async def stop_active_turn(
        self,
        channel_id: str | int,
        *,
        channel: Any | None = None,
    ) -> PanelActionResult:
        active_session = await self.session_store.get_active_session(channel_id)
        if active_session is None:
            raise ValueError('no active session to stop')
        active_turn_id = self.event_router.get_active_turn_id(active_session.thread_id)
        if active_turn_id is None:
            raise ValueError('no active turn is currently running')
        await self.appserver_client.turn_interrupt(active_session.thread_id, active_turn_id)
        if channel is not None:
            await self.refresh_panel(channel)
        snapshot = await self.get_snapshot(channel_id)
        return PanelActionResult(
            message=f'Stop requested for turn `{active_turn_id}`.',
            snapshot=snapshot,
        )

    async def list_sessions(self, channel_id: str | int) -> list[SessionRecord]:
        return await self.session_store.list_channel_sessions(channel_id)

    async def list_workspace_options(self, channel_id: str | int) -> list[dict[str, Any]]:
        snapshot = await self.get_snapshot(channel_id)
        selected_alias = snapshot.default_workspace.alias if snapshot.default_workspace else None
        return self.workspace_registry.to_select_options(selected_alias)

    def build_control_panel_view(self, channel_id: str | int, *, persistent: bool = False) -> Any:
        from .views.control_panel import ControlPanelView

        timeout = None if persistent else 300
        return ControlPanelView(self, int(channel_id), timeout=timeout)

    async def build_workspace_select_view(self, channel_id: str | int) -> Any:
        from .views.workspace_select import WorkspaceSelectView

        snapshot = await self.get_snapshot(channel_id)
        selected_alias = snapshot.default_workspace.alias if snapshot.default_workspace else None
        return WorkspaceSelectView(self, int(channel_id), selected_alias)

    async def build_session_select_view(self, channel_id: str | int) -> Any:
        from .views.session_select import SessionSelectView

        sessions = await self.session_store.list_channel_sessions(channel_id)
        active_session = await self.session_store.get_active_session(channel_id)
        active_session_id = active_session.session_id if active_session else None
        return SessionSelectView(self, int(channel_id), sessions, active_session_id)

    async def _build_unique_session_name(self, channel_id: str | int, preferred_name: str | None) -> str:
        base_name = _normalize_session_name(preferred_name)
        if not base_name:
            base_name = datetime.now().strftime('s%Y%m%d-%H%M%S')
        existing_names = {item.session_name for item in await self.session_store.list_channel_sessions(channel_id, include_archived=True)}
        if base_name not in existing_names:
            return base_name
        counter = 2
        while True:
            candidate = f'{base_name}-{counter}'
            if candidate not in existing_names:
                return candidate
            counter += 1

    async def _require_channel_state(self, channel_id: str | int) -> ChannelStateRecord:
        state = await self.session_store.get_channel_state(channel_id)
        if state is None or state.default_workspace_alias is None:
            raise WorkspaceRegistryError('select a workspace before creating a session')
        return state

    def _require_workspace_from_state(self, state: ChannelStateRecord) -> WorkspaceDefinition:
        if state.default_workspace_alias is None:
            raise WorkspaceRegistryError('default workspace is not set')
        return self.workspace_registry.require(state.default_workspace_alias)

    async def _require_session(self, channel_id: str | int, session_id: str) -> SessionRecord:
        session = await self.session_store.get_session(session_id)
        if session is None:
            raise ValueError(f'unknown session: {session_id}')
        if session.channel_id != str(channel_id):
            raise ValueError('session does not belong to this channel')
        return session

    async def _pin_panel_message(self, message: Any) -> None:
        if not hasattr(message, 'pin'):
            return
        if getattr(message, 'pinned', False):
            return
        try:
            await message.pin()
        except Exception:
            LOGGER.warning('Failed to pin control panel message %s', getattr(message, 'id', 'unknown'))


def _normalize_session_name(value: str | None) -> str:
    if value is None:
        return ''
    collapsed = re.sub(r'\s+', '-', value.strip())
    collapsed = re.sub(r'[^A-Za-z0-9._-]+', '-', collapsed)
    return collapsed.strip('-_.')


def _generate_session_id() -> str:
    return datetime.now(timezone.utc).strftime('s%Y%m%d%H%M%S%f')

