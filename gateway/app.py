"""FastAPI entry point for the gateway."""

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


def create_app(backend: Backend | None = None) -> FastAPI:
    app = FastAPI(title="LLM Routing Gateway")
    active_backend = backend if backend is not None else configured_backend()

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/generate")
    async def generate(request: GenerateRequest) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            started = perf_counter()
            first_text_ms = None
            route = choose_route(request.profile, request.task, request.prompt)
            yield frame("route", profile=route.profile, model=active_backend.model_for(route.profile), reason=route.reason)
            try:
                async with aclosing(active_backend.stream(request.prompt, route.profile)) as stream:
                    async for item in stream:
                        if isinstance(item, Usage):
                            yield frame(
                                "done", first_text_ms=first_text_ms,
                                total_ms=(perf_counter() - started) * 1000,
                                input_tokens=item.input_tokens, output_tokens=item.output_tokens,
                            )
                            return
                        if item:
                            if first_text_ms is None:
                                first_text_ms = (perf_counter() - started) * 1000
                            yield frame("chunk", text=item)
            except BackendError:
                pass
            yield frame("error", code="upstream_error")

        return StreamingResponse(events(), media_type="application/x-ndjson")

    return app


app = create_app()
