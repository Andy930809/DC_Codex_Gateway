from types import SimpleNamespace

import pytest

from gateway.views import send_ephemeral


class DummyResponse:
    def __init__(self, *, done: bool) -> None:
        self._done = done
        self.calls: list[tuple[str, dict[str, object]]] = []

    def is_done(self) -> bool:
        return self._done

    async def send_message(self, content: str, **kwargs: object) -> None:
        self.calls.append((content, kwargs))


class DummyFollowup:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def send(self, content: str, **kwargs: object) -> None:
        self.calls.append((content, kwargs))


@pytest.mark.asyncio
async def test_send_ephemeral_omits_view_when_none() -> None:
    response = DummyResponse(done=False)
    interaction = SimpleNamespace(
        response=response,
        followup=DummyFollowup(),
    )

    await send_ephemeral(interaction, 'hello')

    assert response.calls == [('hello', {'ephemeral': True})]


@pytest.mark.asyncio
async def test_send_ephemeral_uses_followup_when_response_done() -> None:
    response = DummyResponse(done=True)
    followup = DummyFollowup()
    interaction = SimpleNamespace(
        response=response,
        followup=followup,
    )

    await send_ephemeral(interaction, 'hello')

    assert followup.calls == [('hello', {'ephemeral': True})]
