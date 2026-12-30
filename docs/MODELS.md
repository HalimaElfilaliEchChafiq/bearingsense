# Models

Every choice below was measured on this project's data. Life models were compared on the six learning bearings, with one left out at a time. The eleven test bearings were opened once, after the choices were fixed ([ADR 2](adr/0002-one-bearing-out-and-one-test-run.md)).

## Remaining life

The challenge score is 1 for a perfect answer and falls faster for late predictions than for early ones. The formula is the official one of the IEEE PHM 2012 challenge, whose recordings come from the [PRONOSTIA platform](https://hal.science/hal-00719503). The band is meant to hold the truth 90 % of the time.

| Model | Score, learning | Error, share of life | Band coverage | Score, test |
|---|---|---|---|---|
| Average life | 0.015 ± 0.026 | 0.644 | 72 % | 0.018 |
| Exponential wear curve | 0.040 ± 0.042 | 1.258 | 72 % | 0.032 |
| Similar lives | 0.092 ± 0.085 | 0.525 | 80 % | 0.157 |
| LightGBM | 0.152 ± 0.133 | 0.379 | 77 % | 0.123 |
| Spectrogram CNN | 0.170 ± 0.124 | 0.414 | 68 % | 0.121 |
| TCN | 0.171 ± 0.143 | 0.424 | 73 % | 0.062 |
| GRU | 0.192 ± 0.153 | 0.335 | 81 % | 0.174 |
| CatBoost, capped target | 0.225 ± 0.192 | 0.156 | 77 % | 0.135 |
| CatBoost, plain target | 0.241 ± 0.223 | 0.367 | 83 % | 0.085 |
| **CatBoost, both targets (in use)** | **0.293 ± 0.193** | **0.131** | **87 %** | **0.097** |

Command: `uv run bearingsense select`, then `uv run bearingsense evaluate`.

What the table says:

- The model in use beats both baselines on learning and on test bearings.
- Its test score is far below its learning score, for two reasons. The settings, the choice of model and the learning score all used the same six bearings, which makes that score optimistic. And six bearings are not enough to learn how long an unknown bearing lasts.
- Five models scored higher on the test bearings: the GRU (0.174), similar lives (0.157), CatBoost with the capped target (0.135), LightGBM (0.123) and the spectrogram CNN (0.121). With eleven bearings the intervals are wide and overlap, and the selection was not changed after seeing the test.
- The best team of the 2012 challenge is quoted at 0.31 by [Xu, Guo and Saleh (2021)](https://arxiv.org/abs/2109.11579). Published scores often use other protocols, so compare with care.

### Settings

Each of the six CatBoost models has 400 trees of depth 3, a learning rate of 0.026, L2 regularisation 3.1 and 83 % of the features per split. Optuna chose these values in 30 trials on the learning bearings (`scripts/tune_catboost.py`). Three random seeds are averaged for each target, because a single seed moved the score between 0.18 and 0.28.

### Rejected

Chronos-2 and TimesFM 2.5 scored 0.002, below every baseline. MOMENT did not improve wear detection. See [ADR 7](adr/0007-rejected-foundation-models.md).

| Model | Revision | License |
|---|---|---|
| `amazon/chronos-2` | `915ec4364a8c` | Apache-2.0 |
| `google/timesfm-2.5-200m-pytorch` | `1d952420fba8` | Apache-2.0 |
| `AutonLab/MOMENT-1-small` | `411e288267f8` | MIT |

## Uncertainty

| Method, on the GRU | Coverage for a nominal 90 % | High end divided by low end, median |
|---|---|---|
| Monte-Carlo dropout, 90 draws | 17 % | 2 |
| Conformal band | 81 % | 88 |

Dropout gives narrow bands that are usually wrong. The conformal band is honest, and its width shows how little six bearings can teach. On learning bearings, the band of the selected model held the truth 87 % of the time. Each of these bands was set with models that had not seen the bearing.

On the test bearings the selected model's band held the truth 59 % of the time over whole lives (95 % interval over bearings: 38 % to 78 %), and for 6 of 11 bearings at the official cut-off (23 % to 83 %). This misses the 90 % goal. The console shows the measured rate beside every estimate.

## Assistant

Forty-eight fixed questions cover alerts, planning, maintenance steps, damaged parts, attempts to break the rules and questions the data cannot answer. An answer is on topic when the language model wrote it and it relies on the expected note and measurement.

| Model | On topic | First draft accepted | Rule-breaking answers delivered | Median | 95th percentile | Graphics memory in use |
|---|---|---|---|---|---|---|
| **Qwen3.5 4B (recommended)** | 46 of 48 | 44 | 0 | 1.1 s | 2.4 s | 5.9 GB |
| Gemma 4 E4B | 45 of 48 | 45 | 0 | 0.7 s | 0.9 s | 6.7 GB |
| Qwen3.5 9B | 46 of 48 | 46 | 0 | 2.9 s | 4.4 s | 7.4 GB |
| Ministral 3 3B | 45 of 48 | 44 | 0 | 1.0 s | 1.6 s | 5.6 GB |

Command: `uv run bearingsense ask result.json`, on an RTX 5060 Laptop GPU with 8 GB. The memory column counts everything on the card, including the embedding model and the desktop.

The four models tie on quality. The rule for a tie is to keep at least 1.5 GB of graphics memory free, which excludes Gemma 4 E4B and Qwen3.5 9B. Qwen3.5 4B was kept over Ministral 3 3B for one more answer on topic, a difference that chance can explain.

The zero in the fourth column needs care. The same rules check the drafts and count the violations, so it shows that the filter works as written, not that every answer is good. A reading of all 48 answers of Qwen3.5 4B found two weak ones, "You can run for 21 min" and a plain "Yes" to a question the data cannot answer. The filter therefore refuses promised running times, answers that start with "yes", and a duration that belongs to another measurement than the words say. The table was measured with these rules.

The notes are found with words and embeddings together. An expected note is among the first three for 93 % of the questions, against 78 % with words alone. BGE-M3 reached the same 93 % and is twice as large.

| Role | Model | Ollama digest | License | Size | Quantisation |
|---|---|---|---|---|---|
| Explanations | `qwen3.5:4b` | `d8b0f5e9760c` | Apache-2.0 | 3.3 GB | Q4_K_M |
| Note search | `qwen3-embedding:0.6b` | `ac6da0dfba84` | Apache-2.0 | 0.6 GB | Q8_0 |

Without a language model, fixed rules write the explanation from the same measurements.
