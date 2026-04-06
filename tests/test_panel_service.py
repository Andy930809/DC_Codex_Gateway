from pathlib import Path

import pytest

from gateway.event_router import EventRouter
from gateway.panel_service import PanelService
from gateway.session_store import SessionStore
from gateway.workspace_registry import WorkspaceRegistry


class FakeAppServerClient:
    def __init__(self) -> None:
        self.thread_start_calls: list[dict[str, object]] = []
        self.thread_resume_calls: list[str] = []
        self.thread_fork_calls: list[str] = []
        self.turn_interrupt_calls: list[tuple[str, str]] = []
        self._thread_counter = 0

    async def thread_start(self, cwd: str, **kwargs: object) -> dict[str, object]:
        self._thread_counter += 1
        self.thread_start_calls.append({'cwd': cwd, 'kwargs': kwargs})
        return {'thread': {'id': f'thr-{self._thread_counter}'}}

    async def thread_resume(self, thread_id: str, **kwargs: object) -> dict[str, object]:
        self.thread_resume_calls.append(thread_id)
        return {'thread': {'id': thread_id}}

    async def thread_fork(self, thread_id: str, **kwargs: object) -> dict[str, object]:
        self._thread_counter += 1
        self.thread_fork_calls.append(thread_id)
        return {'thread': {'id': f'thr-{self._thread_counter}'}}

    async def turn_interrupt(self, thread_id: str, turn_id: str) -> dict[str, object]:
        self.turn_interrupt_calls.append((thread_id, turn_id))
        return {}


class FakeMessage:
    def __init__(self, message_id: int, content: str, view: object) -> None:
        self.id = message_id
        self.content = content
        self.view = view
        self.jump_url = f'https://discord.test/messages/{message_id}'
        self.edits = 0
        self.pinned = False
        self.pin_calls = 0

    async def edit(self, *, content: str | None = None, view: object | None = None) -> None:
        if content is not None:
            self.content = content
        if view is not None:
            self.view = view
        self.edits += 1

    async def pin(self) -> None:
        self.pinned = True
        self.pin_calls += 1


class FakeChannel:
    def __init__(self, channel_id: int) -> None:
        self.id = channel_id
        self._next_message_id = 1000
        self.messages: dict[int, FakeMessage] = {}

    async def send(self, *, content: str, view: object) -> FakeMessage:
        self._next_message_id += 1
        message = FakeMessage(self._next_message_id, content, view)
        self.messages[message.id] = message
        return message

    async def fetch_message(self, message_id: int) -> FakeMessage:
        if message_id not in self.messages:
            raise LookupError(message_id)
        return self.messages[message_id]


class FakeBot:
    def __init__(self, channels: dict[int, FakeChannel]) -> None:
        self.channels = channels

    def get_channel(self, channel_id: int) -> FakeChannel | None:
        return self.channels.get(channel_id)

    async def fetch_channel(self, channel_id: int) -> FakeChannel | None:
        return self.channels.get(channel_id)


@pytest.mark.asyncio
async def test_ensure_panel_creates_and_updates_existing_message(tmp_path: Path) -> None:
    service, channel, store, _app, _router = await _build_service(tmp_path)

    first_message = await service.ensure_panel(channel)
    state = await store.get_channel_state(channel.id)
    assert state is not None
    assert state.panel_message_id == str(first_message.id)
    assert 'Workspace: not selected' in first_message.content
    assert len(first_message.view.children) == 5
    assert first_message.pinned is True
    assert first_message.pin_calls == 1

    await service.set_workspace(channel.id, 'codex', channel=channel)

    assert len(channel.messages) == 1
    assert first_message.edits == 1
    assert 'Workspace: codex' in first_message.content
    assert first_message.pin_calls == 1


@pytest.mark.asyncio
async def test_create_switch_fork_and_stop_session_flow(tmp_path: Path) -> None:
    service, channel, store, app_client, router = await _build_service(tmp_path)

    await service.set_workspace(channel.id, 'codex', channel=channel)
    create_result = await service.create_session(channel.id, 'fix login', channel=channel)
    first_session = create_result.snapshot.active_session
    assert first_session is not None
    assert Path(str(app_client.thread_start_calls[0]['cwd'])) == Path('D:/Github/codex')

    second_session = await store.create_session(
        session_id='session-manual',
        channel_id=channel.id,
        session_name='follow-up',
        thread_id='thr-manual',
        workspace_alias='codex',
    )
    switch_result = await service.switch_session(channel.id, second_session.session_id, channel=channel)
    assert switch_result.snapshot.active_session is not None
    assert switch_result.snapshot.active_session.session_id == second_session.session_id
    assert app_client.thread_resume_calls == ['thr-manual']

    fork_result = await service.fork_session(channel.id, 'follow-up-fork', channel=channel)
    assert fork_result.snapshot.active_session is not None
    assert fork_result.snapshot.active_session.thread_id.startswith('thr-')
    assert app_client.thread_fork_calls == ['thr-manual']

    active_session = fork_result.snapshot.active_session
    assert active_session is not None
    await router.handle_notification(
        'turn/started',
        {'threadId': active_session.thread_id, 'turn': {'id': 'turn-1', 'status': 'running'}},
    )
    stop_result = await service.stop_active_turn(channel.id, channel=channel)
    assert stop_result.snapshot.active_turn_id == 'turn-1'
    assert app_client.turn_interrupt_calls == [(active_session.thread_id, 'turn-1')]


@pytest.mark.asyncio
async def test_restore_panels_reuses_known_channels(tmp_path: Path) -> None:
    service, channel, _store, _app, _router = await _build_service(tmp_path)

    message = await service.ensure_panel(channel)
    bot = FakeBot({channel.id: channel})

    await service.restore_panels(bot)

    assert message.edits == 1


async def _build_service(tmp_path: Path) -> tuple[PanelService, FakeChannel, SessionStore, FakeAppServerClient, EventRouter]:
    store = SessionStore(tmp_path / 'gateway.db')
    await store.initialize()
    await store.sync_workspaces(
        [
            {'alias': 'codex', 'path': 'D:/Github/codex', 'description': 'codex repo', 'enabled': True},
            {'alias': 'fuanbot', 'path': 'D:/Github/FuanBOT', 'description': 'fuanbot repo', 'enabled': True},
        ]
    )
    registry = WorkspaceRegistry.from_configs(
        [
            {'alias': 'codex', 'path': 'D:/Github/codex', 'description': 'codex repo', 'enabled': True},
            {'alias': 'fuanbot', 'path': 'D:/Github/FuanBOT', 'description': 'fuanbot repo', 'enabled': True},
        ]
    )
    app_client = FakeAppServerClient()
    router = EventRouter()
    service = PanelService(
        session_store=store,
        workspace_registry=registry,
        appserver_client=app_client,
        event_router=router,
    )
    return service, FakeChannel(12345), store, app_client, router

