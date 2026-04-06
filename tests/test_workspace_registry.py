import pytest

from gateway.workspace_registry import WorkspaceRegistry, WorkspaceRegistryError


class DummyWorkspace:
    def __init__(self, alias: str, path: str, description: str = "", enabled: bool = True) -> None:
        self.alias = alias
        self.path = path
        self.description = description
        self.enabled = enabled


def test_from_configs_normalizes_objects() -> None:
    registry = WorkspaceRegistry.from_configs(
        [
            DummyWorkspace("codex", "D:/Github/codex", "codex repo"),
            {"alias": "bot", "path": "D:/Github/FuanBOT", "enabled": False},
        ]
    )

    assert registry.get("codex") is not None
    assert registry.get("bot") is not None
    assert [item.alias for item in registry.list_enabled()] == ["codex"]


def test_duplicate_alias_raises() -> None:
    with pytest.raises(WorkspaceRegistryError):
        WorkspaceRegistry.from_configs(
            [
                DummyWorkspace("codex", "D:/Github/codex"),
                {"alias": "codex", "path": "D:/Github/other"},
            ]
        )


def test_to_select_options_marks_default() -> None:
    registry = WorkspaceRegistry.from_configs(
        [DummyWorkspace("codex", "D:/Github/codex", "codex repo")]
    )

    options = registry.to_select_options(selected_alias="codex")

    assert options == [
        {
            "label": "codex",
            "value": "codex",
            "description": "codex repo",
            "default": True,
        }
    ]
