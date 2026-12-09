"""Sending pipeline events (spec W2 section 3.2). Routes depend on the protocol, not on Inngest."""

from typing import Any, Protocol

import inngest


class EventSender(Protocol):
    async def send(self, name: str, data: dict[str, Any]) -> None: ...


class InngestEventSender:
    def __init__(self, client: inngest.Inngest) -> None:
        self._client = client

    async def send(self, name: str, data: dict[str, Any]) -> None:
        await self._client.send(inngest.Event(name=name, data=data))
