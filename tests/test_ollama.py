import json
from collections.abc import AsyncIterator
from contextlib import aclosing

import httpx
import pytest

from gateway.backends import BackendError, Usage
from gateway.ollama import OllamaBackend

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("profile,model", [("fast", "small"), ("strong", "large")])
async def test_streams_requested_model(profile, model):
    def respond(request):
        assert request.url.path == "/api/chat"
        assert json.loads(request.content)["model"] == model
        return httpx.Response(200, text=(
            '{"message":{"content":"hello"}}\n'
            '{"message":{"content":" world"},"done":true,"prompt_eval_count":7,"eval_count":2}\n'
        ))

    backend = OllamaBackend("http://localhost", "small", "large", transport=httpx.MockTransport(respond))
    assert [item async for item in backend.stream("Hello", profile)] == ["hello", " world", Usage(7, 2)]


@pytest.mark.parametrize("status,body", [
    (503, ""),
    (200, '{"error":"model unavailable"}\n'),
    (200, '{"message":{"content":"incomplete"}}\n'),
    (200, 'bad-json\n'),
])
async def test_bad_upstream_stream(status, body):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, text=body))
    backend = OllamaBackend("http://localhost", "small", "large", transport=transport)
    with pytest.raises(BackendError):
        async for _ in backend.stream("Hello", "fast"):
            pass


async def test_closing_the_stream_releases_upstream_response():
    class OpenStream(httpx.AsyncByteStream):
        closed = False

        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b'{"message":{"content":"hello"}}\n'
            pytest.fail("The stream should close after the first chunk")

        async def aclose(self):
            self.closed = True

    upstream = OpenStream()
    transport = httpx.MockTransport(lambda _: httpx.Response(200, stream=upstream))
    backend = OllamaBackend("http://localhost", "small", "large", transport=transport)
    async with aclosing(backend.stream("Hello", "fast")) as stream:
        assert await anext(stream) == "hello"
    assert upstream.closed
