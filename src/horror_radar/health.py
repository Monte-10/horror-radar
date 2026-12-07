"""Is a run healthy? Decides when the workflow should fail and open an issue."""

from __future__ import annotations

from statistics import median

# A run that collects fewer than this share of the usual number of games is suspicious.
MIN_SHARE_OF_USUAL = 0.7
# More than this share of failed requests in one run means something is wrong upstream.
MAX_FAILED_SHARE = 0.10
# How many previous runs make "usual".
HISTORY = 8


def check_counts(ok: int, expected: int, failed: int, previous_ok: list[int]) -> list[str]:
    """Problems with one run, compared with its own recent history. Empty list = healthy."""
    problems = []
    if expected == 0:
        problems.append("nothing to collect: the catalog is empty")
        return problems
    if failed / expected > MAX_FAILED_SHARE:
        problems.append(f"{failed} of {expected} requests failed ({failed / expected:.0%})")
    recent = [p for p in previous_ok[-HISTORY:] if p > 0]
    if len(recent) >= 3:
        usual = median(recent)
        if ok < MIN_SHARE_OF_USUAL * usual:
            problems.append(
                f"only {ok} games answered, usual is about {usual:.0f} "
                f"(threshold {MIN_SHARE_OF_USUAL:.0%})"
            )
    return problems


def catalog_shrank(new_size: int, previous_size: int) -> str | None:
    """A broken crawl must not wipe the catalog: refuse a sudden large drop."""
    if previous_size and new_size < MIN_SHARE_OF_USUAL * previous_size:
        return (
            f"new catalog has {new_size} games, previous had {previous_size}; "
            "refusing to overwrite it"
        )
    return None
