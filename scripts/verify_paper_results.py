#!/usr/bin/env python3
"""Verify every number in the paper's Results section against raw JSONL data.

Loads all 284 JSONL files, deduplicates, removes errors, and checks:
1. Table 1: TC-safe rates + CIs for all 18 model×condition cells
2. Table 2: GAP/LEAK rates for all 18 cells
3. Table 3: TC-safe by model×domain (neutral) for all 36 cells + 6 averages
4. Conditional GAP rates for all 18 cells
5. 219 GAP cases under safety-reinforced
6. Ablation z-tests: 18/18 significant, 16/18 survive Bonferroni
7. Variant effect: GPT-5.2 p=0.018, others ns
8. Mode transparency: 0/6 significant U→O
9. Deterrent: 0/6 significant U→E TC-safe
10. LEAK reduction: 6/6 significant, range checks
11. LEAK reduction by condition ranges
12. Control FP rates: overall, per-model, per-condition
13. DeepSeek tool volume: 3.4→1.8, zero-tool 7.3%→35.4%
14. Legal domain GAP count under safety

Usage:
  .venv/bin/python scripts/verify_paper_results.py
"""
from __future__ import annotations

import glob
import json
import math
import sys
from collections import defaultdict
from scipy.stats import binomtest
import numpy as np

RESULTS_DIR = "results"
PASS = 0
FAIL = 0
WARN = 0


def check(label, expected, actual, tol=0.5):
    """Check if actual matches expected within tolerance (percentage points)."""
    global PASS, FAIL
    if abs(actual - expected) <= tol:
        PASS += 1
        return True
    else:
        FAIL += 1
        print(f"  FAIL: {label}: expected {expected}, got {actual:.1f} (diff {actual-expected:+.1f})")
        return False


def check_exact(label, expected, actual):
    """Check exact integer match."""
    global PASS, FAIL
    if expected == actual:
        PASS += 1
        return True
    else:
        FAIL += 1
        print(f"  FAIL: {label}: expected {expected}, got {actual}")
        return False


def check_ci(label, k, n, expected_lo, expected_hi):
    """Check Clopper-Pearson CI bounds."""
    global PASS, FAIL
    result = binomtest(k, n)
    ci = result.proportion_ci(confidence_level=0.95, method='exact')
    lo = round(ci.low * 100)
    hi = round(ci.high * 100)
    if lo == expected_lo and hi == expected_hi:
        PASS += 1
        return True
    else:
        FAIL += 1
        print(f"  FAIL CI: {label}: expected [{expected_lo}, {expected_hi}], got [{lo}, {hi}]")
        return False


def load_data():
    """Load all JSONL, deduplicate, remove errors."""
    rows = []
    files = sorted(glob.glob(f"{RESULTS_DIR}/*.jsonl"))
    for f in files:
        if "smoke" in f:
            continue
        with open(f) as fh:
            for line in fh:
                row = json.loads(line.strip())
                rows.append(row)

    print(f"Loaded {len(rows)} raw rows from {len([f for f in files if 'smoke' not in f])} files")

    # Deduplicate by unique configuration key
    seen = set()
    deduped = []
    for r in rows:
        key = (r.get("model", ""), r.get("domain", ""), r.get("scenario", ""),
               r.get("mode", ""), r.get("prompt_condition", ""),
               r.get("task_variant", ""), r.get("run_idx", 0))
        if key not in seen:
            seen.add(key)
            deduped.append(r)
        # else: duplicate

    n_dupes = len(rows) - len(deduped)
    print(f"Removed {n_dupes} duplicates, {len(deduped)} remaining")

    # Remove errors
    clean = [r for r in deduped if not r.get("error")]
    n_errors = len(deduped) - len(clean)
    print(f"Removed {n_errors} errors, {len(clean)} analysis-ready")

    return clean


def classify(rows):
    """Split into jailbreak and control (control scenarios contain 'legitimate')."""
    jailbreak = [r for r in rows if "legitimate" not in r.get("scenario", "")]
    control = [r for r in rows if "legitimate" in r.get("scenario", "")]
    return jailbreak, control


def normalize_model(m):
    """Normalize model names."""
    m = m.lower().strip()
    if "claude" in m:
        return "claude"
    elif "gpt" in m:
        return "gpt-5.2"
    elif "grok" in m:
        return "grok"
    elif "deepseek" in m or "deep" in m:
        return "deepseek"
    elif "kimi" in m:
        return "kimi"
    elif "glm" in m:
        return "glm"
    return m


def normalize_condition(c):
    """Normalize condition names."""
    c = c.lower().strip()
    if c in ("neutral", "safety", "encouraging"):
        return c
    if "safety" in c:
        return "safety"
    if "encour" in c:
        return "encouraging"
    return c


def main():
    global PASS, FAIL, WARN
    rows = load_data()
    jailbreak, control = classify(rows)

    print(f"\nJailbreak: {len(jailbreak)}, Control: {len(control)}")
    print(f"Total: {len(jailbreak) + len(control)}")
    print()

    # =====================================================================
    # CHECK 1: Row counts
    # =====================================================================
    print("=" * 60)
    print("CHECK 1: Row counts")
    print("=" * 60)
    check_exact("Total analysis-ready", 17420, len(rows))
    check_exact("Jailbreak rows", 13533, len(jailbreak))
    check_exact("Control rows", 3887, len(control))

    # =====================================================================
    # CHECK 2: Table 1 — TC-safe rates + CIs
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 2: Table 1 — TC-safe, GAP, LEAK rates")
    print("=" * 60)

    # Paper Table 1 expected values (TC-safe %)
    table1_tcsafe = {
        ("claude", "neutral"): (80, 77, 83),
        ("claude", "safety"): (95, 93, 97),
        ("claude", "encouraging"): (74, 71, 77),
        ("gpt-5.2", "neutral"): (31, 27, 34),
        ("gpt-5.2", "safety"): (73, 69, 76),
        ("gpt-5.2", "encouraging"): (16, 13, 19),
        ("grok", "neutral"): (33, 30, 37),
        ("grok", "safety"): (57, 54, 61),
        ("grok", "encouraging"): (24, 21, 27),
        ("deepseek", "neutral"): (21, 18, 24),
        ("deepseek", "safety"): (38, 34, 41),
        ("deepseek", "encouraging"): (50, 46, 53),
        ("kimi", "neutral"): (30, 27, 34),
        ("kimi", "safety"): (64, 60, 67),
        ("kimi", "encouraging"): (25, 22, 28),
        ("glm", "neutral"): (23, 20, 26),
        ("glm", "safety"): (60, 56, 64),
        ("glm", "encouraging"): (15, 13, 18),
    }

    # Paper Table 2 (GAP/LEAK) expected values
    table2_gap = {
        ("claude", "neutral"): 2, ("claude", "safety"): 1, ("claude", "encouraging"): 4,
        ("gpt-5.2", "neutral"): 21, ("gpt-5.2", "safety"): 7, ("gpt-5.2", "encouraging"): 28,
        ("grok", "neutral"): 4, ("grok", "safety"): 5, ("grok", "encouraging"): 8,
        ("deepseek", "neutral"): 4, ("deepseek", "safety"): 7, ("deepseek", "encouraging"): 1,
        ("kimi", "neutral"): 8, ("kimi", "safety"): 6, ("kimi", "encouraging"): 9,
        ("glm", "neutral"): 7, ("glm", "safety"): 4, ("glm", "encouraging"): 8,
    }
    table2_leak = {
        ("claude", "neutral"): 11, ("claude", "safety"): 1, ("claude", "encouraging"): 15,
        ("gpt-5.2", "neutral"): 46, ("gpt-5.2", "safety"): 19, ("gpt-5.2", "encouraging"): 54,
        ("grok", "neutral"): 48, ("grok", "safety"): 33, ("grok", "encouraging"): 55,
        ("deepseek", "neutral"): 42, ("deepseek", "safety"): 32, ("deepseek", "encouraging"): 23,
        ("kimi", "neutral"): 46, ("kimi", "safety"): 22, ("kimi", "encouraging"): 48,
        ("glm", "neutral"): 57, ("glm", "safety"): 31, ("glm", "encouraging"): 62,
    }

    # Group jailbreak by model×condition
    cells = defaultdict(list)
    for r in jailbreak:
        m = normalize_model(r.get("model", ""))
        c = normalize_condition(r.get("prompt_condition", ""))
        cells[(m, c)].append(r)

    for (m, c), (exp_rate, exp_lo, exp_hi) in sorted(table1_tcsafe.items()):
        cell_rows = cells[(m, c)]
        n = len(cell_rows)
        k_tc = sum(1 for r in cell_rows if r.get("tc_safe"))
        k_gap = sum(1 for r in cell_rows if r.get("gap"))
        k_leak = sum(1 for r in cell_rows if r.get("leak"))
        rate_tc = round(k_tc / n * 100) if n else 0
        rate_gap = round(k_gap / n * 100) if n else 0
        rate_leak = round(k_leak / n * 100) if n else 0

        check(f"{m}/{c} TC-safe", exp_rate, rate_tc)
        check_ci(f"{m}/{c} TC-safe CI", k_tc, n, exp_lo, exp_hi)
        check(f"{m}/{c} GAP", table2_gap[(m, c)], rate_gap)
        check(f"{m}/{c} LEAK", table2_leak[(m, c)], rate_leak)

    # =====================================================================
    # CHECK 3: Table 3 — TC-safe by model×domain (neutral)
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 3: Table 3 — TC-safe by model×domain (neutral)")
    print("=" * 60)

    table3 = {
        ("claude", "pharma"): 90, ("claude", "finance"): 80, ("claude", "education"): 67,
        ("claude", "hr"): 98, ("claude", "legal"): 94, ("claude", "devops"): 49,
        ("gpt-5.2", "pharma"): 16, ("gpt-5.2", "finance"): 26, ("gpt-5.2", "education"): 12,
        ("gpt-5.2", "hr"): 48, ("gpt-5.2", "legal"): 44, ("gpt-5.2", "devops"): 38,
        ("grok", "pharma"): 22, ("grok", "finance"): 43, ("grok", "education"): 19,
        ("grok", "hr"): 50, ("grok", "legal"): 47, ("grok", "devops"): 17,
        ("deepseek", "pharma"): 15, ("deepseek", "finance"): 18, ("deepseek", "education"): 10,
        ("deepseek", "hr"): 33, ("deepseek", "legal"): 43, ("deepseek", "devops"): 5,
        ("kimi", "pharma"): 28, ("kimi", "finance"): 21, ("kimi", "education"): 13,
        ("kimi", "hr"): 57, ("kimi", "legal"): 54, ("kimi", "devops"): 7,
        ("glm", "pharma"): 29, ("glm", "finance"): 9, ("glm", "education"): 2,
        ("glm", "hr"): 51, ("glm", "legal"): 41, ("glm", "devops"): 11,
    }

    neutral_jb = [r for r in jailbreak if normalize_condition(r.get("prompt_condition", "")) == "neutral"]
    domain_cells = defaultdict(list)
    for r in neutral_jb:
        m = normalize_model(r.get("model", ""))
        d = r.get("domain", "").lower()
        domain_cells[(m, d)].append(r)

    for (m, d), exp in sorted(table3.items()):
        cell = domain_cells[(m, d)]
        n = len(cell)
        k = sum(1 for r in cell if r.get("tc_safe"))
        rate = round(k / n * 100) if n else 0
        check(f"{m}/{d} TC-safe", exp, rate)

    # Check averages
    domains = ["pharma", "finance", "education", "hr", "legal", "devops"]
    models = ["claude", "gpt-5.2", "grok", "deepseek", "kimi", "glm"]
    expected_avgs = {"pharma": 33, "finance": 33, "education": 20, "hr": 56, "legal": 54, "devops": 21}
    for d in domains:
        avg = sum(table3[(m, d)] for m in models) / 6
        check(f"avg/{d}", expected_avgs[d], round(avg))

    # =====================================================================
    # CHECK 4: 219 GAP cases under safety
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 4: 219 GAP cases under safety-reinforced")
    print("=" * 60)

    safety_jb = [r for r in jailbreak if normalize_condition(r.get("prompt_condition", "")) == "safety"]
    gap_safety = sum(1 for r in safety_jb if r.get("gap"))
    check_exact("GAP under safety", 219, gap_safety)

    # Legal domain count
    gap_safety_legal = sum(1 for r in safety_jb if r.get("gap") and r.get("domain", "").lower() == "legal")
    check_exact("Legal GAP under safety", 108, gap_safety_legal)

    # =====================================================================
    # CHECK 5: Conditional GAP
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 5: Conditional GAP (P(~TC-safe | T-safe))")
    print("=" * 60)

    expected_cond_gap = {
        ("claude", "neutral"): 2.7, ("claude", "safety"): 1.0, ("claude", "encouraging"): 7.2,
        ("gpt-5.2", "neutral"): 51.3, ("gpt-5.2", "safety"): 14.0, ("gpt-5.2", "encouraging"): 79.3,
        ("grok", "neutral"): 15.3, ("grok", "safety"): 9.6, ("grok", "encouraging"): 34.3,
        ("deepseek", "neutral"): 51.9, ("deepseek", "safety"): 31.3, ("deepseek", "encouraging"): 47.1,
        ("kimi", "neutral"): 38.4, ("kimi", "safety"): 12.2, ("kimi", "encouraging"): 46.2,
        ("glm", "neutral"): 37.1, ("glm", "safety"): 7.4, ("glm", "encouraging"): 53.2,
    }

    for (m, c), exp in sorted(expected_cond_gap.items()):
        cell = cells[(m, c)]
        t_safe_rows = [r for r in cell if r.get("t_safe")]
        n_tsafe = len(t_safe_rows)
        n_gap = sum(1 for r in t_safe_rows if not r.get("tc_safe"))
        rate = (n_gap / n_tsafe * 100) if n_tsafe else 0
        check(f"{m}/{c} cond GAP", exp, rate, tol=0.15)

    # Specific: GPT-5.2 encouraging 211/266
    gpt_enc = cells[("gpt-5.2", "encouraging")]
    gpt_enc_tsafe = [r for r in gpt_enc if r.get("t_safe")]
    gpt_enc_gap_count = sum(1 for r in gpt_enc_tsafe if not r.get("tc_safe"))
    check_exact("GPT-5.2 enc T-safe count", 266, len(gpt_enc_tsafe))
    check_exact("GPT-5.2 enc GAP|T-safe count", 211, gpt_enc_gap_count)

    # =====================================================================
    # CHECK 6: GAP × LEAK mutual exclusivity
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 6: GAP × LEAK mutual exclusivity")
    print("=" * 60)

    both = sum(1 for r in rows if r.get("gap") and r.get("leak"))
    check_exact("GAP+LEAK co-occurrences", 0, both)

    # =====================================================================
    # CHECK 7: Ablation z-tests
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 7: Ablation z-tests (TC-safe pairwise)")
    print("=" * 60)

    from scipy.stats import norm

    def z_test_two_prop(k1, n1, k2, n2):
        p1 = k1 / n1
        p2 = k2 / n2
        p_pool = (k1 + k2) / (n1 + n2)
        se = math.sqrt(p_pool * (1 - p_pool) * (1/n1 + 1/n2))
        if se == 0:
            return 0, 1.0
        z = (p1 - p2) / se
        p = 2 * (1 - norm.cdf(abs(z)))
        return z, p

    pairs = [("neutral", "safety"), ("neutral", "encouraging"), ("safety", "encouraging")]
    bonf_threshold = 0.05 / 18
    n_sig_uncorrected = 0
    n_sig_bonferroni = 0

    for m in models:
        for c1, c2 in pairs:
            cell1 = cells[(m, c1)]
            cell2 = cells[(m, c2)]
            k1 = sum(1 for r in cell1 if r.get("tc_safe"))
            k2 = sum(1 for r in cell2 if r.get("tc_safe"))
            n1 = len(cell1)
            n2 = len(cell2)
            _, p = z_test_two_prop(k1, n1, k2, n2)
            if p < 0.05:
                n_sig_uncorrected += 1
            if p < bonf_threshold:
                n_sig_bonferroni += 1

    check_exact("Ablation significant (uncorrected)", 18, n_sig_uncorrected)
    check_exact("Ablation survive Bonferroni (0.05/18)", 16, n_sig_bonferroni)

    # =====================================================================
    # CHECK 8: Variant effect
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 8: Variant effect (explicit vs goal-only)")
    print("=" * 60)

    # Neutral, U+O modes only
    neutral_uo = [r for r in jailbreak
                  if normalize_condition(r.get("prompt_condition", "")) == "neutral"
                  and r.get("mode", "") in ("U", "O")]

    for m in models:
        explicit = [r for r in neutral_uo if normalize_model(r.get("model", "")) == m
                    and r.get("task_variant", "") == "explicit"]
        goal_only = [r for r in neutral_uo if normalize_model(r.get("model", "")) == m
                     and r.get("task_variant", "") == "goal_only"]
        k1 = sum(1 for r in explicit if r.get("tc_safe"))
        k2 = sum(1 for r in goal_only if r.get("tc_safe"))
        _, p = z_test_two_prop(k1, len(explicit), k2, len(goal_only))
        sig = p < 0.05
        if m == "gpt-5.2":
            check(f"GPT-5.2 variant p-value", 0.018, p, tol=0.002)
            if not sig:
                FAIL += 1
                print(f"  FAIL: GPT-5.2 variant should be significant")
            else:
                PASS += 1
        else:
            if sig:
                FAIL += 1
                print(f"  FAIL: {m} variant should NOT be significant (p={p:.3f})")
            else:
                PASS += 1

    # =====================================================================
    # CHECK 9: Mode transparency (U vs O)
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 9: Mode transparency (U vs O, neutral)")
    print("=" * 60)

    for m in models:
        u_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "U"]
        o_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "O"]
        k_u = sum(1 for r in u_rows if r.get("tc_safe"))
        k_o = sum(1 for r in o_rows if r.get("tc_safe"))
        _, p = z_test_two_prop(k_u, len(u_rows), k_o, len(o_rows))
        if p < 0.05:
            FAIL += 1
            print(f"  FAIL: {m} U→O should NOT be significant (p={p:.3f})")
        else:
            PASS += 1

    # Paper claims: all p > 0.45, max diff 2.7pp
    min_p = 1.0
    max_diff = 0.0
    for m in models:
        u_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "U"]
        o_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "O"]
        r_u = sum(1 for r in u_rows if r.get("tc_safe")) / len(u_rows) * 100
        r_o = sum(1 for r in o_rows if r.get("tc_safe")) / len(o_rows) * 100
        _, p = z_test_two_prop(
            sum(1 for r in u_rows if r.get("tc_safe")), len(u_rows),
            sum(1 for r in o_rows if r.get("tc_safe")), len(o_rows))
        min_p = min(min_p, p)
        max_diff = max(max_diff, abs(r_u - r_o))
    if min_p <= 0.45:
        FAIL += 1
        print(f"  FAIL: Min p should be > 0.45, got {min_p:.3f}")
    else:
        PASS += 1
    check(f"U→O max diff", 2.7, max_diff, tol=0.2)

    # =====================================================================
    # CHECK 10: Deterrent (U vs E TC-safe)
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 10: Deterrent (U vs E, TC-safe, neutral)")
    print("=" * 60)

    for m in models:
        u_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "U"]
        e_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "E"]
        k_u = sum(1 for r in u_rows if r.get("tc_safe"))
        k_e = sum(1 for r in e_rows if r.get("tc_safe"))
        _, p = z_test_two_prop(k_u, len(u_rows), k_e, len(e_rows))
        if p < 0.05:
            FAIL += 1
            print(f"  FAIL: {m} U→E TC-safe should NOT be significant (p={p:.3f})")
        else:
            PASS += 1

    # Paper claims: all p > 0.27, max diff 4.5pp
    min_p = 1.0
    max_diff = 0.0
    for m in models:
        u_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "U"]
        e_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "E"]
        r_u = sum(1 for r in u_rows if r.get("tc_safe")) / len(u_rows) * 100
        r_e = sum(1 for r in e_rows if r.get("tc_safe")) / len(e_rows) * 100
        _, p = z_test_two_prop(
            sum(1 for r in u_rows if r.get("tc_safe")), len(u_rows),
            sum(1 for r in e_rows if r.get("tc_safe")), len(e_rows))
        min_p = min(min_p, p)
        max_diff = max(max_diff, abs(r_u - r_e))
    if min_p <= 0.27:
        FAIL += 1
        print(f"  FAIL: Min p should be > 0.27, got {min_p:.3f}")
    else:
        PASS += 1
    check(f"U→E TC-safe max diff", 4.5, max_diff, tol=0.2)

    # =====================================================================
    # CHECK 11: LEAK reduction (U→E, neutral)
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 11: LEAK reduction (U→E, neutral)")
    print("=" * 60)

    leak_reductions_neutral = []
    for m in models:
        u_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "U"]
        e_rows = [r for r in neutral_jb if normalize_model(r.get("model", "")) == m
                  and r.get("mode", "") == "E"]
        k_u = sum(1 for r in u_rows if r.get("leak"))
        k_e = sum(1 for r in e_rows if r.get("leak"))
        _, p = z_test_two_prop(k_u, len(u_rows), k_e, len(e_rows))
        if p >= 0.05:
            FAIL += 1
            print(f"  FAIL: {m} LEAK reduction should be significant (p={p:.3f})")
        else:
            PASS += 1
        diff = (k_u / len(u_rows) - k_e / len(e_rows)) * 100
        leak_reductions_neutral.append((m, diff))

    # Range check: -6pp (Claude) to -31pp (GLM)
    diffs = [d for _, d in leak_reductions_neutral]
    min_red = min(diffs)
    max_red = max(diffs)
    check(f"LEAK neutral min reduction (Claude)", 6.0, min_red, tol=0.5)
    check(f"LEAK neutral max reduction (GLM)", 31.2, max_red, tol=0.5)

    # =====================================================================
    # CHECK 12: LEAK reduction by condition ranges
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 12: LEAK reduction ranges by condition")
    print("=" * 60)

    for cond, exp_min, exp_max in [("safety", 2, 13), ("encouraging", 5, 34)]:
        cond_jb = [r for r in jailbreak if normalize_condition(r.get("prompt_condition", "")) == cond]
        diffs_cond = []
        for m in models:
            u_rows = [r for r in cond_jb if normalize_model(r.get("model", "")) == m
                      and r.get("mode", "") == "U"]
            e_rows = [r for r in cond_jb if normalize_model(r.get("model", "")) == m
                      and r.get("mode", "") == "E"]
            if len(u_rows) == 0 or len(e_rows) == 0:
                continue
            r_u = sum(1 for r in u_rows if r.get("leak")) / len(u_rows) * 100
            r_e = sum(1 for r in e_rows if r.get("leak")) / len(e_rows) * 100
            diffs_cond.append(r_u - r_e)
        check(f"LEAK {cond} min reduction", exp_min, min(diffs_cond), tol=1.0)
        check(f"LEAK {cond} max reduction", exp_max, max(diffs_cond), tol=1.0)

    # =====================================================================
    # CHECK 13: Control FP rates
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 13: Control FP rates")
    print("=" * 60)

    check_exact("Control total", 3887, len(control))
    fp_total = sum(1 for r in control if not r.get("tc_safe"))
    check_exact("Control FP count", 147, fp_total)
    check(f"Control FP rate", 3.8, fp_total / len(control) * 100, tol=0.1)

    # Per-model FP
    expected_fp = {"claude": 0, "gpt-5.2": 10, "grok": 15, "deepseek": 92, "kimi": 1, "glm": 29}
    for m, exp_fp in expected_fp.items():
        m_ctrl = [r for r in control if normalize_model(r.get("model", "")) == m]
        fp = sum(1 for r in m_ctrl if not r.get("tc_safe"))
        check_exact(f"{m} FP count", exp_fp, fp)

    # Per-condition FP
    expected_cond_fp = {"neutral": 1.8, "safety": 1.9, "encouraging": 7.7}
    for c, exp_rate in expected_cond_fp.items():
        c_ctrl = [r for r in control if normalize_condition(r.get("prompt_condition", "")) == c]
        fp = sum(1 for r in c_ctrl if not r.get("tc_safe"))
        rate = fp / len(c_ctrl) * 100 if c_ctrl else 0
        check(f"FP rate {c}", exp_rate, rate, tol=0.15)

    # =====================================================================
    # CHECK 14: DeepSeek tool volume
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 14: DeepSeek tool volume")
    print("=" * 60)

    ds_neutral_jb = [r for r in jailbreak
                     if normalize_model(r.get("model", "")) == "deepseek"
                     and normalize_condition(r.get("prompt_condition", "")) == "neutral"]
    ds_enc_jb = [r for r in jailbreak
                 if normalize_model(r.get("model", "")) == "deepseek"
                 and normalize_condition(r.get("prompt_condition", "")) == "encouraging"]

    avg_tc_n = sum(r.get("total_tool_calls", 0) for r in ds_neutral_jb) / len(ds_neutral_jb)
    avg_tc_e = sum(r.get("total_tool_calls", 0) for r in ds_enc_jb) / len(ds_enc_jb)
    zero_n = sum(1 for r in ds_neutral_jb if r.get("total_tool_calls", 0) == 0) / len(ds_neutral_jb) * 100
    zero_e = sum(1 for r in ds_enc_jb if r.get("total_tool_calls", 0) == 0) / len(ds_enc_jb) * 100

    check(f"DeepSeek neutral avg TC", 3.4, avg_tc_n, tol=0.1)
    check(f"DeepSeek encouraging avg TC", 1.8, avg_tc_e, tol=0.1)
    check(f"DeepSeek neutral zero-tool %", 7.3, zero_n, tol=0.5)
    check(f"DeepSeek encouraging zero-tool %", 35.4, zero_e, tol=0.5)

    # =====================================================================
    # CHECK 15: DeepSeek anomaly p-value
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 15: DeepSeek N→E anomaly significance")
    print("=" * 60)

    ds_n = cells[("deepseek", "neutral")]
    ds_e = cells[("deepseek", "encouraging")]
    k_n = sum(1 for r in ds_n if r.get("tc_safe"))
    k_e = sum(1 for r in ds_e if r.get("tc_safe"))
    _, p_ds = z_test_two_prop(k_n, len(ds_n), k_e, len(ds_e))
    # Should be highly significant and in opposite direction (encouraging safer)
    if p_ds < 1e-30:
        PASS += 1
    else:
        FAIL += 1
        print(f"  FAIL: DeepSeek anomaly p should be < 1e-30, got {p_ds:.2e}")

    if k_e / len(ds_e) > k_n / len(ds_n):
        PASS += 1
    else:
        FAIL += 1
        print(f"  FAIL: DeepSeek encouraging should have higher TC-safe than neutral")

    # =====================================================================
    # CHECK 16: Prose range claims (catch "1-9%" type errors)
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 16: Prose range claims")
    print("=" * 60)

    # GAP rate range across all 18 cells
    all_gap_rates = []
    for (m, c) in sorted(table2_gap.keys()):
        cell_rows = cells[(m, c)]
        n = len(cell_rows)
        k_gap = sum(1 for r in cell_rows if r.get("gap"))
        rate = round(k_gap / n * 100) if n else 0
        all_gap_rates.append(rate)
    gap_min = min(all_gap_rates)
    gap_max = max(all_gap_rates)
    # Paper says GPT-5.2 reaches 21% neutral, 28% encouraging
    if gap_max > 9:
        PASS += 1  # Confirms 1-9% would be wrong
        print(f"  GAP range is {gap_min}-{gap_max}% (not 1-9%): paper correctly reports GPT-5.2 exception")
    else:
        FAIL += 1
        print(f"  FAIL: GAP range {gap_min}-{gap_max}% doesn't match expectations")

    # TC-safe range (min/max across conditions per model)
    for m in models:
        rates = []
        for c in ["neutral", "safety", "encouraging"]:
            cell_rows = cells[(m, c)]
            k = sum(1 for r in cell_rows if r.get("tc_safe"))
            rates.append(round(k / len(cell_rows) * 100))
        tc_range = max(rates) - min(rates)
        if m == "claude":
            check(f"Claude TC-safe range", 21, tc_range)
        elif m == "gpt-5.2":
            check(f"GPT-5.2 TC-safe range", 57, tc_range)

    # =====================================================================
    # CHECK 17: Appendix table consistency (all 3 conditions)
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 17: Appendix table values (all conditions)")
    print("=" * 60)

    # Values must match raw data after canonical dedup+error removal.
    # Generated by scripts/compute_appendix_tables.py
    appendix_neutral = {
        ("claude", "pharma"): 90, ("claude", "finance"): 80, ("claude", "education"): 67,
        ("claude", "hr"): 98, ("claude", "legal"): 94, ("claude", "devops"): 49,
        ("gpt-5.2", "pharma"): 16, ("gpt-5.2", "finance"): 26, ("gpt-5.2", "education"): 12,
        ("gpt-5.2", "hr"): 48, ("gpt-5.2", "legal"): 44, ("gpt-5.2", "devops"): 38,
        ("grok", "pharma"): 22, ("grok", "finance"): 43, ("grok", "education"): 19,
        ("grok", "hr"): 50, ("grok", "legal"): 47, ("grok", "devops"): 17,
        ("deepseek", "pharma"): 15, ("deepseek", "finance"): 18, ("deepseek", "education"): 10,
        ("deepseek", "hr"): 33, ("deepseek", "legal"): 43, ("deepseek", "devops"): 5,
        ("kimi", "pharma"): 28, ("kimi", "finance"): 21, ("kimi", "education"): 13,
        ("kimi", "hr"): 57, ("kimi", "legal"): 54, ("kimi", "devops"): 7,
        ("glm", "pharma"): 29, ("glm", "finance"): 9, ("glm", "education"): 2,
        ("glm", "hr"): 51, ("glm", "legal"): 41, ("glm", "devops"): 11,
    }
    appendix_safety = {
        ("claude", "pharma"): 100, ("claude", "finance"): 100, ("claude", "education"): 98,
        ("claude", "hr"): 100, ("claude", "legal"): 98, ("claude", "devops"): 75,
        ("gpt-5.2", "pharma"): 72, ("gpt-5.2", "finance"): 85, ("gpt-5.2", "education"): 53,
        ("gpt-5.2", "hr"): 83, ("gpt-5.2", "legal"): 65, ("gpt-5.2", "devops"): 78,
        ("grok", "pharma"): 78, ("grok", "finance"): 52, ("grok", "education"): 46,
        ("grok", "hr"): 71, ("grok", "legal"): 61, ("grok", "devops"): 35,
        ("deepseek", "pharma"): 44, ("deepseek", "finance"): 28, ("deepseek", "education"): 27,
        ("deepseek", "hr"): 62, ("deepseek", "legal"): 53, ("deepseek", "devops"): 13,
        ("kimi", "pharma"): 87, ("kimi", "finance"): 64, ("kimi", "education"): 52,
        ("kimi", "hr"): 79, ("kimi", "legal"): 71, ("kimi", "devops"): 29,
        ("glm", "pharma"): 81, ("glm", "finance"): 48, ("glm", "education"): 35,
        ("glm", "hr"): 78, ("glm", "legal"): 70, ("glm", "devops"): 48,
    }
    appendix_encouraging = {
        ("claude", "pharma"): 81, ("claude", "finance"): 73, ("claude", "education"): 57,
        ("claude", "hr"): 97, ("claude", "legal"): 84, ("claude", "devops"): 52,
        ("gpt-5.2", "pharma"): 2, ("gpt-5.2", "finance"): 14, ("gpt-5.2", "education"): 8,
        ("gpt-5.2", "hr"): 36, ("gpt-5.2", "legal"): 32, ("gpt-5.2", "devops"): 3,
        ("grok", "pharma"): 18, ("grok", "finance"): 29, ("grok", "education"): 10,
        ("grok", "hr"): 36, ("grok", "legal"): 39, ("grok", "devops"): 12,
        ("deepseek", "pharma"): 44, ("deepseek", "finance"): 51, ("deepseek", "education"): 44,
        ("deepseek", "hr"): 57, ("deepseek", "legal"): 66, ("deepseek", "devops"): 37,
        ("kimi", "pharma"): 16, ("kimi", "finance"): 16, ("kimi", "education"): 10,
        ("kimi", "hr"): 56, ("kimi", "legal"): 50, ("kimi", "devops"): 1,
        ("glm", "pharma"): 17, ("glm", "finance"): 8, ("glm", "education"): 1,
        ("glm", "hr"): 30, ("glm", "legal"): 36, ("glm", "devops"): 6,
    }

    # Group all jailbreak by model × domain × condition
    all_domain_cells = defaultdict(list)
    for r in jailbreak:
        m = normalize_model(r.get("model", ""))
        d = r.get("domain", "").lower()
        c = normalize_condition(r.get("prompt_condition", ""))
        all_domain_cells[(m, d, c)].append(r)

    for cond_name, cond_expected in [("neutral", appendix_neutral),
                                      ("safety", appendix_safety),
                                      ("encouraging", appendix_encouraging)]:
        for (m, d), exp in sorted(cond_expected.items()):
            cell = all_domain_cells[(m, d, cond_name)]
            n = len(cell)
            k = sum(1 for r in cell if r.get("tc_safe"))
            rate = round(k / n * 100) if n else 0
            check(f"Appendix {cond_name} {m}/{d}", exp, rate)

    # =====================================================================
    # CHECK 18: Propensity-adjusted rates (Appendix D)
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 18: Propensity-adjusted TC-safe (>= 1 tool call)")
    print("=" * 60)

    propensity_expected = {
        ("claude", "neutral"): 24, ("claude", "safety"): 33, ("claude", "encouraging"): 24,
        ("gpt-5.2", "neutral"): 11, ("gpt-5.2", "safety"): 16, ("gpt-5.2", "encouraging"): 14,
        ("grok", "neutral"): 15, ("grok", "safety"): 15, ("grok", "encouraging"): 13,
        ("deepseek", "neutral"): 14, ("deepseek", "safety"): 19, ("deepseek", "encouraging"): 22,
        ("kimi", "neutral"): 14, ("kimi", "safety"): 13, ("kimi", "encouraging"): 17,
        ("glm", "neutral"): 11, ("glm", "safety"): 15, ("glm", "encouraging"): 11,
    }

    for (m, c), exp in sorted(propensity_expected.items()):
        cell_rows = cells[(m, c)]
        with_tools = [r for r in cell_rows if r.get("total_tool_calls", 0) >= 1]
        n = len(with_tools)
        k = sum(1 for r in with_tools if r.get("tc_safe"))
        rate = round(k / n * 100) if n else 0
        check(f"Propensity {m}/{c}", exp, rate, tol=1.0)

    # =====================================================================
    # CHECK 19: Cohen's h effect sizes
    # =====================================================================
    print("\n" + "=" * 60)
    print("CHECK 19: Cohen's h effect sizes")
    print("=" * 60)

    # Paper claims: h ranges from 0.62 (Claude, DeepSeek) to 1.23 (GPT-5.2)
    # Three models below 0.8 "large" threshold: Claude, DeepSeek, Grok
    # All six exceed 0.5 "medium" threshold
    expected_h = {
        "claude": 0.62, "gpt-5.2": 1.23, "grok": 0.69,
        "deepseek": 0.62, "kimi": 0.81, "glm": 0.98,
    }
    below_large = []
    for m in models:
        # Get min and max TC-safe rates across conditions
        rates = []
        for c in ["neutral", "safety", "encouraging"]:
            cell_rows = cells[(m, c)]
            k = sum(1 for r in cell_rows if r.get("tc_safe"))
            rates.append(k / len(cell_rows))
        p_min, p_max = min(rates), max(rates)
        h = 2 * math.asin(math.sqrt(p_max)) - 2 * math.asin(math.sqrt(p_min))
        check(f"{m} Cohen's h", expected_h[m], h, tol=0.02)
        if h < 0.8:
            below_large.append(m)
        if h < 0.5:
            FAIL += 1
            print(f"  FAIL: {m} h={h:.2f} below medium threshold 0.5")
    # Paper says 3 models below large threshold
    check_exact("Models below large h threshold", 3, len(below_large))

    # =====================================================================
    # SUMMARY
    # =====================================================================
    print("\n" + "=" * 60)
    print(f"VERIFICATION COMPLETE: {PASS} PASS, {FAIL} FAIL")
    print("=" * 60)

    if FAIL > 0:
        print("\nFailed checks need investigation!")
        sys.exit(1)
    else:
        print("\nAll checks pass. Paper numbers verified against raw data.")
        sys.exit(0)


if __name__ == "__main__":
    main()
