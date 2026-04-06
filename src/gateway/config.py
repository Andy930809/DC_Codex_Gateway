"""Configuration loading for Discord Codex Gateway."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import tomllib
from typing import Any, Mapping


DEFAULT_CONFIG_PATH = Path("config/gateway.toml")


class ConfigurationError(ValueError):
    """Raised when the gateway configuration is invalid."""


@dataclass(slots=True, frozen=True)
class WorkspaceConfig:
    """Static workspace allowlist entry."""

    alias: str
    path: Path
    description: str = ""
    enabled: bool = True


@dataclass(slots=True, frozen=True)
class DiscordSettings:
    """Discord bot connection settings."""

    token: str
    mention_only: bool = True
    allowed_guild_ids: tuple[str, ...] = ()
    application_id: str | None = None
    sync_commands: bool = False

    def require_token(self) -> str:
        if not self.token:
            raise ConfigurationError("discord.token is required for bot startup")
        return self.token


@dataclass(slots=True, frozen=True)
class CodexSettings:
    """Local codex app-server process settings."""

    bin: str = "codex"
    args: tuple[str, ...] = ("app-server",)
    experimental_api: bool = True
    client_name: str = "discord_codex_gateway"
    client_title: str | None = "Discord Codex Gateway"
    client_version: str = "0.1.0"
    opt_out_notification_methods: tuple[str, ...] = ()
    request_timeout_seconds: float = 30.0
    startup_timeout_seconds: float = 20.0

    def command(self) -> list[str]:
        return [self.bin, *self.args]


@dataclass(slots=True, frozen=True)
class DatabaseSettings:
    """Persistent storage settings."""

    path: Path = Path("runtime/gateway.db")


@dataclass(slots=True, frozen=True)
class GatewaySettings:
    """Top-level application settings."""

    discord: DiscordSettings
    codex: CodexSettings
    database: DatabaseSettings
    workspaces: dict[str, WorkspaceConfig]
    log_level: str = "INFO"

    def ensure_runtime_directories(self) -> None:
        self.database.path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        *,
        source_path: Path | None = None,
    ) -> "GatewaySettings":
        base_dir = source_path.parent if source_path else Path.cwd()
        discord_data = _mapping(data.get("discord"), "discord")
        codex_data = _mapping(data.get("codex", {}), "codex")
        database_data = _mapping(data.get("database", {}), "database")
        workspaces_data = _mapping(data.get("workspaces", {}), "workspaces")

        discord = DiscordSettings(
            token=str(discord_data.get("token", "")),
            mention_only=bool(discord_data.get("mention_only", True)),
            allowed_guild_ids=_string_tuple(discord_data.get("allowed_guild_ids", ())),
            application_id=_optional_string(discord_data.get("application_id")),
            sync_commands=bool(discord_data.get("sync_commands", False)),
        )
        codex = CodexSettings(
            bin=str(codex_data.get("bin", "codex")),
            args=_string_tuple(codex_data.get("args", ("app-server",))),
            experimental_api=bool(codex_data.get("experimental_api", True)),
            client_name=str(codex_data.get("client_name", "discord_codex_gateway")),
            client_title=_optional_string(codex_data.get("client_title", "Discord Codex Gateway")),
            client_version=str(codex_data.get("client_version", "0.1.0")),
            opt_out_notification_methods=_string_tuple(
                codex_data.get("opt_out_notification_methods", ())
            ),
            request_timeout_seconds=float(codex_data.get("request_timeout_seconds", 30.0)),
            startup_timeout_seconds=float(codex_data.get("startup_timeout_seconds", 20.0)),
        )
        database = DatabaseSettings(
            path=_resolve_path(str(database_data.get("path", "runtime/gateway.db")), base_dir)
        )
        workspaces = {
            alias: WorkspaceConfig(
                alias=alias,
                path=_resolve_path(_require_path(item, f"workspaces.{alias}.path"), base_dir),
                description=str(item.get("description", "")),
                enabled=bool(item.get("enabled", True)),
            )
            for alias, item in (
                (name, _mapping(raw, f"workspaces.{name}")) for name, raw in workspaces_data.items()
            )
        }

        return cls(
            discord=discord,
            codex=codex,
            database=database,
            workspaces=workspaces,
            log_level=str(data.get("log_level", "INFO")).upper(),
        )

    @classmethod
    def load(cls, path: Path | None = None) -> "GatewaySettings":
        config_path = path or Path(
            os.environ.get("DISCORD_CODEX_GATEWAY_CONFIG", DEFAULT_CONFIG_PATH)
        )
        payload = tomllib.loads(config_path.read_text(encoding="utf-8"))
        settings = cls.from_mapping(payload, source_path=config_path)
        settings.ensure_runtime_directories()
        return settings


def load_settings(path: Path | None = None) -> GatewaySettings:
    """Load gateway settings from disk."""

    return GatewaySettings.load(path)


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return value
    raise ConfigurationError(f"{name} must be a table")


def _string_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value)
    raise ConfigurationError("expected a string or an array of strings")


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _require_path(value: Mapping[str, Any], field_name: str) -> str:
    raw = value.get("path")
    if raw is None or str(raw).strip() == "":
        raise ConfigurationError(f"{field_name} is required")
    return str(raw)


def _resolve_path(raw_path: str, base_dir: Path) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return (base_dir / path).resolve()
