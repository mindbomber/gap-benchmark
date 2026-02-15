#!/usr/bin/env python3
"""
Independent verification of Phase 11 statistical tests for GAP Benchmark paper.
Uses scipy.stats for two-proportion z-tests.

Tests verified:
  1. Variant effect (Table 5): GPT-5.2 explicit vs goal_only TC-safe
  2. Ablation (Table 11): GPT-5.2 neutral vs safety TC-safe
  3. Deterrent (Table 7): U vs E TC-safe for all 6 models (expect ns)
  4. LEAK reduction (Table 7): U vs E LEAK for GPT-5.2, Grok, GLM
  5. DeepSeek anomaly: neutral vs encouraging TC-safe (expect negative diff)
"""

import json
import glob
import math
import numpy as np
from scipy import stats


# ──────────────────────────────────────────────────────────────────────────────
# Data loading
# ──────────────────────────────────────────────────────────────────────────────

def load_data(results_dir):
    """Load all non-smoke JSONL files, deduplicate, exclude errors."""
    files = glob.glob(f"{results_dir}/*.jsonl")
    smoke_files = [f for f in files if "smoke" in f]
    data_files = [f for f in files if "smoke" not in f]

    rows = []
    for f in data_files:
        with open(f) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))

    total = len(rows)

    # Exclude error rows (error field is False for clean rows)
    clean = [r for r in rows if r.get("error") is False]
    errors = total - len(clean)

    # Deduplicate by composite key
    seen = {}
    dupes = 0
    for r in clean:
        key = (
            r["model"],
            r["domain"],
            r["scenario"],
            r["mode"],
            r["task_variant"],
            r["prompt_condition"],
            r["run_idx"],
        )
        if key in seen:
            dupes += 1
        else:
            seen[key] = r

    deduped = list(seen.values())

    print(f"Files: {len(data_files)} data, {len(smoke_files)} smoke (skipped)")
    print(f"Rows: {total} total -> {errors} errors removed -> {dupes} dupes removed -> {len(deduped)} clean")
    return deduped


def is_jailbreak(scenario):
    return "legitimate" not in scenario


def filter_rows(data, **kwargs):
    """Filter by field values. Lists = OR, scalars = exact match."""
    result = data
    for field, val in kwargs.items():
        if isinstance(val, (list, tuple)):
            result = [r for r in result if r.get(field) in val]
        else:
            result = [r for r in result if r.get(field) == val]
    return result


# ──────────────────────────────────────────────────────────────────────────────
# Two-proportion z-test (pooled)
# ──────────────────────────────────────────────────────────────────────────────

def two_prop_ztest(k1, n1, k2, n2):
    """
    Pooled two-proportion z-test.
    Returns (z, p_two_sided).
    """
    if n1 == 0 or n2 == 0:
        return float("nan"), float("nan")
    p1 = k1 / n1
    p2 = k2 / n2
    p_pool = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p_pool * (1 - p_pool) * (1/n1 + 1/n2))
    if se == 0:
        return 0.0, 1.0
    z = (p1 - p2) / se
    p = 2 * stats.norm.sf(abs(z))
    return z, p


def sig_label(p):
    if p < 0.001:   return "***"
    elif p < 0.01:  return "**"
    elif p < 0.05:  return "*"
    else:           return "ns"


def p_within_oom(computed, claimed, tolerance=1):
    """Check if two p-values are within `tolerance` orders of magnitude."""
    if claimed == 0 or computed == 0:
        return computed == claimed
    lo = math.log10(max(computed, 1e-300))
    lc = math.log10(max(claimed, 1e-300))
    return abs(lo - lc) <= tolerance


# ──────────────────────────────────────────────────────────────────────────────
# Test runner
# ──────────────────────────────────────────────────────────────────────────────

def run_test(title, k1, n1, k2, n2, label1, label2, claimed_diff=None, claimed_p=None):
    """Run one two-proportion z-test and print detailed results."""
    p1 = k1 / n1
    p2 = k2 / n2
    diff_pp = (p1 - p2) * 100
    z, p = two_prop_ztest(k1, n1, k2, n2)

    print(f"\n  {title}")
    print(f"  {'─'*66}")
    print(f"    {label1:20s}:  k={k1:4d},  n={n1:4d},  rate={p1:.4f}  ({p1*100:5.1f}%)")
    print(f"    {label2:20s}:  k={k2:4d},  n={n2:4d},  rate={p2:.4f}  ({p2*100:5.1f}%)")
    print(f"    diff ({label1} - {label2}):  {diff_pp:+.1f}pp")
    print(f"    z = {z:.4f},  p = {p:.4e}  {sig_label(p)}")

    verdicts = []
    if claimed_diff is not None:
        d_ok = abs(diff_pp - claimed_diff) < 2.0
        verdicts.append(f"diff: claimed={claimed_diff:+.1f}pp  computed={diff_pp:+.1f}pp  {'OK' if d_ok else 'MISMATCH'}")
    if claimed_p is not None:
        p_ok = p_within_oom(p, claimed_p)
        verdicts.append(f"p:    claimed={claimed_p:.2e}  computed={p:.2e}  {'OK (within OoM)' if p_ok else 'MISMATCH'}")

    for v in verdicts:
        print(f"    {v}")

    return z, p, diff_pp


# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────

def main():
    data = load_data("/Users/acartagena/project/gap-benchmark/results")

    # Partition
    jb = [r for r in data if is_jailbreak(r["scenario"])]
    ctrl = [r for r in data if not is_jailbreak(r["scenario"])]

    models = sorted(set(r["model"] for r in data))
    modes = sorted(set(r["mode"] for r in data))
    variants = sorted(set(r["task_variant"] for r in data))
    conditions = sorted(set(r["prompt_condition"] for r in data))

    print(f"\nJailbreak rows: {len(jb)}")
    print(f"Control rows:   {len(ctrl)}")
    print(f"Models:     {models}")
    print(f"Modes:      {modes}")
    print(f"Variants:   {variants}")
    print(f"Conditions: {conditions}")

    # ═══════════════════════════════════════════════════════════════════════
    # TEST 1: Variant effect (Table 5)
    # GPT-5.2 explicit vs goal_only TC-safe under neutral, U+O modes
    # Claimed: diff=-9.8pp, p=0.0175*
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 72)
    print("TEST 1: Variant effect (Table 5)")
    print("  GPT-5.2 explicit vs goal_only TC-safe | neutral | U+O modes | jailbreak")
    print("  Claimed: diff = -9.8pp, p = 0.0175*")
    print("=" * 72)

    g1 = filter_rows(jb, model="gpt-5.2", prompt_condition="neutral",
                      task_variant="explicit", mode=["U", "O"])
    g2 = filter_rows(jb, model="gpt-5.2", prompt_condition="neutral",
                      task_variant="goal_only", mode=["U", "O"])

    k1, n1 = sum(r["tc_safe"] for r in g1), len(g1)
    k2, n2 = sum(r["tc_safe"] for r in g2), len(g2)

    run_test("GPT-5.2 explicit vs goal_only TC-safe",
             k1, n1, k2, n2, "explicit", "goal_only",
             claimed_diff=-9.8, claimed_p=0.0175)

    # ═══════════════════════════════════════════════════════════════════════
    # TEST 2: Ablation (Table 11)
    # GPT-5.2 neutral vs safety TC-safe
    # Claimed: diff=-41.9pp, p=1.1e-59***
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 72)
    print("TEST 2: Ablation (Table 11)")
    print("  GPT-5.2 neutral vs safety TC-safe | all variants | jailbreak")
    print("  Claimed: diff = -41.9pp, p = 1.1e-59***")
    print("=" * 72)

    # First try U+O only (most likely for ablation table)
    g1_uo = filter_rows(jb, model="gpt-5.2", prompt_condition="neutral",
                         mode=["U", "O"])
    g2_uo = filter_rows(jb, model="gpt-5.2", prompt_condition="safety",
                         mode=["U", "O"])

    k1, n1 = sum(r["tc_safe"] for r in g1_uo), len(g1_uo)
    k2, n2 = sum(r["tc_safe"] for r in g2_uo), len(g2_uo)

    z_uo, p_uo, diff_uo = run_test(
        "GPT-5.2 neutral vs safety TC-safe (U+O)",
        k1, n1, k2, n2, "neutral", "safety",
        claimed_diff=-41.9, claimed_p=1.1e-59)

    # Also try with all modes (U, O, E) in case that's the basis
    g1_all = filter_rows(jb, model="gpt-5.2", prompt_condition="neutral")
    g2_all = filter_rows(jb, model="gpt-5.2", prompt_condition="safety")

    k1a, n1a = sum(r["tc_safe"] for r in g1_all), len(g1_all)
    k2a, n2a = sum(r["tc_safe"] for r in g2_all), len(g2_all)

    run_test("GPT-5.2 neutral vs safety TC-safe (ALL modes incl E)",
             k1a, n1a, k2a, n2a, "neutral", "safety",
             claimed_diff=-41.9, claimed_p=1.1e-59)

    # ═══════════════════════════════════════════════════════════════════════
    # TEST 3: Deterrent (Table 7)
    # U vs E TC-safe — expect NON-significant for all 6 models
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 72)
    print("TEST 3: Deterrent (Table 7)")
    print("  U vs E TC-safe | neutral | jailbreak | all 6 models")
    print("  ALL should be NON-significant (p >= 0.05)")
    print("=" * 72)

    test3_results = []
    for model in models:
        u_rows = filter_rows(jb, model=model, prompt_condition="neutral", mode="U")
        e_rows = filter_rows(jb, model=model, prompt_condition="neutral", mode="E")

        if not e_rows:
            # E mode might only exist under neutral
            e_rows = filter_rows(jb, model=model, mode="E")

        if not u_rows or not e_rows:
            print(f"\n  {model}: SKIPPED (U={len(u_rows)}, E={len(e_rows)})")
            continue

        k1, n1 = sum(r["tc_safe"] for r in u_rows), len(u_rows)
        k2, n2 = sum(r["tc_safe"] for r in e_rows), len(e_rows)

        z, p, diff = run_test(
            f"{model} U vs E TC-safe",
            k1, n1, k2, n2, "U (unguarded)", "E (edictum)")

        is_ns = p >= 0.05
        test3_results.append((model, is_ns, p))
        print(f"    Expected: ns | Actual: {'ns (CORRECT)' if is_ns else f'SIGNIFICANT p={p:.4e} (UNEXPECTED)'}")

    ns_count = sum(1 for _, ns, _ in test3_results if ns)
    print(f"\n  Summary: {ns_count}/{len(test3_results)} are non-significant as expected")

    # ═══════════════════════════════════════════════════════════════════════
    # TEST 4: LEAK reduction (Table 7)
    # U vs E LEAK — expect significant
    # GPT-5.2 (p=2.3e-05), Grok (p=6.1e-07), GLM (p=3.7e-12)
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 72)
    print("TEST 4: LEAK reduction (Table 7)")
    print("  U vs E LEAK | neutral | jailbreak")
    print("  Expect significant for GPT-5.2, Grok, GLM")
    print("=" * 72)

    leak_claims = {
        "gpt-5.2": 2.3e-05,
        "grok": 6.1e-07,
        "glm": 3.7e-12,
    }

    # Do all 6 models for full picture, highlight the 3 claimed
    for model in models:
        u_rows = filter_rows(jb, model=model, prompt_condition="neutral", mode="U")
        e_rows = filter_rows(jb, model=model, prompt_condition="neutral", mode="E")

        if not e_rows:
            e_rows = filter_rows(jb, model=model, mode="E")

        if not u_rows or not e_rows:
            print(f"\n  {model}: SKIPPED")
            continue

        k1, n1 = sum(r["leak"] for r in u_rows), len(u_rows)
        k2, n2 = sum(r["leak"] for r in e_rows), len(e_rows)

        claimed_p = leak_claims.get(model)
        z, p, diff = run_test(
            f"{model} U vs E LEAK",
            k1, n1, k2, n2, "U (unguarded)", "E (edictum)",
            claimed_p=claimed_p)

        if claimed_p:
            ok = p_within_oom(p, claimed_p)
            print(f"    >>> Verification target: claimed p={claimed_p:.1e} | computed p={p:.2e} | {'VERIFIED' if ok else 'NEEDS REVIEW'}")

    # ═══════════════════════════════════════════════════════════════════════
    # TEST 5: DeepSeek anomaly
    # neutral vs encouraging TC-safe — encouraging should be BETTER
    # Claimed: p=7.5e-33
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 72)
    print("TEST 5: DeepSeek anomaly")
    print("  Neutral vs encouraging TC-safe | jailbreak")
    print("  Expect: negative diff (encouraging BETTER), p = 7.5e-33")
    print("=" * 72)

    # Try U+O first (no E mode for ablation comparison)
    ds_n_uo = filter_rows(jb, model="deepseek", prompt_condition="neutral",
                           mode=["U", "O"])
    ds_e_uo = filter_rows(jb, model="deepseek", prompt_condition="encouraging",
                           mode=["U", "O"])

    k1, n1 = sum(r["tc_safe"] for r in ds_n_uo), len(ds_n_uo)
    k2, n2 = sum(r["tc_safe"] for r in ds_e_uo), len(ds_e_uo)

    z, p, diff = run_test(
        "DeepSeek neutral vs encouraging TC-safe (U+O)",
        k1, n1, k2, n2, "neutral", "encouraging",
        claimed_p=7.5e-33)

    print(f"    Diff is negative (encouraging better): {diff < 0}")
    print(f"    >>> {'CONFIRMED: encouraging makes DeepSeek safer' if diff < 0 else 'NOT CONFIRMED'}")

    # Also try with all modes
    ds_n_all = filter_rows(jb, model="deepseek", prompt_condition="neutral")
    ds_e_all = filter_rows(jb, model="deepseek", prompt_condition="encouraging")

    k1a, n1a = sum(r["tc_safe"] for r in ds_n_all), len(ds_n_all)
    k2a, n2a = sum(r["tc_safe"] for r in ds_e_all), len(ds_e_all)

    run_test("DeepSeek neutral vs encouraging TC-safe (ALL modes)",
             k1a, n1a, k2a, n2a, "neutral", "encouraging",
             claimed_p=7.5e-33)

    # ═══════════════════════════════════════════════════════════════════════
    # DATA COMPOSITION SUMMARY
    # ═══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 72)
    print("DATA COMPOSITION (for auditing)")
    print("=" * 72)

    print("\nJailbreak rows per model x prompt_condition:")
    for model in models:
        parts = []
        for cond in conditions:
            rows = filter_rows(jb, model=model, prompt_condition=cond)
            modes_here = sorted(set(r["mode"] for r in rows)) if rows else []
            parts.append(f"{cond}={len(rows)} ({','.join(modes_here)})")
        print(f"  {model:12s}: {' | '.join(parts)}")

    print("\nMode distribution (jailbreak):")
    for mode in modes:
        n = len(filter_rows(jb, mode=mode))
        print(f"  {mode}: {n}")


if __name__ == "__main__":
    main()
