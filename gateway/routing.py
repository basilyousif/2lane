"""Choose a model profile from request metadata and prompt length."""

from dataclasses import dataclass
from typing import Literal

from gateway.backends import Profile

Mode = Literal["auto", "fast", "strong"]
Task = Literal["extract", "classify", "reason", "general"]
SHORT_PROMPT_LIMIT = 240


@dataclass(frozen=True)
class Route:
    profile: Profile
    reason: str


def choose_route(mode: Mode, task: Task, prompt: str) -> Route:
    if mode != "auto":
        return Route(mode, "explicit_profile")
    if task not in {"extract", "classify"}:
        return Route("strong", "general_or_reasoning_task")
    if len(prompt) > SHORT_PROMPT_LIMIT:
        return Route("strong", "prompt_exceeds_fast_limit")
    return Route("fast", "short_extraction_or_classification")
