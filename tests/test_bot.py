from unittest.mock import AsyncMock, MagicMock

import pytest

from gateway.bot import ControlPanelCog, GatewayBot
from gateway.config import DiscordSettings


class DummyPanelService:
    def __init__(self) -> None:
        self.restore_panels_calls: list[object] = []

    async def restore_panels(self, _bot: object) -> None:
        self.restore_panels_calls.append(_bot)

    async def build_panel_response(self, _channel_id: int) -> tuple[str, object]:
        return 'panel', object()


class DummyMentionRouter:
    def __init__(self) -> None:
        self.calls: list[tuple[object, object]] = []

    async def handle_message(self, message: object, bot_user: object) -> bool:
        self.calls.append((message, bot_user))
        return True


@pytest.mark.asyncio
async def test_setup_hook_copies_global_commands_before_guild_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    panel_service = DummyPanelService()
    bot = GatewayBot(
        DiscordSettings(
            token='',
            sync_commands=True,
            allowed_guild_ids=('123', '456'),
        ),
        panel_service,
        DummyMentionRouter(),
    )
    add_cog_mock = AsyncMock()
    copy_global_to_mock = MagicMock()
    sync_mock = AsyncMock(return_value=[object()])

    monkeypatch.setattr(bot, 'add_cog', add_cog_mock)
    monkeypatch.setattr(bot.tree, 'copy_global_to', copy_global_to_mock)
    monkeypatch.setattr(bot.tree, 'sync', sync_mock)

    await bot.setup_hook()

    assert add_cog_mock.await_count == 1
    assert copy_global_to_mock.call_count == 2
    assert sync_mock.await_count == 2
    copy_targets = [call.kwargs['guild'].id for call in copy_global_to_mock.call_args_list]
    sync_targets = [call.kwargs['guild'].id for call in sync_mock.await_args_list]
    assert copy_targets == [123, 456]
    assert sync_targets == [123, 456]

    await bot.close()


@pytest.mark.asyncio
async def test_setup_hook_syncs_global_commands_when_no_guild_allowlist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    panel_service = DummyPanelService()
    bot = GatewayBot(
        DiscordSettings(
            token='',
            sync_commands=True,
            allowed_guild_ids=(),
        ),
        panel_service,
        DummyMentionRouter(),
    )
    add_cog_mock = AsyncMock()
    copy_global_to_mock = MagicMock()
    sync_mock = AsyncMock(return_value=[object()])

    monkeypatch.setattr(bot, 'add_cog', add_cog_mock)
    monkeypatch.setattr(bot.tree, 'copy_global_to', copy_global_to_mock)
    monkeypatch.setattr(bot.tree, 'sync', sync_mock)

    await bot.setup_hook()

    assert add_cog_mock.await_count == 1
    copy_global_to_mock.assert_not_called()
    sync_mock.assert_awaited_once_with()

    await bot.close()


@pytest.mark.asyncio
async def test_panel_command_returns_ephemeral_panel(monkeypatch: pytest.MonkeyPatch) -> None:
    panel_service = DummyPanelService()
    build_panel_response_mock = AsyncMock(return_value=('panel', object()))
    monkeypatch.setattr(panel_service, 'build_panel_response', build_panel_response_mock)
    mention_router = DummyMentionRouter()
    bot = GatewayBot(
        DiscordSettings(
            token='',
            sync_commands=False,
            allowed_guild_ids=('123',),
        ),
        panel_service,
        mention_router,
    )
    cog = ControlPanelCog(bot)
    response = AsyncMock()
    interaction = MagicMock()
    interaction.guild_id = 123
    interaction.channel = MagicMock()
    interaction.channel.id = 456
    interaction.response = response

    await cog.panel.callback(cog, interaction)

    build_panel_response_mock.assert_awaited_once_with(456)
    response.send_message.assert_awaited_once()
    args, kwargs = response.send_message.await_args
    assert args == ('panel',)
    assert kwargs['ephemeral'] is True
    await bot.close()


@pytest.mark.asyncio
async def test_on_ready_restores_panels_once() -> None:
    panel_service = DummyPanelService()
    bot = GatewayBot(
        DiscordSettings(
            token='',
            sync_commands=False,
            allowed_guild_ids=(),
        ),
        panel_service,
        DummyMentionRouter(),
    )
    bot._connection.user = MagicMock()

    await bot.on_ready()
    await bot.on_ready()

    assert len(panel_service.restore_panels_calls) == 1
    await bot.close()


@pytest.mark.asyncio
async def test_on_message_routes_allowed_messages_to_mention_router(monkeypatch: pytest.MonkeyPatch) -> None:
    mention_router = DummyMentionRouter()
    bot = GatewayBot(
        DiscordSettings(
            token='',
            sync_commands=False,
            allowed_guild_ids=('123',),
        ),
        DummyPanelService(),
        mention_router,
    )
    process_commands_mock = AsyncMock()
    monkeypatch.setattr(bot, 'process_commands', process_commands_mock)
    message = MagicMock()
    message.author.bot = False
    message.guild.id = 123
    bot._connection.user = MagicMock(id=999)

    await bot.on_message(message)

    assert mention_router.calls == [(message, bot.user)]
    process_commands_mock.assert_awaited_once_with(message)
    await bot.close()
