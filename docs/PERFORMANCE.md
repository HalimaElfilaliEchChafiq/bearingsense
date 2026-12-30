# Performance

Measured on a laptop with an Intel Core i7-13620H, 32 GB of memory and an NVIDIA GeForce RTX 5060 Laptop GPU (8 GB), on mains power, Windows 11.

Command: `uv run bearingsense bench`

## Features

| Work | Time |
|---|---|
| One snapshot, 1,000 snapshots per call (in use) | 0.52 ms |
| One snapshot, one snapshot per call | 1.8 ms |
| All 17 bearings: load, 194 features, save (24,889 snapshots, 6 processes) | 21 s |

Each transform runs on a whole block of snapshots, and each bearing has its own process.

## Predictions

Latency for one sequence of 300 snapshots, features already computed:

| Model | Median | 95th percentile |
|---|---|---|
| CatBoost pair on the CPU (in use) | 12.5 ms | 19.0 ms |
| GRU on the CPU | 10.4 ms | 11.7 ms |
| GRU on the GPU | 2.1 ms | 2.7 ms |

Training the GRU for 300 steps takes 9.8 s on the CPU and 3.2 s on the GPU.

## API and replay

| Request | Median | 95th percentile | 99th percentile |
|---|---|---|---|
| `GET /api/fleet` | 2.2 ms | 3.1 ms | 3.8 ms |
| `GET /api/bearings/{id}` | 3.3 ms | 6.6 ms | 10.4 ms |
| `POST /api/predict`, 300 raw snapshots | 253 ms | 293 ms | 302 ms |

The replay sends 40 updates per second. The longest gap in five seconds was 60 ms.

### Under load

Twenty users at once for 30 seconds, against the Docker image, with [k6](https://k6.io):

| Request | Median | 95th percentile | 99th percentile |
|---|---|---|---|
| `GET /api/fleet` | 12.1 ms | 59.7 ms | 75.0 ms |
| `GET /api/bearings/{id}` | 9.1 ms | 38.8 ms | 51.3 ms |
| `POST /api/bearings/{id}/explain`, written by rules | 5.3 ms | 25.6 ms | 46.1 ms |

The service answered 110 requests per second, and none of the 3,354 requests failed. Each user waits half a second between rounds, so this is not the maximum rate.

Command: `k6 run tests/perf/load.js`

## Console

Lighthouse on the Docker image, median of three runs:

| Page | Performance, desktop | Performance, phone | Accessibility | Best practices | Layout shift, worst |
|---|---|---|---|---|---|
| Fleet | 100 | 93 | 100 | 100 | 0.000 |
| Bearing | 97 | 56 | 100 | 100 | 0.006 |
| Model lab | 100 | 92 | 100 | 100 | 0.000 |

The phone test slows the processor down four times and limits the network. The bearing page is the heaviest one, because it draws a live replay while it loads. The console is designed for a desktop screen and stays usable on a phone.

## Images

| Image | Content | Size | Compressed |
|---|---|---|---|
| `bearingsense-app` | API and console | 1.80 GB | 422 MB |
| `bearingsense-training` | adds PyTorch for the CPU, MLflow and Optuna | 3.43 GB | not measured |
| `bearingsense-training-gpu` | the same with PyTorch for CUDA | 11.4 GB | not measured |

The first build took 19 minutes on a slow connection. A rebuild after a code change takes one to two minutes. Trivy reports no HIGH or CRITICAL vulnerability with a fix in either image.
