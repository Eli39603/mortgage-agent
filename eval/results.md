# Evaluation results

Evaluation set: R = 36 questions. Each run starts a new conversation. Interval: Wilson 95% (z = 1.96).

| Model | c/R (Wilson 95%) | normal | edge | clarify / no-answer | mean M | R·M vs N_day |
|---|---|---|---|---|---|---|
| `baidu/ernie-5.5-flash-preview:free` | 3/3 = 100% [0.44, 1.00] | 3/3 = 100% [0.44, 1.00] | — | — | 3.0 | 108 vs 50 → 2.2 days |
| `nvidia/nemotron-3.5-super-vl:free` | 6/6 = 100% [0.61, 1.00] | 6/6 = 100% [0.61, 1.00] | — | — | 3.0 | 108 vs 50 → 2.2 days |

## Failures by type

| Model | no_tool_call | wrong_tool | wrong_argument | made_up_answer | api_error |
|---|---|---|---|---|---|
| `baidu/ernie-5.5-flash-preview:free` | 0 | 0 | 0 | 0 | 0 |
| `nvidia/nemotron-3.5-super-vl:free` | 0 | 0 | 0 | 0 | 0 |

## Failed runs

