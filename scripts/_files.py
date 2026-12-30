"""Shared helpers for the repository guards."""

from __future__ import annotations

import subprocess
from pathlib import Path

TEXT_SUFFIXES = {
    ".css", ".html", ".ipynb", ".js", ".json", ".md", ".mjs", ".ps1", ".py", ".sh", ".svg",
    ".toml", ".ts", ".tsx", ".txt", ".yaml", ".yml", "",
}  # fmt: skip
LOCKFILES = {"uv.lock", "pnpm-lock.yaml"}


def tracked_files() -> list[Path]:
    """Return every file git tracks or is about to track."""
    output = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607
        check=True,
        capture_output=True,
    ).stdout.decode()
    return [Path(name) for name in output.split("\0") if name and Path(name).is_file()]


def text_files() -> list[Path]:
    """Return tracked text files without lockfiles."""
    return [
        path
        for path in tracked_files()
        if path.suffix in TEXT_SUFFIXES and path.name not in LOCKFILES
    ]


def report(name: str, problems: list[str]) -> int:
    """Print problems and return the exit code."""
    for problem in problems:
        print(problem)
    print(f"{name}: {len(problems)} problem(s)")
    return 1 if problems else 0
