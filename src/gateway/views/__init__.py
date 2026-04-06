"""Discord control panel views."""

from __future__ import annotations

from typing import Any


async def send_ephemeral(interaction: Any, content: str, *, view: Any | None = None) -> None:
    kwargs = {'ephemeral': True}
    if view is not None:
        kwargs['view'] = view
    if interaction.response.is_done():
        await interaction.followup.send(content, **kwargs)
        return
    await interaction.response.send_message(content, **kwargs)
