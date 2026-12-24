# Held-out routing workload

`cases.json` fixes a small, synthetic English workload before running inference. It covers structured extraction, classification, arithmetic, and short reasoning. Each case has an ID, caller-supplied task type, prompt, and accepted answer strings. It is an evaluation of these tasks on this dataset.

The routing tests use separate synthetic inputs. Keep these cases fixed when comparing the automatic policy against always-fast and always-strong.
