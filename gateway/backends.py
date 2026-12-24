"""The streaming interface and a deterministic backend for development."""

from collections.abc import AsyncIterator
from typing import Protocol


class Backend(Protocol):
    def stream(self, prompt: str) -> AsyncIterator[str]:
        """Yield text chunks for a prompt."""


class TestBackend:
    """Provide a fixed two-chunk response without running a model."""

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        yield "Test "
        yield "response."
