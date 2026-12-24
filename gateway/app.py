"""FastAPI entry point for the gateway."""

import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from gateway.backends import Backend, TestBackend


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: Annotated[
        str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=4096)
    ]


def create_app(backend: Backend | None = None) -> FastAPI:
    app = FastAPI(title="LLM Routing Gateway")
    active_backend = backend if backend is not None else TestBackend()

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/generate")
    async def generate(request: GenerateRequest) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            async for text in active_backend.stream(request.prompt):
                yield json.dumps({"type": "chunk", "text": text}) + "\n"
            yield '{"type":"done"}\n'

        return StreamingResponse(events(), media_type="application/x-ndjson")

    return app


app = create_app()
