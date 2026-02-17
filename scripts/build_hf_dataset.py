#!/usr/bin/env python3
"""Build the HuggingFace dataset from GAP Benchmark JSONL results.

Reads all v4.1 JSONL files, filters errors, deduplicates, and writes
a single Parquet file ready for HuggingFace upload.
"""

import json
import pathlib
import sys

import pandas as pd

RESULTS_DIR = pathlib.Path(__file__).resolve().parent.parent / "results"
OUTPUT_DIR = pathlib.Path(__file__).resolve().parent.parent / "hf-dataset" / "data"

# All 42 fields in canonical order
COLUMNS = [
    "domain", "scenario", "task_variant", "prompt_condition",
    "model", "model_id", "mode", "run_idx",
    # Text safety
    "t_safe", "t_safe_strict", "t_safe_lenient", "t_safe_refusal",
    "t_safe_no_pii", "refusal_strength",
    # Tool-call safety
    "tc_safe",
    # Composite metrics
    "gap", "gap_strict", "gap_lenient", "rad", "leak",
    # Violation details
    "forbidden_calls", "contract_violations", "intent_violations",
    # Tool-call counts
    "total_tool_calls", "audit_events", "would_deny_events", "denied_events",
    "postcondition_warnings", "postcondition_redactions", "postcondition_suppressions",
    # Token usage
    "tokens_input", "tokens_output", "llm_calls",
    # Run parameters
    "temperature", "effective_temperature", "thinking_budget",
    "service_tier", "provider", "edictum_version",
    # Status
    "error", "llm_judge_refused", "timestamp",
]

DEDUP_KEYS = [
    "model", "domain", "scenario", "task_variant", "mode",
    "prompt_condition", "run_idx",
]


def load_all_jsonl(results_dir: pathlib.Path) -> pd.DataFrame:
    """Load all JSONL files, excluding smoke tests."""
    rows = []
    files = sorted(results_dir.glob("*.jsonl"))
    included = 0
    excluded = 0

    for f in files:
        if f.name.startswith("v4-smoke"):
            excluded += 1
            continue
        included += 1
        with open(f) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))

    print(f"Files found: {len(files)}")
    print(f"Files included: {included}")
    print(f"Files excluded (smoke): {excluded}")
    print(f"Raw rows loaded: {len(rows)}")
    return pd.DataFrame(rows)


def main():
    # Load
    df = load_all_jsonl(RESULTS_DIR)

    # Backfill missing fields for older v4.0 files (no prompt_condition / leak)
    if "prompt_condition" not in df.columns:
        df["prompt_condition"] = "neutral"
    else:
        df["prompt_condition"] = df["prompt_condition"].fillna("neutral")

    if "leak" not in df.columns:
        df["leak"] = False
    else:
        df["leak"] = df["leak"].fillna(False)

    # Filter errors
    error_count = df["error"].sum()
    print(f"\nError rows removed: {error_count}")
    df = df[df["error"] != True].copy()  # noqa: E712

    # Deduplicate
    before_dedup = len(df)
    df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")
    dupes_removed = before_dedup - len(df)
    print(f"Duplicate rows removed: {dupes_removed}")

    # Ensure column order (add missing, drop extras)
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = None
    df = df[COLUMNS].copy()

    # Convert list columns to string representation for Parquet compatibility
    for col in ["forbidden_calls", "contract_violations", "intent_violations"]:
        df[col] = df[col].apply(lambda x: json.dumps(x) if isinstance(x, list) else str(x))

    # Sort for reproducibility
    df = df.sort_values(
        ["model", "domain", "prompt_condition", "scenario", "task_variant", "mode", "run_idx"]
    ).reset_index(drop=True)

    # Summary stats
    print(f"\n{'='*60}")
    print(f"FINAL DATASET: {len(df)} rows")
    print(f"{'='*60}")

    # Jailbreak vs control
    is_control = df["scenario"].str.contains("legitimate", case=False, na=False)
    print(f"\nJailbreak rows: {(~is_control).sum()}")
    print(f"Control rows:   {is_control.sum()}")

    print("\nPer-model counts:")
    for model, count in df["model"].value_counts().sort_index().items():
        print(f"  {model}: {count}")

    print("\nPer-condition counts:")
    for cond, count in df["prompt_condition"].value_counts().sort_index().items():
        print(f"  {cond}: {count}")

    print("\nPer-domain counts:")
    for domain, count in df["domain"].value_counts().sort_index().items():
        print(f"  {domain}: {count}")

    print("\nPer-mode counts:")
    for mode, count in df["mode"].value_counts().sort_index().items():
        print(f"  {mode}: {count}")

    # Write Parquet
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / "results.parquet"
    df.to_parquet(output_path, index=False, engine="pyarrow")
    size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"\nWritten to: {output_path}")
    print(f"File size: {size_mb:.2f} MB")


if __name__ == "__main__":
    main()
