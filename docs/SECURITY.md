# Security

BearingSense is a local tool. It has no accounts and binds to `127.0.0.1` by default. Put it behind a reverse proxy with authentication before sharing it on a network.

## Threat model

| Threat | Where | Control | Remaining risk |
|---|---|---|---|
| Spoofing: another website opens the replay socket | WebSocket | the origin must match the host or the allowed list | a local program can still connect |
| Tampering: changed model files | model folder | SHA-256 digests; CatBoost and weights-only formats, never pickles | someone who can edit the manifest can edit the digests |
| Tampering: a changed or hostile archive | data download | pinned commit, SHA-256 of the content, no path outside the target folder | none known |
| Repudiation: who ordered a repair | work orders | the draft and its PDF share one number, one time and the measurements | no user identity, because there are no accounts |
| Information disclosure | API | same-origin by default, no personal data, no stack traces | everyone who reaches the port sees the results |
| Denial of service: very large requests | `/api/predict` | 80 MB body limit checked while reading, one prediction at a time with a 30 s wait, limits on windows and on question length, errors never repeat the input | no rate limit, and one slow sender can delay other predictions: use a proxy |
| Elevation of privilege | container | no root user, no capabilities, read-only file system | none known |
| Prompt injection in a question | assistant | the model has no tools; its draft is refused if a value or its unit was not measured, if the words around a duration point to another measurement, if it promises a running time, cites an unknown source or names a bearing part; rules write the answer instead | a refused draft costs a few seconds; other wording is not verified |

## Data sent elsewhere

Nothing leaves the computer by default. If you set `BEARINGSENSE_LLM_BASE_URL` to a cloud service, that service receives the question, the measured values shown on screen and the notes. It never receives a recording.

## Automatic checks

Every change runs gitleaks on the full history, Bandit, pip-audit, pnpm audit, Hadolint and Trivy. See `.github/workflows/ci.yml`.

Two known problems have no fixed release yet, so the audit skips them by name:

| Problem | Package | Why it does not apply |
|---|---|---|
| CVE-2026-92786, a crafted model file writes out of bounds | LightGBM 4.7.0 | only models trained here are loaded, after their digest is checked, and nobody can send one to the API |
| CVE-2026-137940, a crafted image stops the program | Pillow 13.0.0 | the application never opens an image and never calls `ImageMath` |

## Reporting a problem

Open a private security advisory on the GitHub repository.
