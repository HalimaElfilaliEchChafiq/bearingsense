"""Fail when a tracked file or a commit message contains an emoji or pictograph."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from _files import report, text_files

RANGES = [
    (0x1F000, 0x1FAFF),
    (0x2600, 0x27BF),
    (0x2B00, 0x2BFF),
    (0xFE0F, 0xFE0F),
    (0x20E3, 0x20E3),
    (0xE0020, 0xE007F),
]
EMOJI = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in RANGES) + "]")


def scan(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [
        f"{path}:{number}: U+{ord(match[0]):04X}"
        for number, line in enumerate(lines, 1)
        for match in EMOJI.finditer(line)
    ]


if __name__ == "__main__":
    paths = [Path(arg) for arg in sys.argv[1:]] or text_files()
    sys.exit(report("no-emoji", [problem for path in paths for problem in scan(path)]))
