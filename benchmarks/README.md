# Routing benchmark

Replay the same 32 synthetic prompts in automatic, always-strong, and always-fast modes. There are three rounds and 96 requests per mode. All 288 streams completed. The [raw results](results/cpu-qwen25.json) include every answer, model choice, measurement, and grading outcome.

## Results

| Mode | Exact-answer pass rate | p95 time to first visible text | Strong-model responses |
| --- | ---: | ---: | ---: |
| Automatic | 33/96 (34.38%) | 593.26 ms | 48/96 |
| Always strong | 54/96 (56.25%) | 630.58 ms | 96/96 |
| Always fast | 18/96 (18.75%) | 444.95 ms | 0/96 |

| Task | Automatic | Always strong | Always fast |
| --- | ---: | ---: | ---: |
| extract | 6/24 | 21/24 | 6/24 |
| classify | 6/24 | 12/24 | 6/24 |
| reason | 9/36 | 9/36 | 6/36 |
| general | 12/12 | 12/12 | 0/12 |

Automatic routing used the stronger model on half the requests and lowered p95 time to first text from 630.58 ms to 593.26 ms. It also produced 21 fewer exact matches, a decrease of 21.9 percentage points. This policy trades answer quality for fewer calls to the stronger model. For this workload, use the explicit strong profile when exact answers matter most.

## Reproduce

Use the two local models in the [quickstart](../README.md#use-local-models), start the gateway, then run:

```sh
python -m benchmarks.run --rounds 3 --hardware "describe your host" --output benchmark-results.json
```

For a smoke run, use `--rounds 1 --limit 2`. The published run used Ollama 0.40.25 on AMD Ryzen 5 5600X 6-Core Processor (CPU only), with `qwen2.5:0.5b` and `qwen2.5:3b`. Model and dataset digests are in the raw results. Both models received one warm-up request. Each round shuffled the same cases with seed 24601 and rotated mode order. Requests ran sequentially with the same generation settings. This includes warm model and runtime cache effects and excludes cold starts and concurrent load.

Answers are compared with the fixed list of accepted strings after normalizing case, whitespace, and surrounding punctuation or formatting. Extra explanation can fail exact match. The p95 is the nearest-rank percentile for completed streams measured at the HTTP client. Request errors count as failed answers. The results describe this dataset and hardware.
