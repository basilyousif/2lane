# LLM Routing Gateway

A FastAPI service for streaming model responses. Without model configuration it uses a deterministic test backend, so the quickstart needs no model or API key.

## Run locally

Use Python 3.12 or 3.13.

```sh
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on Bash or `.\.venv\Scripts\Activate.ps1` in PowerShell. Then install the dependencies and start the server.

```sh
python -m pip install -r requirements-dev.txt
python -m uvicorn gateway.app:app
```

Check `GET /health` for process health. To stream a response, send a JSON object containing a `prompt` string of 1–4,096 characters after trimming. The API rejects unknown fields.

```sh
curl --no-buffer http://127.0.0.1:8000/v1/generate \
  --header 'Content-Type: application/json' \
  --data '{"prompt":"Hello"}'
```

The PowerShell equivalent sends JSON through standard input to preserve quoting.

```powershell
@{ prompt = 'Hello' } | ConvertTo-Json -Compress |
  curl.exe --no-buffer http://127.0.0.1:8000/v1/generate --header 'Content-Type: application/json' --data-binary '@-'
```

Responses use newline-delimited JSON. The `route` identifies the model, each `chunk` carries text, and `done` contains timing and token usage. An `error` event ends a failed stream.

```json
{"type":"route","profile":"strong","model":"test-strong","reason":"general_or_reasoning_task"}
{"type":"chunk","text":"Test "}
{"type": "chunk", "text": "response."}
{"type":"done","first_text_ms":0.1,"total_ms":0.2,"input_tokens":null,"output_tokens":null}
```

## Use local models

Start Ollama and pull `qwen2.5:0.5b` and `qwen2.5:3b`. Set `GATEWAY_OLLAMA_URL` to its address, such as `http://127.0.0.1:11434`, before starting the gateway. Override model tags with `GATEWAY_FAST_MODEL` and `GATEWAY_STRONG_MODEL` if needed.

Use `profile: "fast"` or `profile: "strong"` to pick a model. The default `auto` routes extraction and classification prompts of up to 240 characters to the fast model. Set the request’s `task` to `extract`, `classify`, `reason`, or `general`. The default task is `general`, which routes to the strong model. Each route event includes the reason. The gateway reports time to first non-empty text chunk and total time in milliseconds. The test backend reports null token counts.

## Failure behavior

Each gateway process accepts up to two active streams, with a 40-second deadline for each request. A rejected or failed stream ends with an `error` event containing `overloaded`, `timeout`, or `upstream_error`. Clients should check for a final `done` event before treating an HTTP 200 response as success.

In automatic mode, an upstream failure before the first text chunk can select the other model once. The route event reports the model that produced visible text. Explicit profiles keep the selected model. A failure after text reaches the client ends the stream without replaying the prompt.

## Verify

```sh
python -m pytest -q
```

The streaming test opens a real local HTTP connection and waits for the first chunk before releasing the second. GitHub Actions runs the suite on Python 3.12 and 3.13.
