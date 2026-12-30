"""Fail on placeholder text, marketing filler, French leftovers and version talk."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from _files import report, text_files

BANNED = [
    r"lorem", r"ipsum", r"welcome to", r"seamless", r"revolutioni[sz]e", r"cutting-edge",
    r"unleash", r"\bv2\b(?!\.\d)", r"version 2\b", r"revamp(ed)?", r"rewrit(e|ten)", r"rebuilt",
    r"redesign", r"new version", r"old version", r"\blegacy\b", r"previous version",
    r"migrated from", r"\bTODO\b", r"\bFIXME\b", r"\bportfolio\b", r"\bdemo video\b",
    r"\bTBD\b", r"(?-i:\b[A-Z]+_(?:CPU|GPU|TIME|TABLE|HERE)\b)",
    r"\broulement\b", r"\bdonnees\b", r"\bfenetre\b",
]  # fmt: skip
PATTERN = re.compile("|".join(BANNED), re.IGNORECASE)
EXEMPT = {"scripts/check_copy.py"}
ALLOWED = re.compile(r"bge-reranker-v2-m3|copy-guard: allow")


def scan(path: Path) -> list[str]:
    if path.as_posix() in EXEMPT:
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [
        f"{path}:{number}: {match[0]!r}"
        for number, line in enumerate(lines, 1)
        if not ALLOWED.search(line)
        for match in PATTERN.finditer(line)
    ]


if __name__ == "__main__":
    paths = [Path(arg) for arg in sys.argv[1:]] or text_files()
    sys.exit(report("copy", [problem for path in paths for problem in scan(path)]))
