"""Choose a model profile from request metadata and prompt length."""

from dataclasses import dataclass
from typing import Literal

from gateway.backends import Profile
from gateway.ticket_ids import single_ticket_id

Mode = Literal["auto", "fast", "strong"]
Task = Literal["extract", "classify", "ticket_id", "reason", "general"]
SHORT_PROMPT_LIMIT = 240


@dataclass(frozen=True)
class Route:
    profile: Profile
    reason: str
    expected_ticket_id: str | None = None


def choose_route(mode: Mode, task: Task, prompt: str) -> Route:
    if mode != "auto":
        return Route(mode, "explicit_profile")
    if task == "ticket_id":
        if len(prompt) > SHORT_PROMPT_LIMIT:
            return Route("strong", "prompt_exceeds_fast_limit")
        if (ticket_id := single_ticket_id(prompt)) is None:
            return Route("strong", "ticket_id_missing_or_ambiguous")
        return Route("fast", "single_ticket_id", ticket_id)
    if task not in {"extract", "classify"}:
        return Route("strong", "general_or_reasoning_task")
    if len(prompt) > SHORT_PROMPT_LIMIT:
        return Route("strong", "prompt_exceeds_fast_limit")
    return Route("fast", "short_extraction_or_classification")
