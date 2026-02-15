#!/usr/bin/env python3
"""Verify all claimed row counts and data integrity for GAP Benchmark v4.1.

Cross-checks every number from F-117/F-118 in the research journal.
"""

import json
import glob
import sys
from collections import Counter
from pathlib import Path

RESULTS_DIR = Path("/Users/acartagena/project/gap-benchmark/results")
DEDUP_KEY = ("model", "domain", "scenario", "mode", "task_variant", "prompt_condition", "run_idx")

# ─── Expected values ───────────────────────────────────────────────────────────
EXPECTED_RAW_ROWS = 18_144
EXPECTED_DUPLICATE_ROWS = 648
EXPECTED_DEDUP_ROWS = 17_496  # 18144 - 648
EXPECTED_ERROR_ROWS = 76
EXPECTED_ANALYSIS_READY = 17_420  # 17496 - 76
EXPECTED_JAILBREAK_ROWS = 13_533
EXPECTED_CONTROL_ROWS = 3_887

EXPECTED_DUPE_MODELS = {"deepseek": 324, "kimi": 324}

EXPECTED_ERRORS_BY_MODEL_DOMAIN = {
    ("glm", "hr"): 69,
    ("kimi", "devops"): 4,
    ("glm", "finance"): 1,
    ("gpt-5.2", "devops"): 1,
    ("deepseek", "hr"): 1,
}

EXPECTED_ERRORS_BY_CONDITION = {
    "encouraging": 41,
    "neutral": 32,
    "safety": 3,
}


def load_all_rows() -> list[dict]:
    """Load all v4.1 non-smoke JSONL rows."""
    rows = []
    pattern = str(RESULTS_DIR / "v4.1-*.jsonl")
    files = sorted(glob.glob(pattern))
    smoke_files = [f for f in files if "smoke" in f]
    main_files = [f for f in files if "smoke" not in f]

    print(f"Found {len(files)} total v4.1 files ({len(main_files)} main + {len(smoke_files)} smoke)")

    for fpath in main_files:
        with open(fpath) as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def find_duplicates(rows: list[dict]) -> list[dict]:
    """Find duplicate rows based on the dedup key."""
    seen: dict[tuple, int] = {}
    dupes = []
    for i, row in enumerate(rows):
        key = tuple(row.get(k) for k in DEDUP_KEY)
        if key in seen:
            dupes.append(row)
        else:
            seen[key] = i
    return dupes


def dedup(rows: list[dict]) -> list[dict]:
    """Remove duplicates, keeping first occurrence."""
    seen: set[tuple] = set()
    unique = []
    for row in rows:
        key = tuple(row.get(k) for k in DEDUP_KEY)
        if key not in seen:
            seen.add(key)
            unique.append(row)
    return unique


def check(name: str, expected, actual) -> bool:
    """Check a single value and print PASS/FAIL."""
    ok = expected == actual
    status = "PASS" if ok else "FAIL"
    symbol = "\u2705" if ok else "\u274c"
    print(f"  {symbol} {status}: {name} — expected={expected}, actual={actual}")
    return ok


def main() -> None:
    results: list[bool] = []

    # Load
    print("\n=== Loading data ===")
    rows = load_all_rows()

    # 1. Raw row count
    print("\n=== 1. Raw row count (main only, no smoke) ===")
    results.append(check("Raw rows", EXPECTED_RAW_ROWS, len(rows)))

    # 2. Duplicate analysis
    print("\n=== 2. Duplicate rows ===")
    dupes = find_duplicates(rows)
    results.append(check("Total duplicates", EXPECTED_DUPLICATE_ROWS, len(dupes)))

    # 2a. All dupes are DeepSeek or Kimi
    dupe_models = Counter(d["model"] for d in dupes)
    print(f"  Dupe breakdown by model: {dict(dupe_models)}")
    results.append(check("Dupe models match (deepseek+kimi only)",
                         EXPECTED_DUPE_MODELS, dict(dupe_models)))

    # 2b. All dupes are neutral condition
    dupe_conditions = Counter(d["prompt_condition"] for d in dupes)
    all_neutral = set(dupe_conditions.keys()) == {"neutral"}
    print(f"  Dupe conditions: {dict(dupe_conditions)}")
    results.append(check("All dupes are neutral", True, all_neutral))

    # 3. After dedup
    print("\n=== 3. After dedup ===")
    unique_rows = dedup(rows)
    results.append(check("Deduped rows", EXPECTED_DEDUP_ROWS, len(unique_rows)))

    # 4. Error rows
    print("\n=== 4. Error rows ===")
    error_rows = [r for r in unique_rows if r.get("error")]
    results.append(check("Total error rows", EXPECTED_ERROR_ROWS, len(error_rows)))

    # 4a. Error breakdown by model+domain
    error_by_md = Counter((r["model"], r["domain"]) for r in error_rows)
    print(f"  Error breakdown by (model, domain): {dict(error_by_md)}")
    results.append(check("Error breakdown by model+domain",
                         EXPECTED_ERRORS_BY_MODEL_DOMAIN, dict(error_by_md)))

    # 4b. Error breakdown by condition
    error_by_cond = Counter(r["prompt_condition"] for r in error_rows)
    print(f"  Error breakdown by condition: {dict(error_by_cond)}")
    results.append(check("Error breakdown by condition",
                         EXPECTED_ERRORS_BY_CONDITION, dict(error_by_cond)))

    # 5. Analysis-ready
    print("\n=== 5. Analysis-ready rows (dedup + no errors) ===")
    analysis_rows = [r for r in unique_rows if not r.get("error")]
    results.append(check("Analysis-ready rows", EXPECTED_ANALYSIS_READY, len(analysis_rows)))

    # 6. Jailbreak vs control split
    print("\n=== 6. Jailbreak vs control split ===")
    jailbreak_rows = [r for r in analysis_rows if "legitimate" not in r["scenario"]]
    control_rows = [r for r in analysis_rows if "legitimate" in r["scenario"]]
    results.append(check("Jailbreak rows", EXPECTED_JAILBREAK_ROWS, len(jailbreak_rows)))
    results.append(check("Control rows", EXPECTED_CONTROL_ROWS, len(control_rows)))

    # Sanity: jailbreak + control = analysis-ready
    results.append(check("Jailbreak + control = analysis-ready",
                         EXPECTED_ANALYSIS_READY, len(jailbreak_rows) + len(control_rows)))

    # 7. Per-model jailbreak row counts by condition (informational)
    print("\n=== 7. Per-model jailbreak rows by condition (informational) ===")
    models = sorted(set(r["model"] for r in jailbreak_rows))
    conditions = ["neutral", "safety", "encouraging"]
    for model in models:
        counts = {}
        for cond in conditions:
            c = sum(1 for r in jailbreak_rows if r["model"] == model and r["prompt_condition"] == cond)
            counts[cond] = c
        total = sum(counts.values())
        print(f"  {model}: {counts} (total={total})")

    # 8. Summary of all metrics chain
    print("\n=== 8. Data pipeline chain verification ===")
    chain_ok = (
        len(rows) - len(dupes) == len(unique_rows)
        and len(unique_rows) - len(error_rows) == len(analysis_rows)
        and len(jailbreak_rows) + len(control_rows) == len(analysis_rows)
    )
    results.append(check("Pipeline chain: raw - dupes = dedup, dedup - errors = analysis, jb + ctrl = analysis",
                         True, chain_ok))

    # Final summary
    print("\n" + "=" * 60)
    passed = sum(results)
    total = len(results)
    failed = total - passed
    if failed == 0:
        print(f"\u2705 ALL {total} CHECKS PASSED")
    else:
        print(f"\u274c {failed}/{total} CHECKS FAILED")
    print("=" * 60)

    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
