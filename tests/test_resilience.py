import asyncio
import json

import httpx
import pytest

from gateway.app import create_app
from gateway.backends import BackendError, TestBackend, Usage

pytestmark = pytest.mark.anyio


def gateway_client(backend, **options):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(backend, **options)),
        base_url="http://testserver",
    )


async def invoke(client, **fields):
    response = await client.post("/v1/generate", json={"prompt": "find the ID", "task": "extract", **fields})
    assert response.status_code == 200
    return [json.loads(line) for line in response.iter_lines()]


class BrokenBackend(TestBackend):
    def __init__(self, *, partial=False, fail_both=False):
        self.partial = partial
        self.fail_both = fail_both
        self.calls = []

    async def stream(self, prompt, profile):
        self.calls.append(profile)
        if profile == "fast" or self.fail_both:
            if self.partial:
                yield "partial answer"
            raise BackendError("internal detail")
        yield "replacement answer"
        yield Usage(3, 2)


async def test_auto_falls_back_once_before_first_text():
    backend = BrokenBackend()
    async with gateway_client(backend) as client:
        attempt = await invoke(client)
    assert backend.calls == ["fast", "strong"]
    assert attempt[0] == {
        "type": "route", "profile": "strong", "model": "test-strong",
        "reason": "fallback_after_upstream_error",
    }
    assert attempt[1] == {"type": "chunk", "text": "replacement answer"}
    assert attempt[2]["type"] == "done"


async def test_no_fallback_after_visible_text():
    backend = BrokenBackend(partial=True)
    async with gateway_client(backend) as client:
        attempt = await invoke(client)
    assert backend.calls == ["fast"]
    assert attempt[1:] == [
        {"type": "chunk", "text": "partial answer"},
        {"type": "error", "code": "upstream_error"},
    ]


@pytest.mark.parametrize("profile,expected", [("auto", ["fast", "strong"]), ("fast", ["fast"])])
async def test_failure_attempt_limit(profile, expected):
    backend = BrokenBackend(fail_both=True)
    async with gateway_client(backend) as client:
        assert await invoke(client, profile=profile) == [{"type": "error", "code": "upstream_error"}]
    assert backend.calls == expected


async def test_deadline_terminates_the_stream_and_releases_the_slot():
    class SlowBackend(TestBackend):
        closed = False

        async def stream(self, prompt, profile):
            if prompt == "wait":
                try:
                    await asyncio.Event().wait()
                finally:
                    self.closed = True
            yield "ready"
            yield Usage()

    backend = SlowBackend()
    async with gateway_client(backend, request_timeout=0.05, max_active=1) as client:
        assert await invoke(client, prompt="wait") == [{"type": "error", "code": "timeout"}]
        assert backend.closed
        assert (await invoke(client))[-1]["type"] == "done"


async def test_overload_rejects_new_requests_then_recovers():
    started = asyncio.Event()
    release = asyncio.Event()

    class BlockingBackend(TestBackend):
        async def stream(self, prompt, profile):
            if prompt == "hold":
                started.set()
                await release.wait()
            yield "ready"
            yield Usage()

    async with gateway_client(BlockingBackend(), max_active=1) as client:
        active = asyncio.create_task(invoke(client, prompt="hold"))
        try:
            await asyncio.wait_for(started.wait(), timeout=2)
            assert await invoke(client) == [{"type": "error", "code": "overloaded"}]
        finally:
            release.set()
            assert (await asyncio.wait_for(active, timeout=2))[-1]["type"] == "done"
        assert (await invoke(client))[-1]["type"] == "done"


async def test_cancelled_request_releases_the_slot():
    started = asyncio.Event()
    closed = asyncio.Event()

    class BlockingBackend(TestBackend):
        async def stream(self, prompt, profile):
            if prompt == "hold":
                try:
                    started.set()
                    await asyncio.Event().wait()
                finally:
                    closed.set()
            yield "ready"
            yield Usage()

    async with gateway_client(BlockingBackend(), max_active=1) as client:
        active = asyncio.create_task(invoke(client, prompt="hold"))
        try:
            await asyncio.wait_for(started.wait(), timeout=2)
        finally:
            active.cancel()
            with pytest.raises(asyncio.CancelledError):
                await active
        assert closed.is_set()
        assert (await invoke(client))[-1]["type"] == "done"
