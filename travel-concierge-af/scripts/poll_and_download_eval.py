"""Poll a Foundry agent batch evaluation run to completion, download output_items, and summarize results."""

from __future__ import annotations

import argparse
import json
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential

warnings.filterwarnings("ignore", category=UserWarning)


def extract_custom_evaluator(results: list[dict], evaluator_name: str) -> dict | None:
    """Merge dual entries ('custom_score' + evaluator_name) for custom evaluators."""
    score_entry = None
    detail_entry = None
    for r in results:
        if r.get("name") != evaluator_name and r.get("metric") != evaluator_name:
            continue
        metric = r.get("metric", "")
        if metric == "custom_score":
            score_entry = r
        elif metric == evaluator_name:
            detail_entry = r
    if not detail_entry and not score_entry:
        return None
    base = detail_entry or score_entry or {}
    return {
        "name": evaluator_name,
        "score": score_entry.get("score") if score_entry else base.get("score"),
        "passed": base.get("passed"),
        "reason": base.get("reason"),
        "label": base.get("label"),
    }


def parse_item_evaluators(item: dict) -> dict[str, dict]:
    results = item.get("results") or []
    merged: dict[str, dict] = {}
    custom = extract_custom_evaluator(results, "travel-concierge-af-evaluator")
    if custom:
        merged["travel-concierge-af-evaluator"] = custom
    for r in results:
        name = r.get("name") or r.get("metric") or "unknown"
        if name == "travel-concierge-af-evaluator" or r.get("metric") == "custom_score":
            continue
        merged[name] = {
            "name": name,
            "score": r.get("score"),
            "passed": r.get("passed"),
            "reason": r.get("reason"),
            "label": r.get("label"),
        }
    return merged


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--eval-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--env-name", default="travel-concierge-af-dev")
    parser.add_argument("--poll-seconds", type=int, default=30)
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent
    poll_file = root_dir / ".foundry" / ".poll" / f"{args.run_id}.json"
    result_dir = root_dir / ".foundry" / "results" / args.env_name / args.eval_id
    result_file = result_dir / f"{args.run_id}.json"

    poll_file.parent.mkdir(parents=True, exist_ok=True)
    result_dir.mkdir(parents=True, exist_ok=True)

    project_client = AIProjectClient(
        endpoint=args.endpoint,
        credential=DefaultAzureCredential(),
    )
    openai_client = project_client.get_openai_client()

    terminal_states = {"completed", "failed", "cancelled", "canceled"}
    while True:
        try:
            run = openai_client.evals.runs.retrieve(run_id=args.run_id, eval_id=args.eval_id)
        except Exception as exc:
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            print(f"[{now_iso}] Transient poll error ({type(exc).__name__}): {exc}; retrying in 15s...", flush=True)
            time.sleep(15)
            continue
        run_dict = run.model_dump()
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        counts = run_dict.get("result_counts") or {}
        poll_payload = {
            "eval_id": args.eval_id,
            "run_id": args.run_id,
            "status": run.status,
            "result_counts": counts,
            "polled_at": now_iso,
            "report_url": getattr(run, "report_url", None),
        }
        poll_file.write_text(json.dumps(poll_payload, indent=2, default=str), encoding="utf-8")
        print(
            f"[{now_iso}] status={run.status} counts={counts}",
            flush=True,
        )
        if run.status in terminal_states:
            break
        time.sleep(args.poll_seconds)

    print(f"Terminal state reached: {run.status}. Downloading output_items...", flush=True)
    for attempt in range(5):
        try:
            output_items = list(openai_client.evals.runs.output_items.list(run_id=args.run_id, eval_id=args.eval_id))
            break
        except Exception as exc:
            if attempt == 4:
                raise
            print(f"Transient download error ({type(exc).__name__}): {exc}; retrying in 10s...", flush=True)
            time.sleep(10)
    all_items = [item.model_dump() for item in output_items]

    artifact = {
        "run": run.model_dump(),
        "items": all_items,
    }
    result_file.write_text(
        json.dumps(artifact, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print(f"Saved {len(all_items)} items to {result_file}", flush=True)

    run_dump = artifact["run"]
    print("\n=== RUN SUMMARY ===")
    print("Status:", run_dump.get("status"))
    print("Report URL:", run_dump.get("report_url"))
    print("Result counts:", json.dumps(run_dump.get("result_counts"), ensure_ascii=False))
    print(
        "Per-criteria:",
        json.dumps(run_dump.get("per_testing_criteria_results"), ensure_ascii=False, indent=2),
    )

    print("\n=== ITEM DETAILS & FAILURES / NULLS ===")
    for idx, item in enumerate(all_items, 1):
        ds = item.get("datasource_item") or {}
        query = ds.get("query", "")
        ctx = ds.get("context", "")
        resp = ds.get("sample.output_text") or ""
        evals = parse_item_evaluators(item)
        failed_or_null = {
            k: v
            for k, v in evals.items()
            if v.get("passed") is not True or v.get("reason") is None
        }
        if failed_or_null or item.get("status") != "pass":
            print(f"\n--- Item #{idx} (id={item.get('id')}, status={item.get('status')}, context={ctx}) ---")
            print(f"Query: {query}")
            print(f"Response snippet: {resp[:240].replace(chr(10), ' ')}...")
            for ename, edata in evals.items():
                print(
                    f"  [{ename}] score={edata.get('score')} passed={edata.get('passed')} "
                    f"reason={str(edata.get('reason'))[:260]}"
                )


if __name__ == "__main__":
    main()
