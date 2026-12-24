# LLM Routing Gateway

A FastAPI service for streaming model responses. The first milestone uses a deterministic test backend that returns two text chunks. It runs without a model or an API key.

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

Responses use newline-delimited JSON. Each `chunk` contains text. A `done` event marks successful completion.

```json
{"type": "chunk", "text": "Test "}
{"type": "chunk", "text": "response."}
{"type":"done"}
```

## Verify

```sh
python -m pytest -q
```

The streaming test opens a real local HTTP connection and waits for the first chunk before releasing the second. GitHub Actions runs the suite on Python 3.12 and 3.13.
