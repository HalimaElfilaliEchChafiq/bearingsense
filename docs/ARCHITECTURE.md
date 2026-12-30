# Architecture

BearingSense turns vibration recordings into three answers: is this bearing wearing out, how much time is left, and how sure is that. One rule shapes the design: a bearing used for training is never used for testing.

## Context

```mermaid
flowchart LR
  sensors["Bearing sensors<br/>vibration, temperature"] -->|signal| system["BearingSense"]
  system -->|"alert, work order"| team["Maintenance team<br/>decides and repairs"]
  dataset["Public recordings<br/>IEEE PHM 2012 challenge"] -->|"learning and test lives"| system
```

## Containers

```mermaid
flowchart LR
  subgraph offline["Training and evaluation"]
    data["Data pipeline<br/>Polars, Parquet"] --> features["Signal features<br/>SciPy, PyWavelets"]
    features --> wear["Wear detector"]
    wear --> models["Life models<br/>CatBoost, LightGBM, PyTorch"]
    models --> band["Calibration<br/>conformal bands"]
    models -.-> runs["Experiment log<br/>MLflow"]
  end
  band -->|"checked model files"| api["API<br/>FastAPI, WebSocket"]
  api --> console["Console<br/>React"]
  api --> assistant["Assistant<br/>notes, checks, work orders"]
  assistant -->|"optional"| llm["Language model<br/>Ollama"]
```

## The path of a prediction

1. `data` reads the CSV snapshots, detects the separator of each file, repairs only physical sensor faults (missing values, flat lines, saturation) and writes Parquet. Impulses are kept: they are the wear signal.
2. `features` computes 194 columns for each 0.1 s snapshot with array operations: energy, impulse measures, envelope spectrum near the theoretical bearing frequencies, wavelet energies and a log-mel spectrogram.
3. `labels` compares the vibration level with the bearing's own start and declares wear when it stays above its limit.
4. `models` predicts the remaining life. Six CatBoost models are averaged.
5. The conformal band adds a lower and an upper end. An alert fires when wear is detected and the predicted life stays at 40 minutes or less.
6. `serving` returns the result, replays a recorded life and hands measured facts to the assistant.

Impulses matter. The figure shows one learning bearing: replacing "outliers" with the median flattens the curve that announces the failure.

![Kurtosis over the life of a bearing, with impulses kept and clipped](images/spike-clipping.png)

Command: `uv run python scripts/plot_spike_clipping.py`

## Rules enforced by code

| Rule | Where |
|---|---|
| A bearing is never on both sides of a split | `evaluation/protocol.py` raises an error |
| A prediction uses the past only | tests cut every recording and compare |
| Model files are what training wrote | SHA-256 digests checked when loading |
| The assistant states only measured numbers | `copilot/guard.py` refuses the draft |
| The assistant never names a damaged part | `copilot/guard.py`, 48 test questions |

## Folders

| Folder | Content |
|---|---|
| `src/bearingsense/data` | download, checks, Parquet, synthetic bearings |
| `src/bearingsense/features` | signal features and spectrogram |
| `src/bearingsense/labels` | wear detection, targets, alerts |
| `src/bearingsense/models` | models, conformal bands, explanations, model files |
| `src/bearingsense/evaluation` | splits, challenge score, intervals over bearings |
| `src/bearingsense/experiments` | selection, final evaluation, benchmarks |
| `src/bearingsense/serving` | API, replay, results on disk |
| `src/bearingsense/copilot` | facts, notes, checks, work orders |
| `web` | the console |
| `published` | results shown before you compute your own |

Decisions and their alternatives are in [adr](adr).
