"""Workspace allowlist registry."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping


class WorkspaceRegistryError(ValueError):
    """Raised when workspace config is invalid."""


@dataclass(slots=True, frozen=True)
class WorkspaceDefinition:
    """Normalized workspace definition."""

    alias: str
    path: Path
    description: str = ""
    enabled: bool = True


class WorkspaceRegistry:
    """In-memory workspace lookup table."""

    def __init__(self, items: dict[str, WorkspaceDefinition]) -> None:
        self._items = items

    @classmethod
    def from_configs(cls, configs: Iterable[Any]) -> "WorkspaceRegistry":
        items: dict[str, WorkspaceDefinition] = {}
        for config in configs:
            definition = _normalize_workspace(config)
            if definition.alias in items:
                raise WorkspaceRegistryError(f"duplicate workspace alias: {definition.alias}")
            items[definition.alias] = definition
        return cls(items)

    def get(self, alias: str | None) -> WorkspaceDefinition | None:
        if alias is None:
            return None
        return self._items.get(alias)

    def require(self, alias: str) -> WorkspaceDefinition:
        item = self.get(alias)
        if item is None:
            raise WorkspaceRegistryError(f"unknown workspace alias: {alias}")
        return item

    def list_enabled(self) -> list[WorkspaceDefinition]:
        return [item for item in self._items.values() if item.enabled]

    def list_all(self) -> list[WorkspaceDefinition]:
        return list(self._items.values())

    def to_select_options(self, selected_alias: str | None = None) -> list[dict[str, Any]]:
        options: list[dict[str, Any]] = []
        for item in self.list_enabled():
            options.append(
                {
                    "label": item.alias,
                    "value": item.alias,
                    "description": item.description or str(item.path),
                    "default": item.alias == selected_alias,
                }
            )
        return options


def _normalize_workspace(value: Any) -> WorkspaceDefinition:
    if isinstance(value, WorkspaceDefinition):
        return value
    if isinstance(value, Mapping):
        alias = str(value.get("alias", "")).strip()
        path = str(value.get("path", "")).strip()
        description = str(value.get("description", ""))
        enabled = bool(value.get("enabled", True))
    else:
        alias = str(getattr(value, "alias", "")).strip()
        path = str(getattr(value, "path", "")).strip()
        description = str(getattr(value, "description", ""))
        enabled = bool(getattr(value, "enabled", True))

    if not alias:
        raise WorkspaceRegistryError("workspace alias is required")
    if not path:
        raise WorkspaceRegistryError(f"workspace path is required: {alias}")

    return WorkspaceDefinition(
        alias=alias,
        path=Path(path),
        description=description,
        enabled=enabled,
    )
