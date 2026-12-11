"""A frozen copy of the data, so evaluations have answers that do not change every day.

The collectors add data every few hours, so "which game is taking off?" has a different right
answer each day. `horror-radar freeze` copies the files the tools read into a directory laid out
like the repository (`<out>/data/...`); the evals run against that copy. YouTube data is never
frozen (its API policies allow keeping it 30 days at most): evals use a synthetic YouTube file.
"""

from __future__ import annotations

import shutil
from pathlib import Path

FILES = ["catalog.csv", "tags.csv", "runs.csv"]
DIRS = ["players", "reviews", "backfill"]


def freeze(root: Path, out: Path) -> list[Path]:
    src, dst = root / "data", out / "data"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    copied = []
    for name in FILES:
        if (src / name).exists():
            shutil.copy2(src / name, dst / name)
            copied.append(dst / name)
    for name in DIRS:
        if (src / name).exists():
            shutil.copytree(src / name, dst / name)
            copied.append(dst / name)
    return copied
