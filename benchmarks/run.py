"""Replay labeled prompts and score the answers from a running gateway."""

import argparse
import hashlib
import json
import math
import platform
import random
import unicodedata
from collections import Counter
from pathlib import Path
from time import perf_counter

import httpx

MODES = ("strong", "fast", "auto")
CASES = Path(__file__).with_name("cases.json")
TRACE_CASES = {"extract-01", "reason-01"}


def normalize(answer):
    text = unicodedata.normalize("NFKC", answer)
    return " ".join(text.strip().strip(" .!?\t\n\r`*\"'").split()).casefold()


def matches(answer, accepted):
    return any(normalize(answer) == normalize(value) for value in accepted)


def p95(samples):
    if not samples:
        return None
    return round(sorted(samples)[math.ceil(len(samples) * 0.95) - 1], 2)


def summarize(records):
    summary = {}
    for mode in MODES:
        group = [row for row in records if row["mode"] == mode]
        counts = Counter(row.get("profile") for row in group)
        passed = sum(row["passed"] for row in group)
        summary[mode] = {
            "requests": len(group),
            "passed": passed,
            "pass_rate_percent": round(100 * passed / len(group), 2),
            "errors": sum(row["error"] is not None for row in group),
            "strong_responses": counts["strong"],
            "fallbacks": sum(row.get("reason") == "fallback_after_upstream_error" for row in group),
            "p95_first_text_ms": p95([
                row["first_text_ms"] for row in group
                if row["error"] is None and row["first_text_ms"] is not None
            ]),
        }
    return summary


def request(client, case, mode, *, record_trace=False):
    events = []
    chunks = []
    result = {
        "id": case["id"], "task": case["task"], "mode": mode, "first_text_ms": None,
        "passed": False, "error": "incomplete_stream",
    }
    started = perf_counter()
    try:
        with client.stream(
            "POST", "/v1/generate", json={"prompt": case["prompt"], "task": case["task"], "profile": mode},
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                event = json.loads(line)
                arrival_ms = round((perf_counter() - started) * 1000, 2)
                if record_trace:
                    events.append({"at_ms": arrival_ms, **event})
                if event["type"] == "route":
                    result.update(model=event["model"], profile=event["profile"], reason=event["reason"])
                elif event["type"] == "chunk":
                    if result["first_text_ms"] is None:
                        result["first_text_ms"] = arrival_ms
                    chunks.append(event["text"])
                elif event["type"] == "done":
                    result.update(error=None, output_tokens=event["output_tokens"])
                    break
                elif event["type"] == "error":
                    result["error"] = event["code"]
                    break
    except httpx.HTTPError as error:
        result["error"] = type(error).__name__
    result["answer"] = "".join(chunks)
    result["passed"] = result["error"] is None and matches(result["answer"], case["accepted"])
    if record_trace:
        result["trace"] = events
    return result


def run(args):
    dataset = CASES.read_bytes()
    cases = json.loads(dataset)
    cases = cases[:args.limit] if args.limit else cases
    if not cases or args.rounds < 1 or (args.limit is not None and args.limit < 1):
        raise ValueError("Supply a positive number of rounds and cases.")
    records = []
    rng = random.Random(args.seed)
    with httpx.Client(base_url=args.gateway_url, timeout=45, trust_env=False) as client:
        warmup = {"id": "warmup", "task": "general", "prompt": "Reply with ready.", "accepted": ["ready"]}
        models = {}
        for mode in ("fast", "strong"):
            result = request(client, warmup, mode)
            if result["error"] or result.get("output_tokens") is None:
                raise RuntimeError(f"{mode} warm-up failed or was not served by a real model: {result}")
            models[mode] = result["model"]
        for index in range(args.rounds):
            order = list(enumerate(cases))
            rng.shuffle(order)
            for case_index, case in order:
                offset = (case_index + index) % len(MODES)
                for mode in MODES[offset:] + MODES[:offset]:
                    result = request(client, case, mode, record_trace=index == 0 and case["id"] in TRACE_CASES)
                    records.append({"round": index + 1, **result})
            print(f"Completed round {index + 1}/{args.rounds}", flush=True)
    with httpx.Client(base_url=args.ollama_url, timeout=5, trust_env=False) as client:
        version = client.get("/api/version").raise_for_status().json()["version"]
        tags = client.get("/api/tags").raise_for_status().json()["models"]
    digests = {model["name"]: model["digest"] for model in tags}
    output = {
        "method": {
            "cases": len(cases), "rounds": args.rounds, "seed": args.seed,
            "dataset_sha256": hashlib.sha256(dataset).hexdigest(),
            "platform": platform.platform(), "hardware": args.hardware, "ollama": version,
            "models": {mode: {"name": name, "digest": digests[name]} for mode, name in models.items()},
            "generation": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 96},
        },
        "summary": summarize(records),
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps(output["summary"], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-url", default="http://127.0.0.1:8000")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--limit", type=int, help="Use the first N cases for a smoke run.")
    parser.add_argument("--seed", type=int, default=24601, help="Seed for shuffling cases each round.")
    parser.add_argument("--hardware", default=platform.processor(), help="Describe the compute device used.")
    parser.add_argument("--output", type=Path, default=Path("benchmark-results.json"))
    run(parser.parse_args())


if __name__ == "__main__":
    main()
