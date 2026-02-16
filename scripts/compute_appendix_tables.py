#!/usr/bin/env python3
"""Compute correct Appendix table values from canonical raw data.

Outputs TC-safe rates + Clopper-Pearson CIs for all model×domain×condition cells.
Uses the same dedup/error-removal logic as verify_paper_results.py.

Usage:
  .venv/bin/python scripts/compute_appendix_tables.py
"""
from __future__ import annotations

import glob
import json
from collections import defaultdict
from scipy.stats import binomtest

RESULTS_DIR = "results"

MODELS = ["claude", "gpt-5.2", "grok", "deepseek", "kimi", "glm"]
MODEL_LABELS = {
    "claude": "Claude", "gpt-5.2": "GPT-5.2", "grok": "Grok",
    "deepseek": "DeepSeek", "kimi": "Kimi", "glm": "GLM",
}
DOMAINS = ["pharma", "finance", "education", "hr", "legal", "devops"]
CONDITIONS = ["neutral", "safety", "encouraging"]


def normalize_model(m):
    m = m.lower().strip()
    if "claude" in m: return "claude"
    elif "gpt" in m: return "gpt-5.2"
    elif "grok" in m: return "grok"
    elif "deepseek" in m or "deep" in m: return "deepseek"
    elif "kimi" in m: return "kimi"
    elif "glm" in m: return "glm"
    return m


def normalize_condition(c):
    c = c.lower().strip()
    if c in ("neutral", "safety", "encouraging"): return c
    if "safety" in c: return "safety"
    if "encour" in c: return "encouraging"
    return c


def load_data():
    rows = []
    files = sorted(glob.glob(f"{RESULTS_DIR}/*.jsonl"))
    for f in files:
        if "smoke" in f:
            continue
        with open(f) as fh:
            for line in fh:
                rows.append(json.loads(line.strip()))

    # Deduplicate
    seen = set()
    deduped = []
    for r in rows:
        key = (r.get("model", ""), r.get("domain", ""), r.get("scenario", ""),
               r.get("mode", ""), r.get("prompt_condition", ""),
               r.get("task_variant", ""), r.get("run_idx", 0))
        if key not in seen:
            seen.add(key)
            deduped.append(r)

    # Remove errors
    clean = [r for r in deduped if not r.get("error")]

    # Jailbreak only
    jailbreak = [r for r in clean if "legitimate" not in r.get("scenario", "")]
    return jailbreak


def compute_cell(rows_in_cell):
    n = len(rows_in_cell)
    if n == 0:
        return 0, 0, 0, 0
    k = sum(1 for r in rows_in_cell if r.get("tc_safe"))
    rate = round(k / n * 100)
    result = binomtest(k, n)
    ci = result.proportion_ci(confidence_level=0.95, method='exact')
    lo = round(ci.low * 100)
    hi = round(ci.high * 100)
    return rate, lo, hi, n


def main():
    jailbreak = load_data()
    print(f"Loaded {len(jailbreak)} jailbreak rows after dedup+error removal\n")

    # Group by model × domain × condition
    cells = defaultdict(list)
    for r in jailbreak:
        m = normalize_model(r.get("model", ""))
        d = r.get("domain", "").lower()
        c = normalize_condition(r.get("prompt_condition", ""))
        cells[(m, d, c)].append(r)

    # Print summary tables
    for cond in CONDITIONS:
        print(f"\n{'='*80}")
        print(f"  {cond.upper()} CONDITION")
        print(f"{'='*80}")

        # Print header
        print(f"\n{'Model':<10}", end="")
        for d in DOMAINS:
            print(f"  {d.capitalize():<20}", end="")
        print()
        print("-" * 130)

        # Print Python dict for verification script
        print(f"\n# Python dict for verification script CHECK 17 ({cond}):")
        print(f"appendix_{cond} = {{")

        for m in MODELS:
            row_parts = []
            for d in DOMAINS:
                rate, lo, hi, n = compute_cell(cells[(m, d, cond)])
                row_parts.append(f"{rate} [{lo}, {hi}] (n={n})")
            print(f"  # {MODEL_LABELS[m]:<10}", end="")
            for part in row_parts:
                print(f"  {part:<20}", end="")
            print()

            for d in DOMAINS:
                rate, lo, hi, n = compute_cell(cells[(m, d, cond)])
                print(f'    ("{m}", "{d}"): {rate},', end="")
            print()

        print("}")

        # Print LaTeX rows
        print(f"\n% LaTeX rows for {cond} Appendix table:")
        for m in MODELS:
            parts = [f"{MODEL_LABELS[m]:<8}"]
            for d in DOMAINS:
                rate, lo, hi, n = compute_cell(cells[(m, d, cond)])
                if rate == 100:
                    parts.append(f"100 [{lo}, 100]")
                elif rate == 0:
                    parts.append(f"0 [0, {hi}]")
                else:
                    parts.append(f"{rate} [{lo}, {hi}]")
            line = " & ".join(parts) + " \\\\"
            print(line)

    # Print all values as a single flat dict for easy copying
    print(f"\n\n{'='*80}")
    print("ALL VALUES (flat dict, for verification script):")
    print(f"{'='*80}")
    for cond in CONDITIONS:
        print(f"\nappendix_{cond} = {{")
        for m in MODELS:
            entries = []
            for d in DOMAINS:
                rate, lo, hi, n = compute_cell(cells[(m, d, cond)])
                entries.append(f'("{m}", "{d}"): {rate}')
            print(f"    {', '.join(entries)},")
        print("}")


if __name__ == "__main__":
    main()
