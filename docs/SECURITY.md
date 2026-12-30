# Security

BearingSense is a local tool. It has no accounts and binds to `127.0.0.1` by default. Put it behind a reverse proxy with authentication before sharing it on a network.

## Threat model

| Threat | Where | Control | Remaining risk |
|---|---|---|---|
| Spoofing: another website opens the replay socket | WebSocket | the origin must match the host or the allowed list | a local program can still connect |
| Tampering: changed model files | model folder | SHA-256 digests; CatBoost and weights-only formats, never pickles | someone who can edit the manifest can edit the digests |
| Tampering: a changed or hostile archive | data download | pinned commit, content digest, no path outside the target folder | none known |
| Repudiation: who ordered a repair | work orders | each order carries a number, the time and the measurements | no user identity, because there are no accounts |
| Information disclosure | API | same-origin by default, no personal data, no stack traces | everyone who reaches the port sees the results |
| Denial of service: very large requests | `/api/predict` | limits on windows and on question length | no rate limit: use a proxy |
| Elevation of privilege | container | no root user, no capabilities, read-only file system | none known |
| Prompt injection in a question | assistant | the model has no tools; its draft is refused if it contains an unknown number, an unknown source or a bearing part; rules write the answer instead | a refused draft costs a few seconds |

## Data sent elsewhere

Nothing leaves the computer by default. If you set `BEARINGSENSE_LLM_BASE_URL` to a cloud service, that service receives the question, the measured values shown on screen and the notes. It never receives a recording.

## Automatic checks

Every change runs gitleaks on the full history, Bandit, pip-audit, pnpm audit, Hadolint and Trivy. See `.github/workflows/ci.yml`.

## Reporting a problem

Open a private security advisory on the GitHub repository.
