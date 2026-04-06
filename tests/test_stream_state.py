import pytest

from gateway.stream_state import StreamStateManager


class FakeReplyMessage:
    def __init__(self) -> None:
        self.edits: list[str] = []

    async def edit(self, *, content: str) -> None:
        self.edits.append(content)


@pytest.mark.asyncio
async def test_stream_state_renders_agent_message_delta_on_turn_completed() -> None:
    manager = StreamStateManager(flush_interval_seconds=0)
    reply_message = FakeReplyMessage()
    manager.begin_stream(thread_id="thread-1", reply_message=reply_message)

    await manager.handle_notification(
        "turn/started",
        {"threadId": "thread-1", "turn": {"id": "turn-1", "status": "inProgress"}},
    )
    await manager.handle_notification(
        "item/agentMessage/delta",
        {
            "threadId": "thread-1",
            "turnId": "turn-1",
            "itemId": "item-1",
            "delta": "OK",
        },
    )
    await manager.handle_notification(
        "turn/completed",
        {"threadId": "thread-1", "turn": {"id": "turn-1", "status": "completed", "error": None}},
    )

    assert reply_message.edits == ["OK"]


@pytest.mark.asyncio
async def test_stream_state_uses_completed_item_text_when_delta_is_missing() -> None:
    manager = StreamStateManager(flush_interval_seconds=0)
    reply_message = FakeReplyMessage()
    manager.begin_stream(thread_id="thread-1", reply_message=reply_message)

    await manager.handle_notification(
        "turn/started",
        {"threadId": "thread-1", "turn": {"id": "turn-1", "status": "inProgress"}},
    )
    await manager.handle_notification(
        "item/completed",
        {
            "threadId": "thread-1",
            "turnId": "turn-1",
            "item": {"type": "agentMessage", "id": "item-1", "text": "Final answer"},
        },
    )
    await manager.handle_notification(
        "turn/completed",
        {"threadId": "thread-1", "turn": {"id": "turn-1", "status": "completed", "error": None}},
    )

    assert reply_message.edits == ["Final answer"]


@pytest.mark.asyncio
async def test_stream_state_surfaces_turn_error_when_no_text_arrives() -> None:
    manager = StreamStateManager(flush_interval_seconds=0)
    reply_message = FakeReplyMessage()
    manager.begin_stream(thread_id="thread-1", reply_message=reply_message)

    await manager.handle_notification(
        "turn/started",
        {"threadId": "thread-1", "turn": {"id": "turn-1", "status": "inProgress"}},
    )
    await manager.handle_notification(
        "turn/completed",
        {
            "threadId": "thread-1",
            "turn": {"id": "turn-1", "status": "failed", "error": {"message": "boom"}},
        },
    )

    assert reply_message.edits == ["Turn failed: boom"]
