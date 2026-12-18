"""Inspect full evaluator reasons and cluster failures for a persisted Foundry eval run."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from poll_and_download_eval import parse_item_evaluators


def main() -> None:
    result_path = Path(sys.argv[1])
    data = json.loads(result_path.read_text(encoding="utf-8"))
    run = data["run"]
    items = data["items"]

    print(f"Duration: {run.get('duration')} | Latency: {run.get('latency')}")
    print(f"Total items: {len(items)}")

    for idx, item in enumerate(items, 1):
        ds = item.get("datasource_item") or {}
        evals = parse_item_evaluators(item)
        non_pass = {
            k: v
            for k, v in evals.items()
            if v.get("passed") is not True or v.get("reason") is None
        }
        status_summary = ", ".join(
            f"{k}:{v.get('passed')}({round(v['score'],3) if isinstance(v.get('score'), float) else v.get('score')})"
            for k, v in evals.items()
        )
        print(f"\n[{idx:02d}] id={item.get('id')} ctx={ds.get('context')} | {status_summary}")
        print(f"     Q: {ds.get('query')}")
        for k, v in non_pass.items():
            print(f"     -> [{k}] score={v.get('score')} passed={v.get('passed')}")
            print(f"        reason: {v.get('reason')}")


if __name__ == "__main__":
    main()
