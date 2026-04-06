import json
from pathlib import Path

import pytest

from gateway.session_store import SessionStore


@pytest.mark.asyncio
async def test_sync_workspaces_and_create_session_sets_active(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / 'gateway.db')
    await store.initialize()

    await store.sync_workspaces(
        [
            {'alias': 'codex', 'path': 'D:/Github/codex', 'description': 'codex repo', 'enabled': True}
        ]
    )
    workspaces = await store.list_workspaces()
    session = await store.create_session(
        session_id='session-1',
        channel_id='channel-1',
        session_name='fix-login',
        thread_id='thr_1',
        workspace_alias='codex',
    )
    active = await store.get_active_session('channel-1')
    state = await store.get_channel_state('channel-1')

    assert workspaces[0].alias == 'codex'
    assert session.session_id == 'session-1'
    assert active is not None
    assert active.session_id == 'session-1'
    assert state is not None
    assert state.default_workspace_alias == 'codex'

    await store.close()


@pytest.mark.asyncio
async def test_set_active_session_rejects_cross_channel(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / 'gateway.db')
    await store.initialize()

    await store.create_session(
        session_id='session-1',
        channel_id='channel-1',
        session_name='fix-login',
        thread_id='thr_1',
        workspace_alias='codex',
    )

    with pytest.raises(ValueError):
        await store.set_active_session('channel-2', 'session-1')

    await store.close()


@pytest.mark.asyncio
async def test_panel_message_and_channel_state_listing(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / 'gateway.db')
    await store.initialize()

    await store.set_channel_workspace('channel-1', 'codex')
    state = await store.set_panel_message('channel-1', 'message-1')
    states = await store.list_channel_states()

    assert state.panel_message_id == 'message-1'
    assert len(states) == 1
    assert states[0].channel_id == 'channel-1'

    await store.close()


@pytest.mark.asyncio
async def test_pending_request_lifecycle(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / 'gateway.db')
    await store.initialize()

    pending = await store.save_pending_request(
        request_id='req-1',
        thread_id='thr-1',
        channel_id='channel-1',
        kind='command_approval',
        request_payload={'command': 'git status'},
        turn_id='turn-1',
        session_id='session-1',
    )
    resolved = await store.resolve_pending_request(
        'req-1',
        status='resolved',
        response_payload={'decision': 'allow_once'},
        discord_message_id='msg-1',
    )

    assert pending.status == 'open'
    assert resolved.status == 'resolved'
    assert resolved.discord_message_id == 'msg-1'
    assert json.loads(resolved.response_payload_json or '{}') == {'decision': 'allow_once'}

    await store.close()
