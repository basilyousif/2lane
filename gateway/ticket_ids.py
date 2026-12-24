"""Validate the fast model's answer for a single ticket ID."""

import re
from collections.abc import AsyncGenerator
from contextlib import aclosing

from gateway.backends import BackendError, Usage

TICKET_ID = re.compile(r"(?<![\w-])TK-[0-9]{3,8}(?![\w-])", re.IGNORECASE | re.ASCII)
MAX_ANSWER_CHARS = 32


class TicketValidationError(BackendError):
    """The fast model returned an unusable ticket ID."""


def single_ticket_id(prompt: str) -> str | None:
    ids = {match.group().upper() for match in TICKET_ID.finditer(prompt)}
    return next(iter(ids)) if len(ids) == 1 else None


async def checked_ticket_stream(
    source: AsyncGenerator[str | Usage, None], expected: str
) -> AsyncGenerator[str | Usage, None]:
    answer = ""
    async with aclosing(source):
        async for item in source:
            if isinstance(item, Usage):
                if answer.strip().upper() != expected:
                    raise TicketValidationError
                yield expected
                yield item
                return
            if len(answer) + len(item) > MAX_ANSWER_CHARS:
                raise TicketValidationError
            answer += item
