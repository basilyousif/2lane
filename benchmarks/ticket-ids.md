# Checked ticket-ID benchmark

The same 20 fresh, synthetic prompts ran twice under each policy for 120 total requests. All streams completed. The questions cover single IDs, prompts with several IDs, and prompts with no ID. See the [prompts](ticket_cases.json) and [raw results](results/ticket-id-cpu.json).

| Policy | Exact-match accuracy | Median to first text | p95 to first text | Fallbacks to strong | Total strong-model responses |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original auto | 18/40 (45%) | 341.35 ms | 399.21 ms | 0/40 | 0/40 |
| Checked ticket IDs | 33/40 (82.5%) | 498.97 ms | 1009.37 ms | 14/40 | 28/40 |
| Always strong | 31/40 (77.5%) | 316.22 ms | 598.6 ms | 0/40 | 40/40 |

The checked policy tried the fast model on 26 of 40 requests. It accepted 12 answers from the fast model and retried 14 on the strong model after validation. Another 14 went straight to the strong model because the prompt had multiple IDs or no ID. So 35% of requests fell back and 70% finished on the strong model. The checked policy matched 15 more answers than original auto. Buffering the fast response and retrying rejected answers increased time to first text. The two-answer gap between checked routing and always-strong describes this small sample.

| Prompt type | Original auto | Checked ticket IDs | Always strong |
| --- | ---: | ---: | ---: |
| single | 12/26 | 21/26 | 19/26 |
| multi | 4/10 | 8/10 | 8/10 |
| missing | 2/4 | 4/4 | 4/4 |

## Reproduce

Start the [gateway and both Ollama models](../README.md#use-local-models), then run:

```sh
python -m benchmarks.ticket_ids --rounds 2 --output benchmark-results.json
```

The local run used Ollama 0.40.25 on an AMD Ryzen 5 5600X CPU with Qwen2.5 0.5B (digest beginning `a8b0c5157701`) and Qwen2.5 3B (digest beginning `357c53fb659c`). It warmed both models, shuffled cases with seed 524, and rotated policy order. All modes used the same prompts and generation settings. Original auto sends the existing `extract` task, checked auto uses `ticket_id`, and always-strong explicitly chooses the large model. This measures client-observed time to the first visible text. Accuracy uses the same exact-match normalization as the existing [benchmark](README.md).
