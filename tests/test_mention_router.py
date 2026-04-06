from types import SimpleNamespace

import pytest

from gateway.mention_router import MentionRouter
from gateway.session_store import SessionRecord


class FakeSessionStore:
    def __init__(self, active_session: SessionRecord | None) -> None:
        self.active_session = active_session
        self.calls: list[int] = []

    async def get_active_session(self, channel_id: int) -> SessionRecord | None:
        self.calls.append(channel_id)
        return self.active_session


class FakeAppServerClient:
    def __init__(self) -> None:
        self.turn_start_calls: list[tuple[str, list[dict[str, object]]]] = []

    async def turn_start(self, thread_id: str, input_items: list[dict[str, object]]) -> dict[str, object]:
        self.turn_start_calls.append((thread_id, input_items))
        return {"turn": {"id": "turn-1"}}

    @staticmethod
    def make_text_input(text: str) -> dict[str, object]:
        return {"type": "text", "text": text, "text_elements": []}


class FakePanelService:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def build_control_panel_view(self, channel_id: int) -> object:
        self.calls.append(channel_id)
        return object()


class FakeEventRouter:
    def __init__(self, *, busy: bool = False) -> None:
        self.busy = busy
        self.calls: list[str] = []

    def is_thread_busy(self, thread_id: str) -> bool:
        self.calls.append(thread_id)
        return self.busy


class FakeStreamState:
    def __init__(self) -> None:
        self.begin_calls: list[tuple[str, object]] = []
        self.abandon_calls: list[str] = []

    def begin_stream(self, *, thread_id: str, reply_message: object) -> None:
        self.begin_calls.append((thread_id, reply_message))

    async def abandon_stream(self, thread_id: str) -> None:
        self.abandon_calls.append(thread_id)


class FakeReplyMessage:
    def __init__(self, content: str) -> None:
        self.content = content
        self.edits: list[str] = []

    async def edit(self, *, content: str) -> None:
        self.content = content
        self.edits.append(content)


class FakeMessage:
    def __init__(
        self,
        *,
        content: str,
        channel_id: int = 123,
        mentions: list[object] | None = None,
        guild: object | None = None,
    ) -> None:
        self.content = content
        self.channel = SimpleNamespace(id=channel_id)
        self.mentions = mentions or []
        self.guild = guild
        self.author = SimpleNamespace(bot=False)
        self.reply_calls: list[tuple[str, dict[str, object], FakeReplyMessage]] = []

    async def reply(self, content: str, **kwargs: object) -> FakeReplyMessage:
        reply_message = FakeReplyMessage(content)
        self.reply_calls.append((content, kwargs, reply_message))
        return reply_message


def _session() -> SessionRecord:
    return SessionRecord(
        session_id="session-1",
        channel_id="123",
        session_name="test-session",
        thread_id="thread-1",
        workspace_alias="gateway",
        archived=False,
        created_at="now",
        updated_at="now",
    )


@pytest.mark.asyncio
async def test_handle_message_starts_turn_for_guild_mention() -> None:
    session_store = FakeSessionStore(_session())
    appserver_client = FakeAppServerClient()
    stream_state = FakeStreamState()
    router = MentionRouter(
        session_store=session_store,
        appserver_client=appserver_client,
        panel_service=FakePanelService(),
        event_router=FakeEventRouter(),
        stream_state=stream_state,
        mention_only=True,
    )
    bot_user = SimpleNamespace(id=999)
    message = FakeMessage(
        content="<@999> fix the test",
        mentions=[bot_user],
        guild=SimpleNamespace(id=456),
    )

    handled = await router.handle_message(message, bot_user)

    assert handled is True
    assert len(message.reply_calls) == 1
    assert message.reply_calls[0][0] == "Thinking..."
    assert appserver_client.turn_start_calls == [
        (
            "thread-1",
            [{"type": "text", "text": "fix the test", "text_elements": []}],
        )
    ]
    assert stream_state.begin_calls == [("thread-1", message.reply_calls[0][2])]


@pytest.mark.asyncio
async def test_handle_message_guides_when_no_active_session() -> None:
    panel_service = FakePanelService()
    router = MentionRouter(
        session_store=FakeSessionStore(None),
        appserver_client=FakeAppServerClient(),
        panel_service=panel_service,
        event_router=FakeEventRouter(),
        stream_state=FakeStreamState(),
        mention_only=True,
    )
    bot_user = SimpleNamespace(id=999)
    message = FakeMessage(
        content="<@999> hello",
        mentions=[bot_user],
        guild=SimpleNamespace(id=456),
    )

    handled = await router.handle_message(message, bot_user)

    assert handled is True
    assert len(message.reply_calls) == 1
    content, kwargs, _reply = message.reply_calls[0]
    assert content.startswith("No active session for this channel.")
    assert "view" in kwargs
    assert panel_service.calls == [123]


@pytest.mark.asyncio
async def test_handle_message_ignores_non_mention_in_guild_when_mention_only() -> None:
    router = MentionRouter(
        session_store=FakeSessionStore(_session()),
        appserver_client=FakeAppServerClient(),
        panel_service=FakePanelService(),
        event_router=FakeEventRouter(),
        stream_state=FakeStreamState(),
        mention_only=True,
    )
    bot_user = SimpleNamespace(id=999)
    message = FakeMessage(
        content="hello without mention",
        mentions=[],
        guild=SimpleNamespace(id=456),
    )

    handled = await router.handle_message(message, bot_user)

    assert handled is False
    assert message.reply_calls == []
