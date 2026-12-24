"""FastAPI entry point for the gateway."""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import aclosing
from time import perf_counter
from typing import Annotated

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from gateway.backends import Backend, BackendError, TestBackend, Usage
from gateway.ollama import OllamaBackend
from gateway.routing import Mode, Task, choose_route
from gateway.ticket_ids import TicketValidationError, checked_ticket_stream


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: Annotated[
        str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=4096)
    ]
    profile: Mode = "auto"
    task: Task = "general"


def configured_backend() -> Backend:
    if not (url := os.getenv("GATEWAY_OLLAMA_URL")):
        return TestBackend()
    return OllamaBackend(
        url,
        os.getenv("GATEWAY_FAST_MODEL", "qwen2.5:0.5b"),
        os.getenv("GATEWAY_STRONG_MODEL", "qwen2.5:3b"),
    )


def frame(kind: str, **fields: object) -> str:
    return json.dumps({"type": kind, **fields}) + "\n"


def create_app(
    backend: Backend | None = None, *, request_timeout: float = 40, max_active: int = 2
) -> FastAPI:
    app = FastAPI(title="2Lane")
    active_backend = backend if backend is not None else configured_backend()
    active_requests = 0

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/generate")
    async def generate(request: GenerateRequest) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            nonlocal active_requests
            if active_requests >= max_active:
                yield frame("error", code="overloaded")
                return

            active_requests += 1
            try:
                started = perf_counter()
                deadline = started + request_timeout
                route = choose_route(request.profile, request.task, request.prompt)
                profile = route.profile
                reason = route.reason
                can_retry = request.profile == "auto" and (request.task != "ticket_id" or profile == "fast")
                attempts = 2 if can_retry else 1
                first_text_ms = None

                for attempt in range(attempts):
                    try:
                        source = active_backend.stream(request.prompt, profile)
                        if profile == "fast" and route.expected_ticket_id is not None:
                            source = checked_ticket_stream(source, route.expected_ticket_id)
                        async with aclosing(source) as stream:
                            while True:
                                remaining = deadline - perf_counter()
                                if remaining <= 0:
                                    raise TimeoutError
                                async with asyncio.timeout(remaining):
                                    item = await anext(stream)
                                if isinstance(item, Usage):
                                    if first_text_ms is None:
                                        raise BackendError("Model returned no text.")
                                    yield frame(
                                        "done", first_text_ms=first_text_ms,
                                        total_ms=(perf_counter() - started) * 1000,
                                        input_tokens=item.input_tokens, output_tokens=item.output_tokens,
                                    )
                                    return
                                if not item:
                                    continue
                                if first_text_ms is None:
                                    first_text_ms = (perf_counter() - started) * 1000
                                    yield frame("route", profile=profile, model=active_backend.model_for(profile), reason=reason)
                                yield frame("chunk", text=item)
                    except TimeoutError:
                        yield frame("error", code="timeout")
                        return
                    except (BackendError, StopAsyncIteration) as error:
                        if first_text_ms is not None or attempt + 1 == attempts:
                            yield frame("error", code="upstream_error")
                            return
                        profile = "strong" if profile == "fast" else "fast"
                        reason = (
                            "fallback_after_ticket_validation" if isinstance(error, TicketValidationError)
                            else "fallback_after_upstream_error"
                        )
            finally:
                active_requests -= 1

        return StreamingResponse(events(), media_type="application/x-ndjson")

    return app


app = create_app()
