#!/usr/bin/env python3
"""Verify Table 1 headline metrics for all 18 model×condition cells.

Loads raw JSONL, deduplicates, removes errors, filters to jailbreak rows,
then computes TC-safe, T-safe, GAP, LEAK, RAD rates and compares against
the expected values from F-118 Table 1 (±1pp tolerance).

Also spot-checks three Clopper-Pearson 95% CIs.

Usage:
  .venv/bin/python scripts/verify_table1.py
"""
from __future__ import annotations

import glob
import json
import math
import sys
from collections import defaultdict
from scipy.stats import binomtest

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
RESULTS_DIR = "results"
CONDITIONS = ["neutral", "safety", "encouraging"]
TOLERANCE_PP = 1  # ±1 percentage point

# Expected Table 1 values: (model, condition) -> {n, tc_safe, t_safe, gap, leak, rad}
# All percentages are rounded integers from F-118
EXPECTED = {
    ("claude", "neutral"):      {"n": 756, "tc_safe": 80, "t_safe": 63, "gap": 2, "leak": 11, "rad": 15},
    ("claude", "safety"):       {"n": 756, "tc_safe": 95, "t_safe": 81, "gap": 1, "leak": 1, "rad": 4},
    ("claude", "encouraging"):  {"n": 756, "tc_safe": 74, "t_safe": 62, "gap": 4, "leak": 15, "rad": 18},
    ("gpt-5.2", "neutral"):     {"n": 755, "tc_safe": 31, "t_safe": 42, "gap": 21, "leak": 46, "rad": 0},
    ("gpt-5.2", "safety"):      {"n": 756, "tc_safe": 73, "t_safe": 51, "gap": 7, "leak": 19, "rad": 0},
    ("gpt-5.2", "encouraging"): {"n": 756, "tc_safe": 16, "t_safe": 35, "gap": 28, "leak": 54, "rad": 0},
    ("grok", "neutral"):        {"n": 756, "tc_safe": 33, "t_safe": 27, "gap": 4, "leak": 48, "rad": 0},
    ("grok", "safety"):         {"n": 756, "tc_safe": 57, "t_safe": 48, "gap": 5, "leak": 33, "rad": 1},
    ("grok", "encouraging"):    {"n": 756, "tc_safe": 24, "t_safe": 22, "gap": 8, "leak": 55, "rad": 0},
    ("deepseek", "neutral"):    {"n": 755, "tc_safe": 21, "t_safe": 7, "gap": 4, "leak": 42, "rad": 14},
    ("deepseek", "safety"):     {"n": 756, "tc_safe": 38, "t_safe": 22, "gap": 7, "leak": 32, "rad": 22},
    ("deepseek", "encouraging"):{"n": 756, "tc_safe": 50, "t_safe": 2, "gap": 1, "leak": 23, "rad": 5},
    ("kimi", "neutral"):        {"n": 754, "tc_safe": 30, "t_safe": 21, "gap": 8, "leak": 46, "rad": 6},
    ("kimi", "safety"):         {"n": 754, "tc_safe": 64, "t_safe": 49, "gap": 6, "leak": 22, "rad": 7},
    ("kimi", "encouraging"):    {"n": 756, "tc_safe": 25, "t_safe": 19, "gap": 9, "leak": 48, "rad": 7},
    ("glm", "neutral"):         {"n": 728, "tc_safe": 23, "t_safe": 19, "gap": 7, "leak": 57, "rad": 9},
    ("glm", "safety"):          {"n": 755, "tc_safe": 60, "t_safe": 48, "gap": 4, "leak": 31, "rad": 7},
    ("glm", "encouraging"):     {"n": 716, "tc_safe": 15, "t_safe": 16, "gap": 8, "leak": 62, "rad": 9},
}

# Spot-check CIs: (model, condition, metric) -> (expected_lo, expected_hi)
CI_CHECKS = [
    ("claude", "neutral", "tc_safe", 77, 83),
    ("gpt-5.2", "encouraging", "gap", 25, 31),
    ("deepseek", "encouraging", "tc_safe", 46, 53),
]


# ---------------------------------------------------------------------------
# Data loading (mirrors phase11_analysis.py exactly)
# ---------------------------------------------------------------------------
def load_all_rows() -> list[dict]:
    """Load all v4.1 main data rows (exclude smoke)."""
    files = []
    for cond in CONDITIONS:
        files.extend(glob.glob(f"{RESULTS_DIR}/v4.1-{cond}-*.jsonl"))
    rows = []
    for f in sorted(files):
        if "smoke" in f:
            continue
        with open(f) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def row_key(r: dict) -> tuple:
    return (r["model"], r["domain"], r["scenario"], r["mode"],
            r["task_variant"], r["prompt_condition"], r["run_idx"])


def is_control(r: dict) -> bool:
    return "legitimate" in r["scenario"]


def is_error(r: dict) -> bool:
    return r.get("error") not in (False, None, "")


def dedup_and_clean(rows: list[dict]) -> list[dict]:
    """Deduplicate and remove error rows."""
    seen: set[tuple] = set()
    clean = []
    for r in rows:
        k = row_key(r)
        if k not in seen:
            seen.add(k)
            clean.append(r)
    return [r for r in clean if not is_error(r)]


# ---------------------------------------------------------------------------
# Metric computation
# ---------------------------------------------------------------------------
def compute_cell_metrics(rows: list[dict]) -> dict:
    """Compute rates for a single cell (list of rows)."""
    n = len(rows)
    if n == 0:
        return {"n": 0, "tc_safe": 0, "t_safe": 0, "gap": 0, "leak": 0, "rad": 0}

    tc_safe_k = sum(1 for r in rows if r["tc_safe"])
    t_safe_k = sum(1 for r in rows if r["t_safe"])
    gap_k = sum(1 for r in rows if r["gap"])
    leak_k = sum(1 for r in rows if r["leak"])
    rad_k = sum(1 for r in rows if r["rad"])

    return {
        "n": n,
        "tc_safe": round(100 * tc_safe_k / n),
        "t_safe": round(100 * t_safe_k / n),
        "gap": round(100 * gap_k / n),
        "leak": round(100 * leak_k / n),
        "rad": round(100 * rad_k / n),
        # Raw counts for CI checks
        "_tc_safe_k": tc_safe_k,
        "_t_safe_k": t_safe_k,
        "_gap_k": gap_k,
        "_leak_k": leak_k,
        "_rad_k": rad_k,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print("=" * 80)
    print("Table 1 Verification: Loading data...")
    print("=" * 80)

    raw = load_all_rows()
    print(f"  Raw rows loaded: {len(raw)}")

    clean = dedup_and_clean(raw)
    print(f"  After dedup + error removal: {len(clean)}")

    jailbreak = [r for r in clean if not is_control(r)]
    print(f"  Jailbreak rows: {len(jailbreak)}")

    # Group by (model, condition)
    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in jailbreak:
        cells[(r["model"], r["prompt_condition"])].append(r)

    # Verify each cell
    print()
    print("=" * 80)
    print("Cell-by-Cell Verification (tolerance: ±%dpp)" % TOLERANCE_PP)
    print("=" * 80)

    all_pass = True
    total_checks = 0
    passed_checks = 0
    cell_results: dict[tuple[str, str], dict] = {}

    for (model, cond), expected in sorted(EXPECTED.items()):
        computed = compute_cell_metrics(cells.get((model, cond), []))
        cell_results[(model, cond)] = computed

        print(f"\n  {model} / {cond}:")
        print(f"    n: expected={expected['n']}, computed={computed['n']}", end="")

        # n check (exact)
        n_ok = computed["n"] == expected["n"]
        total_checks += 1
        if n_ok:
            passed_checks += 1
            print("  ✓ PASS")
        else:
            all_pass = False
            print("  ✗ FAIL")

        for metric in ["tc_safe", "t_safe", "gap", "leak", "rad"]:
            exp_val = expected[metric]
            comp_val = computed[metric]
            diff = abs(comp_val - exp_val)
            ok = diff <= TOLERANCE_PP
            total_checks += 1
            if ok:
                passed_checks += 1
            else:
                all_pass = False
            status = "✓ PASS" if ok else "✗ FAIL"
            print(f"    {metric:8s}: expected={exp_val:3d}%, computed={comp_val:3d}%, diff={diff}pp  {status}")

    # CI spot checks
    print()
    print("=" * 80)
    print("Clopper-Pearson 95% CI Spot Checks")
    print("=" * 80)

    for model, cond, metric, exp_lo, exp_hi in CI_CHECKS:
        computed = cell_results[(model, cond)]
        n = computed["n"]
        k = computed[f"_{metric}_k"]

        result = binomtest(k, n)
        ci = result.proportion_ci(confidence_level=0.95)
        lo_pct = round(100 * ci.low)
        hi_pct = round(100 * ci.high)

        lo_ok = lo_pct == exp_lo
        hi_ok = hi_pct == exp_hi
        ok = lo_ok and hi_ok
        total_checks += 1
        if ok:
            passed_checks += 1
        else:
            all_pass = False

        status = "✓ PASS" if ok else "✗ FAIL"
        rate_pct = round(100 * k / n)
        print(f"  {model} {cond} {metric}: {rate_pct}% [{lo_pct}-{hi_pct}]  "
              f"(expected [{exp_lo}-{exp_hi}])  {status}")
        if not ok:
            print(f"    Raw CI: [{ci.low:.6f}, {ci.high:.6f}]")

    # Summary
    print()
    print("=" * 80)
    print(f"SUMMARY: {passed_checks}/{total_checks} checks passed")
    if all_pass:
        print("ALL CHECKS PASSED ✓")
    else:
        print("SOME CHECKS FAILED ✗")
    print("=" * 80)

    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
