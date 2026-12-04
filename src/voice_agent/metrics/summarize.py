"""Summarize per-turn latency logs: p50/p95/max per stage.

    uv run python -m voice_agent.metrics.summarize [file_or_dir ...]
"""

import json
import statistics
import sys
from pathlib import Path

from voice_agent.metrics.observer import STAGES


def load_turns(paths: list[Path]) -> list[dict]:
    files = [f for p in paths for f in (sorted(p.glob("*.jsonl")) if p.is_dir() else [p])]
    return [json.loads(line) for f in files for line in f.read_text().splitlines() if line]


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))]


def summarize(label: str, turns: list[dict]) -> None:
    complete = [t for t in turns if t["complete"] and not t["interrupted"]]
    interrupted = sum(t["interrupted"] for t in turns)
    print(f"\n[{label or 'unlabeled'}] {len(turns)} turns, {len(complete)} complete, {interrupted} interrupted")
    if not complete:
        return
    print(f"{'stage':<10} {'n':>4} {'p50':>8} {'p95':>8} {'max':>8}   (ms)")
    for name, _, _ in STAGES:
        values = [t["ms"][name] for t in complete if name in t["ms"]]
        if values:
            print(
                f"{name:<10} {len(values):>4} {statistics.median(values):>8.0f} "
                f"{percentile(values, 95):>8.0f} {max(values):>8.0f}"
            )


def main() -> None:
    paths = [Path(a) for a in sys.argv[1:]] or [Path("logs")]
    by_label: dict[str, list[dict]] = {}
    for turn in load_turns(paths):
        by_label.setdefault(turn.get("label", ""), []).append(turn)
    for label, turns in by_label.items():
        summarize(label, turns)


if __name__ == "__main__":
    main()
