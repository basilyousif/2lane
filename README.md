# 2Lane

A FastAPI gateway that routes requests between two local models and streams their responses. Without model configuration it uses a deterministic test backend, so the quickstart needs no model or API key.

**[Replay recorded requests](https://basilyousif.github.io/2lane/)** · [Benchmark report](benchmarks/README.md)

## System architecture

```mermaid
flowchart TD
    Client["Client"]
    API["FastAPI<br/>Validate request, cap active streams, apply deadline"]
    Router["2Lane routing policy<br/>Profile, task type, and prompt length"]
    Fast["Ollama fast model<br/>Qwen2.5 0.5B"]
    Strong["Ollama stronger model<br/>Qwen2.5 3B"]
    Stream["NDJSON response<br/>Route, text chunks, timing and usage"]
    Bench["Benchmark runner<br/>Replay prompts and score answers"]

    Client -->|"POST /v1/generate"| API
    API --> Router
    Router -->|"Fast lane"| Fast
    Router -->|"Stronger lane"| Strong
    Fast --> Stream
    Strong --> Stream
    Stream --> Client
    Bench <-->|"Send prompts and record results"| API
```

For example, an automatic request marked as a short extraction goes to the fast model. If that model fails before any text reaches the client, the gateway can try the stronger model once. The benchmark shows what it gains in latency and model usage and what it gives up in exact-answer pass rate.

## Run locally

Use Python 3.12 or 3.13.

```sh
git clone https://github.com/basilyousif/2lane.git
cd 2lane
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

Install [Ollama](https://docs.ollama.com/) and start it locally. If you run `ollama serve` manually, leave that terminal open. In the terminal with the Python environment:

```powershell
ollama pull qwen2.5:0.5b
ollama pull qwen2.5:3b
$env:GATEWAY_OLLAMA_URL = 'http://127.0.0.1:11434'
python -m uvicorn gateway.app:app
```

On Bash, use `export GATEWAY_OLLAMA_URL=http://127.0.0.1:11434` to set the address. Override model tags with `GATEWAY_FAST_MODEL` and `GATEWAY_STRONG_MODEL`. These instructions bind the gateway to loopback for a local demo.

Use `profile: "fast"` or `profile: "strong"` to pick a model. The default `auto` routes extraction and classification prompts of up to 240 characters to the fast model. Set the request’s `task` to `extract`, `classify`, `ticket_id`, `reason`, or `general`. The default task is `general`, which routes to the strong model. Each route event includes the reason. The gateway reports time to first non-empty text chunk and total time in milliseconds. The test backend reports null token counts.

## Checked ticket IDs

Send `{"task":"ticket_id","prompt":"Return only the ticket ID from: incident TK-483 is closed."}` with the default automatic profile. 2Lane uses the fast model for prompts of up to 240 characters that contain exactly one distinct ID of the form `TK-` followed by 3–8 digits. Repeating the same ID is allowed. Prompts with multiple IDs, no ID, or more than 240 characters go directly to the strong model.

2Lane buffers up to 32 characters of fast-model output and checks that the complete answer is the source ID, allowing lowercase letters and surrounding whitespace. A rejected answer triggers one attempt on the strong model without revealing the discarded text. The route reason is `fallback_after_ticket_validation`. The strong model handles selection when several IDs appear and generates its response normally. [Ticket-ID benchmark](benchmarks/ticket-ids.md)

## Failure behavior

Each gateway process accepts up to two active streams, with a 40-second deadline for each request. A rejected or failed stream ends with an `error` event containing `overloaded`, `timeout`, or `upstream_error`. Clients should check for a final `done` event before treating an HTTP 200 response as success.

In automatic mode, an upstream failure before the first text chunk can select the other model once. Ticket-ID requests already sent directly to the strong model stay on that model. The route event reports the model that produced visible text. Explicit profiles keep the selected model. A failure after text reaches the client ends the stream without replaying the prompt.

Try `{"prompt":"Return only the ticket ID: TK-483.","task":"extract"}` for the fast route or `{"prompt":"Return only the total: 80 dollars with 25% off, then 10% tax.","task":"reason"}` for the strong route. The recorded replay includes a request from each of those task types.

## Verify

```sh
python -m pytest -q
```

The streaming test opens a real local HTTP connection and waits for the first chunk before releasing the second. GitHub Actions runs the suite on Python 3.12 and 3.13.
