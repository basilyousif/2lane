"""Interfaces for model selection, streamed text, and final usage."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal, Protocol

Profile = Literal["fast", "strong"]


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None


class BackendError(Exception):
    """A model backend failed to complete a request."""


class Backend(Protocol):
    def model_for(self, profile: Profile) -> str: ...

    def stream(self, prompt: str, profile: Profile) -> AsyncGenerator[str | Usage, None]: ...


class TestBackend:
    """Provide a fixed response without running a model."""

    def model_for(self, profile: Profile) -> str:
        return f"test-{profile}"

    async def stream(self, prompt: str, profile: Profile) -> AsyncGenerator[str | Usage, None]:
        yield "Test "
        yield "response."
        yield Usage()
