"""Compare the original and checked ticket-ID routes on fresh prompts."""

import argparse
import json
import random
from pathlib import Path
from statistics import median

import httpx

from benchmarks.run import p95, request

POLICIES = {
    "original": ("extract", "auto"),
    "checked": ("ticket_id", "auto"),
    "strong": ("ticket_id", "strong"),
}


def summarize(records):
    summary = {}
    for policy in POLICIES:
        group = [row for row in records if row["policy"] == policy]
        times = [row["first_text_ms"] for row in group if row["error"] is None]
        summary[policy] = {
            "requests": len(group),
            "exact_matches": sum(row["passed"] for row in group),
            "median_first_text_ms": round(median(times), 2) if times else None,
            "p95_first_text_ms": p95(times),
            "validation_fallbacks": sum(row.get("reason") == "fallback_after_ticket_validation" for row in group),
            "upstream_fallbacks": sum(row.get("reason") == "fallback_after_upstream_error" for row in group),
            "strong_responses": sum(row.get("profile") == "strong" for row in group),
            "errors": sum(row["error"] is not None for row in group),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-url", default="http://127.0.0.1:8000")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("benchmark-results.json"))
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")

    cases = json.loads(Path(__file__).with_name("ticket_cases.json").read_text(encoding="utf-8"))
    policies = tuple(POLICIES)
    shuffle = random.Random(524)
    records = []
    models = {}
    with httpx.Client(base_url=args.gateway_url, timeout=45, trust_env=False) as client:
        warmup = {"id": "warmup", "task": "general", "prompt": "Reply with ready.", "accepted": ["ready"]}
        for profile in ("fast", "strong"):
            result = request(client, warmup, profile)
            if result["error"] or result.get("output_tokens") is None:
                raise RuntimeError(f"{profile} warm-up requires a real model")
            models[profile] = result["model"]

        for round_index in range(args.rounds):
            order = list(enumerate(cases))
            shuffle.shuffle(order)
            for case_index, case in order:
                offset = (case_index + round_index) % len(policies)
                for policy in policies[offset:] + policies[:offset]:
                    task, profile = POLICIES[policy]
                    result = request(client, {**case, "task": task}, profile)
                    records.append({"round": round_index + 1, "policy": policy, **result})
            print(f"Completed round {round_index + 1}/{args.rounds}", flush=True)

    summary = summarize(records)
    result = {"cases": len(cases), "rounds": args.rounds, "models": models, "summary": summary, "records": records}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
