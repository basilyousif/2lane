import json

import httpx
import pytest

from gateway.app import create_app
from gateway.backends import BackendError, TestBackend, Usage

pytestmark = pytest.mark.anyio


class TicketBackend(TestBackend):
    def __init__(self, fast_chunks):
        self.fast_chunks = fast_chunks
        self.calls = []
        self.closed = []

    async def stream(self, prompt, profile):
        self.calls.append(profile)
        try:
            for chunk in self.fast_chunks if profile == "fast" else ["larger model result"]:
                if isinstance(chunk, Exception):
                    raise chunk
                yield chunk
            yield Usage(10, 3)
        finally:
            self.closed.append(profile)


async def run_request(backend, prompt="Return the ticket ID. Mira closed TK-651.", **options):
    data = {"prompt": prompt, "task": "ticket_id", **options}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(backend)), base_url="http://testserver"
    ) as client:
        response = await client.post("/v1/generate", json=data)
    assert response.status_code == 200
    return [json.loads(line) for line in response.iter_lines()]


async def test_valid_split_id_stays_on_fast_lane():
    backend = TicketBackend([" tk-", "651 "])
    result = await run_request(backend, "TK-651 closed. Return the ticket ID TK-651 alone.")
    assert backend.calls == backend.closed == ["fast"]
    assert result[0]["reason"] == "single_ticket_id"
    assert result[1] == {"type": "chunk", "text": "TK-651"}
    assert result[2]["type"] == "done"


@pytest.mark.parametrize("answer", [
    ["TK-652"], ["Ticket: TK-651"], [], ["TK-651", "a" * 30],
])
async def test_invalid_fast_answer_falls_back_without_leaking_text(answer):
    backend = TicketBackend(answer)
    result = await run_request(backend)
    assert backend.calls == backend.closed == ["fast", "strong"]
    assert result[0] == {
        "type": "route", "profile": "strong", "model": "test-strong",
        "reason": "fallback_after_ticket_validation",
    }
    assert result[1] == {"type": "chunk", "text": "larger model result"}
    assert result[2]["type"] == "done"


@pytest.mark.parametrize("prompt", [
    "TK-651 replaced TK-698. Return the new ID.",
    "There is no ticket ID here. Return NONE.",
    "The string XTK-651 is a label, return NONE.",
    "The reference TK-651-OLD is a label, return NONE.",
    "The ticket is TK-651. " + "x" * 241,
])
async def test_uncheckable_prompts_start_on_strong_lane(prompt):
    backend = TicketBackend(["TK-651"])
    result = await run_request(backend, prompt)
    assert backend.calls == ["strong"]
    assert result[0]["profile"] == "strong"


async def test_upstream_failure_during_validation_can_use_strong_model():
    backend = TicketBackend(["TK-", BackendError()])
    result = await run_request(backend)
    assert backend.calls == ["fast", "strong"]
    assert result[0]["reason"] == "fallback_after_upstream_error"
    assert result[1]["text"] == "larger model result"


async def test_explicit_fast_and_existing_generic_extraction_keep_their_behavior():
    for options in [{"profile": "fast"}, {"task": "extract"}]:
        backend = TicketBackend(["Ticket: TK-651"])
        result = await run_request(backend, **options)
        assert backend.calls == ["fast"]
        assert result[1]["text"] == "Ticket: TK-651"


async def test_ambiguous_id_upstream_failure_does_not_use_fast_lane():
    class OfflineBackend(TicketBackend):
        async def stream(self, prompt, profile):
            self.calls.append(profile)
            if profile == "strong":
                raise BackendError("offline")
            yield "unused"
            yield Usage()

    backend = OfflineBackend([])
    result = await run_request(backend, "TK-651 replaced TK-698. Return the new ID.")
    assert backend.calls == ["strong"]
    assert result == [{"type": "error", "code": "upstream_error"}]
