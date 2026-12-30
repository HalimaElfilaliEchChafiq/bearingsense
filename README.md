# BearingSense

[![CI](https://github.com/HalimaElfilaliEchChafiq/bearingsense/actions/workflows/ci.yml/badge.svg)](https://github.com/HalimaElfilaliEchChafiq/bearingsense/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0072a3)](LICENSE)

BearingSense listens to the vibration of a bearing, detects when it starts to wear, and estimates how much time is left, with a range that says how sure it is.

![The replay of a test bearing: spectrogram, health level and remaining life](docs/screenshots/asset.png)

## Results at a glance

All numbers come from the eleven official test bearings of the IEEE PHM 2012 challenge. The model never saw them, and they were evaluated once.

| Measure | BearingSense | Exponential wear curve | Average life |
|---|---|---|---|
| Official challenge score, 1 is perfect | **0.097** | 0.032 | 0.018 |
| Median error on the remaining life | **89 %** | 807 % | 100 % |

| Measure | BearingSense | Baseline or goal |
|---|---|---|
| Useful warnings, between 10 % and 50 % of life left | **2 of 11** | 1 of 11 with a fixed vibration limit |
| Truth inside the 90 % band, over whole lives | **59 %** | 90 % intended |
| Prediction for a sequence of 300 snapshots, CPU | **12 ms** | 100 ms at most |

Command: `uv run bearingsense select`, then `uv run bearingsense evaluate`.

These results are modest, and the project shows why instead of hiding it: only six bearings are available for learning, lives differ by a factor of ten, and some bearings show their wear only in the last minute. On the learning bearings the same model scores 0.293, an optimistic number because its settings were chosen on those bearings. Five of the nine other models scored higher on the test bearings, up to 0.174; the choice was made before the test and was not changed. [docs/MODELS.md](docs/MODELS.md) compares every model.

## What it does and why

A worn bearing can stop a whole production line. Replacing it too early wastes money, and too late costs a breakdown. BearingSense reads a snapshot of vibration every ten seconds and answers three questions: is this bearing wearing out, how long can it run, and how far can you trust that answer?

- **Wear detection** compares each bearing with its own early level and uses the past only.
- **Remaining life** comes from six averaged CatBoost models, chosen among ten candidates.
- **Calibrated bands** give a low and a high value, with their measured reliability beside them.
- **Live replay** streams a recorded life 40 times per second under one moving pen.
- **Fleet view** answers which bearing comes first, and shows the signs that weighed most.
- **Model lab** opens on the worst prediction and explains it.
- **Assistant** explains an alert with cited notes and measured numbers, then drafts a work order in PDF. It never names a damaged part, because the data does not contain it.
- **No key, no GPU, no download** are needed to try it.

![The fleet, ordered by urgency](docs/screenshots/fleet.png)

![The model lab, with the error on each test bearing](docs/screenshots/lab.png)

## Architecture

![Architecture of BearingSense](docs/images/architecture.png)

The orange zone is the main rule: a bearing used for training is never used for testing. Code enforces it, and tests check that no prediction uses the future. Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the details and [docs/adr](docs/adr) for the decisions.

## Start with Docker

You need about 4 GB of free disk space and 2 GB of free memory. A GPU is not needed.

1. Install [Git](https://git-scm.com/downloads) and [Docker Desktop](https://www.docker.com/products/docker-desktop/) 4.40 or later (on Linux, [Docker Engine](https://docs.docker.com/engine/install/) 28 or later). Start Docker Desktop and wait until it says that the engine is running.

2. Get the code:

   ```bash
   git clone https://github.com/HalimaElfilaliEchChafiq/bearingsense.git
   cd bearingsense
   ```

3. Create the settings file. Every value is optional, so you can leave it as it is.

   ```bash
   cp .env.example .env
   ```

   In PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

4. Start the application:

   ```bash
   docker compose up --build
   ```

   The first start took 19 minutes on a slow connection, mostly downloads; later starts take seconds. It is ready when you see `Uvicorn running on http://0.0.0.0:8380`.

5. Open <http://localhost:8380>. There is no login. Then take this tour:

   1. The fleet lists the eleven test bearings, the most urgent first. Point at a bearing to see what weighed most.
   2. Click **Bearing 1-3**, then **Restart the replay** (the round arrow) and **Play**. After four hours of running time, about 25 seconds of replay, the vibration level crosses its limit and the band narrows.
   3. Pause, type `Which part is damaged?` in the assistant, and click **Ask**.
   4. Click **Draft a work order**, then **Open the PDF**.
   5. Click **Model lab** at the top to see where the model fails.

6. Press `Ctrl+C` to stop. `docker compose down` removes the containers, and `docker compose down --volumes` also removes the data.

The published results contain predictions and spectra, not the recordings. The panel that draws the raw vibration therefore stays empty until you complete the next section. To see every panel at once without a download, generate a synthetic fleet in about 40 seconds:

```bash
docker compose run --rm sample
docker compose restart app
```

## Use the real recordings

The recordings come from the PRONOSTIA platform of the FEMTO-ST Institute. They are listed as "FEMTO Bearing" in the [NASA prognostics data repository](https://www.nasa.gov/ames/intelligent-systems/pcoe/datasets/). The page states no right to share them again, so this repository does not contain them.

The official download link answered with an error when it was last checked (30 December 2026). One command therefore downloads 940 MB from a public copy, checks every file against a pinned digest, converts the recordings and computes the features. It needs 6 GB of disk space and takes about one minute after the download.

```bash
docker compose run --rm data
```

If the download fails:

1. Open <https://github.com/Lucky-Loek/ieee-phm-2012-data-challenge-dataset>.
2. Click **Code**, then **Download ZIP**.
3. Rename the file to `recordings.zip` and copy it into the data volume:

   ```bash
   docker compose run --rm -v "./recordings.zip:/tmp/recordings.zip:ro" data sh -c "mkdir -p data/download && cp /tmp/recordings.zip data/download/"
   docker compose run --rm data
   ```

Then train and evaluate every model. This replaces the published results with your own:

```bash
docker compose run --rm train
docker compose restart app
```

## Optional: a language model for the assistant

Without a language model, fixed rules write the explanations. To use a local one, put these lines in `.env`:

```ini
BEARINGSENSE_LLM_BASE_URL=http://ollama:11434/v1
BEARINGSENSE_LLM_MODEL=qwen3.5:4b
BEARINGSENSE_EMBEDDING_MODEL=qwen3-embedding:0.6b
```

Then start with one of these profiles. The first start downloads 4 GB of models.

```bash
docker compose --profile assistant up --build
docker compose --profile assistant-gpu up --build
```

The second one needs an NVIDIA GPU with 8 GB of memory, a current driver, and Docker Desktop with WSL 2 (on Linux, the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)). A typical answer takes 1 to 3 s on an RTX 5060 Laptop GPU and about 10 s on the CPU of the same computer. The first answer can take more than a minute, because the model has to load.

## Optional: train on a GPU

```bash
docker compose --profile gpu run --rm train-gpu
```

It needs the same GPU setup as above, the real recordings, and 25 GB of free disk space. The image holds 11.4 GB, and its first build took 85 minutes on a slow connection.

A GRU trains three times faster on the GPU: 3.2 s instead of 9.8 s for 300 steps. The model in use runs on the CPU. More numbers are in [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

## Optional: work without Docker

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.9 or later, [Node.js](https://nodejs.org/en/download) 24 and [pnpm](https://pnpm.io/installation) 11.

| Step | Linux and macOS | Windows PowerShell |
|---|---|---|
| Install | `make setup` | `./scripts/setup.ps1` |
| Start the API and the console | `make dev` | `./scripts/dev.ps1` |
| Get the recordings | `make data` | `./scripts/get_data.ps1` |
| Check the code | `make check` | `./scripts/check.ps1` |
| Run the tests | `make test` | `./scripts/test.ps1` |
| Run the browser journeys | `make e2e` | `./scripts/e2e.ps1` |

For a GPU, use `make setup GPU=1` or `./scripts/setup.ps1 -Gpu`. If PowerShell refuses to run a script, allow it for this window with `Set-ExecutionPolicy -Scope Process Bypass`.

## Reproduce the results

| Numbers | Command | Time, RTX 5060 Laptop | Time, CPU only |
|---|---|---|---|
| Model comparison on the learning bearings | `uv run bearingsense select` | 15 min | 1 min 15 s for the seven models without a neural network, over 45 min for all ten |
| Results on the test bearings | `uv run bearingsense evaluate` | 1 min 30 s | 30 s for the same seven models |
| Speed of features, models, API and replay | `uv run bearingsense bench` | 1 min | 1 min |
| Search for the CatBoost settings, 30 trials | `uv run python scripts/tune_catboost.py` | 7 min | same, it uses the CPU |
| Assistant on 48 questions, with a language model set | `uv run bearingsense ask answers.json` | 2 min | not measured |

`make reproduce` or `./scripts/reproduce.ps1` runs the download, the features, the comparison and the evaluation. Seeds are fixed. The report stores the commit and the hardware.

## Troubleshooting

| Problem | What to do |
|---|---|
| `port is already allocated` | Set another port in `.env`, for example `APP_PORT=8390`, and open that one |
| `Cannot connect to the Docker daemon` | Start Docker Desktop and wait until the engine is running |
| Docker Desktop asks for WSL 2 | Run `wsl --install` in an administrator PowerShell, then restart the computer |
| `Killed` or exit code 137 during training | Give Docker more memory: Docker Desktop, **Settings**, **Resources**, 12 GB |
| `does not match the expected content` | The download is incomplete. Run `docker compose down --volumes`, then the data command again |
| The raw vibration panel is empty | The recordings are not downloaded. See "Use the real recordings" |
| The assistant says "Written by rules" | No language model is set, or its draft was refused. The answer is still correct |
| `fnm`, `pnpm` or `uv` is not found | Open a new terminal after the installation |

## Tests and quality

The Python code has 345 tests, and they cover 95 % of its lines and 90 % of its branches. The console has 28 unit tests, 11 journeys in a real browser and 16 component states checked for accessibility. Every change also runs strict types, linters, a secret scan and vulnerability scans. All tests use synthetic bearings, so they need no download.

## Project structure

```text
src/bearingsense   data, features, wear detection, models, evaluation, API, assistant
web                the console: React, TypeScript, Vite
published          results shown before you compute your own
notebooks          two short reports with figures
configs            experiment settings
tests              unit and integration tests on synthetic bearings
docs               architecture, models, performance, security, decisions
```

## Known limits

- Six learning bearings are too few. The band holds the truth less often than it should on new bearings.
- A bearing whose vibration rises only at the very end is missed. On two of the eleven test bearings wear was detected less than one minute before the end.
- The recordings come from accelerated laboratory tests with one bearing type and three settings.
- The damaged part cannot be identified, because the recordings do not say it.
- There are no user accounts. Read [docs/SECURITY.md](docs/SECURITY.md) before sharing it on a network.

## Credits

Built by Halima Elfilali Ech-Chafiq.

Academic project supervised by Professor Smail Zaki, ENSAM Meknès.

Data: P. Nectoux, R. Gouriveau, K. Medjaher, E. Ramasso, B. Chebel-Morello, N. Zerhouni, C. Varnier, [PRONOSTIA: An experimental platform for bearings accelerated degradation tests](https://hal.science/hal-00719503), IEEE International Conference on Prognostics and Health Management, 2012. Distributed by the NASA Prognostics Center of Excellence.

## License

[MIT](LICENSE) for the code. The recordings keep their own terms.
