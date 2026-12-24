import asyncio
import json
import socket
from collections.abc import AsyncIterator

import httpx
import pytest
import uvicorn

from gateway.app import create_app
from gateway.backends import TestBackend, Usage


pytestmark = pytest.mark.anyio


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=create_app(TestBackend()))
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {"prompt": ""},
        {"prompt": " \n\t"},
        {"prompt": None},
        {"prompt": 123},
        {"prompt": ["hello"]},
        {"prompt": "a" * 4097},
        {"prompt": "hello", "model": "unknown"},
        {"prompt": "hello", "profile": "missing"},
        {"prompt": "hello", "task": "unknown"},
    ],
)
async def test_invalid_requests_are_rejected(client, body):
    response = await client.post("/v1/generate", json=body)
    assert response.status_code == 422


async def test_malformed_json_is_rejected(client):
    response = await client.post(
        "/v1/generate", content='{"prompt":', headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


async def test_test_backend_response(client):
    response = await client.post("/v1/generate", json={"prompt": "hello"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/x-ndjson"
    events = [json.loads(line) for line in response.iter_lines()]
    assert events[:-1] == [
        {"type": "route", "profile": "strong", "model": "test-strong", "reason": "general_or_reasoning_task"},
        {"type": "chunk", "text": "Test "},
        {"type": "chunk", "text": "response."},
    ]
    assert events[-1]["type"] == "done"
    assert 0 <= events[-1]["first_text_ms"] <= events[-1]["total_ms"]
    assert events[-1]["output_tokens"] is None


async def test_prompt_at_the_limit_is_accepted(client):
    response = await client.post("/v1/generate", json={"prompt": "a" * 4096})
    assert response.status_code == 200


async def test_first_chunk_arrives_before_backend_finishes():
    allow_second_chunk = asyncio.Event()

    class GatedBackend(TestBackend):
        async def stream(self, prompt: str, profile: str) -> AsyncIterator[str | Usage]:
            yield prompt
            await allow_second_chunk.wait()
            yield "second"
            yield Usage()

    app = create_app(GatedBackend())
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if task.done():
                        await task
                        pytest.fail("Uvicorn stopped before startup")
                    await asyncio.sleep(0.01)

                async with httpx.AsyncClient(trust_env=False) as client:
                    async with client.stream(
                        "POST",
                        f"http://127.0.0.1:{port}/v1/generate",
                        json={"prompt": "  first  "},
                    ) as response:
                        response.raise_for_status()
                        lines = response.aiter_lines()
                        assert json.loads(await anext(lines))["type"] == "route"
                        assert json.loads(await anext(lines)) == {"type": "chunk", "text": "first"}
                        allow_second_chunk.set()
                        assert json.loads(await anext(lines)) == {"type": "chunk", "text": "second"}
                        assert json.loads(await anext(lines))["type"] == "done"
        finally:
            allow_second_chunk.set()
            server.should_exit = True
            await asyncio.wait_for(task, timeout=5)

async def test_auto_route_uses_caller_task(client):
    response = await client.post("/v1/generate", json={"prompt": "Find the ID", "task": "extract"})
    assert json.loads(next(response.iter_lines())) == {
        "type": "route", "profile": "fast", "model": "test-fast", "reason": "short_extraction_or_classification",
    }
