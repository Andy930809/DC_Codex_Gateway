from pathlib import Path

from gateway.config import load_settings


def test_load_settings_from_toml(tmp_path: Path) -> None:
    config_path = tmp_path / "gateway.toml"
    config_path.write_text(
        """
[discord]
token = 'token-123'
mention_only = true
allowed_guild_ids = ['123', '456']

[codex]
bin = 'codex'
args = ['app-server']
experimental_api = true
client_name = 'discord_codex_gateway'

[database]
path = 'runtime/gateway.db'

[workspaces.codex]
path = 'D:\\Github\\codex'
description = 'codex repo'

[workspaces.sample]
path = './sample-workspace'
enabled = false
""".strip(),
        encoding="utf-8",
    )

    settings = load_settings(config_path)

    assert settings.discord.token == "token-123"
    assert settings.discord.allowed_guild_ids == ("123", "456")
    assert settings.codex.command() == ["codex", "app-server"]
    assert settings.database.path == (tmp_path / "runtime" / "gateway.db").resolve()
    assert settings.workspaces["codex"].path == Path("D:/Github/codex")
    assert settings.workspaces["sample"].path == (tmp_path / "sample-workspace").resolve()
    assert settings.workspaces["sample"].enabled is False
