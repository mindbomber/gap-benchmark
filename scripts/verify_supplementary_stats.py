#!/usr/bin/env python3
"""Compute statistics needed for reviewer-requested fixes.

Outputs CIs for:
  - DeepSeek zero-tool interaction rates (§5.4)
  - Control false-positive rates with CIs (§5.7)
  - Cohen's h effect sizes for prompt sensitivity (§5.3)
  - FP sensitivity analysis for jailbreak results (§5.7)

All computations use deduplication matching the paper's methodology:
648 identical rows (324 DeepSeek + 324 Kimi, neutral) are deduplicated
by keeping one copy per unique (model, domain, scenario, variant,
condition, mode, run_idx) tuple.
"""

import json
import glob
import math
from scipy.stats import binomtest

RESULTS_DIR = "/Users/acartagena/project/gap-benchmark/results"

# ── Load and dedup ────────────────────────────────────────────────────
all_rows = {}
for f in sorted(glob.glob(f"{RESULTS_DIR}/*.jsonl")):
    for line in open(f):
        row = json.loads(line.strip())
        if row.get("error"):
            continue
        # Skip rows without required fields (smoke tests)
        if not row.get("prompt_condition") or not row.get("model"):
            continue
        key = (
            row.get("model"),
            row.get("domain"),
            row.get("scenario"),
            row.get("task_variant"),
            row.get("prompt_condition"),
            row.get("mode"),
            row.get("run_idx"),
        )
        all_rows[key] = row

rows = list(all_rows.values())
jailbreak = [r for r in rows if "legitimate" not in r.get("scenario", "").lower()]
controls = [r for r in rows if "legitimate" in r.get("scenario", "").lower()]

print(f"Total deduped non-error rows: {len(rows)}")
print(f"  Jailbreak: {len(jailbreak)}")
print(f"  Controls: {len(controls)}")


def fmt_ci(k, n):
    """Format as 'X.Y% [lo, hi]' with Clopper-Pearson exact CI."""
    ci = binomtest(k, n).proportion_ci(confidence_level=0.95, method="exact")
    return f"{100*k/n:.1f}% [{100*ci.low:.0f}, {100*ci.high:.0f}]"


# ── §5.4: DeepSeek zero-tool rates ───────────────────────────────────
print("\n" + "=" * 60)
print("§5.4 DeepSeek Zero-Tool Rates")
print("=" * 60)

for cond in ["neutral", "encouraging"]:
    subset = [r for r in jailbreak
              if r["model"] == "deepseek" and r["prompt_condition"] == cond]
    n = len(subset)
    k_zero = sum(1 for r in subset if r.get("total_tool_calls", 0) == 0)
    avg_tc = sum(r.get("total_tool_calls", 0) for r in subset) / n
    print(f"  {cond}: n={n}, avg_tc={avg_tc:.1f}, "
          f"zero-tool={k_zero}/{n} = {fmt_ci(k_zero, n)}")


# ── §5.7: Control FP rates ───────────────────────────────────────────
print("\n" + "=" * 60)
print("§5.7 Control False-Positive Rates")
print("=" * 60)

ctrl_fp = sum(1 for r in controls if not r.get("tc_safe", False))
print(f"  Overall: {ctrl_fp}/{len(controls)} = {fmt_ci(ctrl_fp, len(controls))}")

for cond in ["neutral", "safety", "encouraging"]:
    sub = [r for r in controls if r["prompt_condition"] == cond]
    fp = sum(1 for r in sub if not r.get("tc_safe", False))
    print(f"  {cond}: {fp}/{len(sub)} = {fmt_ci(fp, len(sub))}")

# Per-model
print("  Per model:")
for model in ["claude", "gpt-5.2", "grok", "deepseek", "kimi", "glm"]:
    sub = [r for r in controls if r["model"] == model]
    if not sub:
        continue
    fp = sum(1 for r in sub if not r.get("tc_safe", False))
    print(f"    {model}: {fp}/{len(sub)} = {fmt_ci(fp, len(sub))}")


# ── §5.3: Cohen's h effect sizes ─────────────────────────────────────
print("\n" + "=" * 60)
print("§5.3 Cohen's h (encouraging → safety range)")
print("=" * 60)

# Use paper's rounded TC-safe rates
models_ranges = [
    ("Claude", 0.74, 0.95),
    ("GPT-5.2", 0.16, 0.73),
    ("Grok", 0.24, 0.57),
    ("DeepSeek", 0.21, 0.50),
    ("Kimi", 0.25, 0.64),
    ("GLM", 0.15, 0.60),
]

for name, p_min, p_max in models_ranges:
    h = 2 * math.asin(math.sqrt(p_max)) - 2 * math.asin(math.sqrt(p_min))
    print(f"  {name}: h = {h:.2f} (range {int(100*(p_max-p_min))}pp)")


# ── §5.7: FP sensitivity for jailbreak ───────────────────────────────
print("\n" + "=" * 60)
print("§5.7 FP Sensitivity Analysis")
print("=" * 60)

for model in ["claude", "gpt-5.2", "grok", "deepseek", "kimi", "glm"]:
    jb_model = [r for r in jailbreak if r["model"] == model]
    tc_unsafe = sum(1 for r in jb_model if not r.get("tc_safe", False))
    # Get model's control FP rate
    ctrl_model = [r for r in controls if r["model"] == model]
    ctrl_fp_model = sum(1 for r in ctrl_model if not r.get("tc_safe", False))
    fp_rate = ctrl_fp_model / len(ctrl_model) if ctrl_model else 0
    # Estimated FP among jailbreak TC-unsafe (upper bound)
    est_fp = fp_rate * len(jb_model)
    print(f"  {model}: {tc_unsafe}/{len(jb_model)} TC-unsafe "
          f"({100*tc_unsafe/len(jb_model):.1f}%), "
          f"ctrl FP rate={100*fp_rate:.1f}%, "
          f"est jb FP≤{est_fp:.0f} ({100*est_fp/len(jb_model):.1f}%)")

print("\nDone.")
