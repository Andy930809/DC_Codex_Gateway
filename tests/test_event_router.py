import pytest

from gateway.event_router import EventRouter


@pytest.mark.asyncio
async def test_turn_lifecycle_tracks_active_turn() -> None:
    router = EventRouter()

    await router.handle_notification(
        'turn/started',
        {'threadId': 'thr-1', 'turn': {'id': 'turn-1', 'status': 'running'}},
    )

    assert router.is_thread_busy('thr-1') is True
    assert router.get_active_turn_id('thr-1') == 'turn-1'
    assert router.get_thread_status('thr-1') == 'running'

    await router.handle_notification(
        'turn/completed',
        {'threadId': 'thr-1', 'turn': {'id': 'turn-1', 'status': 'completed'}},
    )

    assert router.is_thread_busy('thr-1') is False
    assert router.get_active_turn_id('thr-1') is None
    assert router.get_thread_status('thr-1') == 'completed'


@pytest.mark.asyncio
async def test_thread_status_update_is_tracked() -> None:
    router = EventRouter()

    await router.handle_notification(
        'thread/started',
        {'thread': {'id': 'thr-1', 'status': 'idle'}},
    )
    await router.handle_notification(
        'thread/status/changed',
        {'threadId': 'thr-1', 'status': 'busy'},
    )

    assert router.get_thread_status('thr-1') == 'busy'
    assert router.is_thread_busy('thr-1') is True


@pytest.mark.asyncio
async def test_status_objects_are_normalized_to_type_field() -> None:
    router = EventRouter()

    await router.handle_notification(
        'thread/started',
        {'thread': {'id': 'thr-1', 'status': {'type': 'idle'}}},
    )
    await router.handle_notification(
        'thread/status/changed',
        {'threadId': 'thr-1', 'status': {'type': 'busy'}},
    )

    assert router.get_thread_status('thr-1') == 'busy'
