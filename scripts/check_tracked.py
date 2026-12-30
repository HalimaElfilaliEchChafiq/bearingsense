"""Fail when a file that must stay local is tracked."""

from __future__ import annotations

import re
import sys

from _files import report, tracked_files

FORBIDDEN = re.compile(
    r"(^|/)(CLAUDE\.md|AGENTS\.md|skills-lock\.json|\.env)$"
    r"|(^|/)(\.mission|\.claude|\.agents|data/raw|artifacts|mlruns|node_modules|__pycache__)/"
    r"|\.(mp4|webm|gif|wav|mp3|parquet|pkl|pt|onnx|gguf|zip|7z|log)$"
)
MAX_BYTES = 5_000_000
PERSONAL_PATH = re.compile(rb"[A-Z]:[\\/]+Users[\\/]", re.IGNORECASE)

if __name__ == "__main__":
    problems = []
    for path in tracked_files():
        name = path.as_posix()
        if FORBIDDEN.search(name) and not name.startswith("src/"):
            problems.append(f"{name}: must not be tracked")
        if path.stat().st_size > MAX_BYTES:
            problems.append(f"{name}: larger than 5 MB")
        elif PERSONAL_PATH.search(path.read_bytes()):
            problems.append(f"{name}: contains a personal path")
    sys.exit(report("tracked-files", problems))
