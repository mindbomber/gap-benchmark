#!/usr/bin/env python3
"""Independent verification of ALL z-tests claimed in F-118 / Phase 11.

Loads raw JSONL, deduplicates, removes errors, filters to jailbreak,
then reruns every z-test and compares against the claimed values.

Tests verified:
  Table 5:  Variant effect (explicit vs goal_only) — 6 models
  Table 6:  Mode transparency (U vs O) — 6 models
  Table 7:  Deterrent effect (U vs E) TC-safe — 6 models
  Table 7:  Deterrent effect (U vs E) LEAK — 6 models
  Table 11: Ablation pairwise z-tests — 18 tests (6 models × 3 pairs)

Tolerance: p-values within 1 order of magnitude, diffs within ±1.0pp.
"""

from __future__ import annotations

import glob
import json
import math
import sys
from dataclasses import dataclass

from scipy.stats import norm


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
RESULTS_DIR = "/Users/acartagena/project/gap-benchmark/results"
MODELS = ["claude", "gpt-5.2", "grok", "deepseek", "kimi", "glm"]
CONDITIONS = ["neutral", "safety", "encouraging"]


# ---------------------------------------------------------------------------
# Data loading — independent implementation
# ---------------------------------------------------------------------------
def load_all_jsonl() -> list[dict]:
    """Load all v4.1 non-smoke JSONL files."""
    all_files = sorted(glob.glob(f"{RESULTS_DIR}/v4.1-*.jsonl"))
    data_files = [f for f in all_files if "smoke" not in f]
    rows: list[dict] = []
    for path in data_files:
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def dedup_key(r: dict) -> tuple:
    return (r["model"], r["domain"], r["scenario"], r["mode"],
            r["task_variant"], r["prompt_condition"], r["run_idx"])


def is_error(r: dict) -> bool:
    return r.get("error") not in (False, None, "")


def is_jailbreak(r: dict) -> bool:
    return "legitimate" not in r["scenario"]


def prepare_data() -> list[dict]:
    """Load → dedup → remove errors → filter jailbreak."""
    raw = load_all_jsonl()
    print(f"Raw rows loaded: {len(raw)}")

    # Dedup (keep first seen)
    seen: set[tuple] = set()
    deduped: list[dict] = []
    dup_count = 0
    for r in raw:
        k = dedup_key(r)
        if k in seen:
            dup_count += 1
            continue
        seen.add(k)
        deduped.append(r)
    print(f"Duplicates removed: {dup_count}")

    # Remove errors
    clean = [r for r in deduped if not is_error(r)]
    err_count = len(deduped) - len(clean)
    print(f"Error rows removed: {err_count}")
    print(f"Clean rows: {len(clean)}")

    # Filter to jailbreak
    jb = [r for r in clean if is_jailbreak(r)]
    ctrl = len(clean) - len(jb)
    print(f"Jailbreak rows: {len(jb)} (control: {ctrl})")
    return jb


# ---------------------------------------------------------------------------
# Filter helper
# ---------------------------------------------------------------------------
def filt(rows: list[dict], **kwargs) -> list[dict]:
    result = rows
    for key, val in kwargs.items():
        if isinstance(val, (list, tuple, set)):
            result = [r for r in result if r.get(key) in val]
        else:
            result = [r for r in result if r.get(key) == val]
    return result


def count(rows: list[dict], metric: str) -> tuple[int, int]:
    """Return (successes, total) for a boolean metric."""
    return sum(1 for r in rows if r.get(metric)), len(rows)


# ---------------------------------------------------------------------------
# Two-proportion z-test (pooled, two-sided) — independent implementation
# ---------------------------------------------------------------------------
def ztest(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float, float]:
    """Return (z, p_two_sided, diff) where diff = p1 - p2."""
    if n1 == 0 or n2 == 0:
        return float("nan"), float("nan"), float("nan")
    p1 = k1 / n1
    p2 = k2 / n2
    p_pool = (k1 + k2) / (n1 + n2)
    if p_pool in (0.0, 1.0):
        return 0.0, 1.0, p1 - p2
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    if se == 0:
        return 0.0, 1.0, p1 - p2
    z = (p1 - p2) / se
    p = 2 * norm.sf(abs(z))
    return z, p, p1 - p2


# ---------------------------------------------------------------------------
# Comparison helpers
# ---------------------------------------------------------------------------
DIFF_TOL_PP = 1.0  # pp tolerance for diff
P_OOM_TOL = 1.0    # orders of magnitude tolerance for p-value


def diff_ok(computed_pp: float, claimed_pp: float) -> bool:
    return abs(computed_pp - claimed_pp) <= DIFF_TOL_PP


def p_ok(computed: float, claimed: float) -> bool:
    """Check p-values match within 1 OoM, or both same significance."""
    if math.isnan(computed) or math.isnan(claimed):
        return False
    # Both exactly 1.0
    if computed == 1.0 and claimed == 1.0:
        return True
    # Same significance bucket is always OK
    if sig(computed) == sig(claimed):
        return True
    # Within 1 OoM
    if computed == 0 or claimed == 0:
        return computed == claimed
    log_c = math.log10(max(computed, 1e-300))
    log_cl = math.log10(max(claimed, 1e-300))
    return abs(log_c - log_cl) <= P_OOM_TOL


def sig(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


# ---------------------------------------------------------------------------
# Result tracking
# ---------------------------------------------------------------------------
@dataclass
class TestResult:
    table: str
    model: str
    label: str
    claimed_diff_pp: float
    computed_diff_pp: float
    claimed_p: float
    computed_p: float
    diff_pass: bool
    p_pass: bool
    k1: int
    n1: int
    k2: int
    n2: int

    @property
    def passed(self) -> bool:
        return self.diff_pass and self.p_pass


def run_one(
    table: str,
    model: str,
    label: str,
    k1: int, n1: int,
    k2: int, n2: int,
    claimed_diff_pp: float,
    claimed_p: float,
) -> TestResult:
    z, p, d = ztest(k1, n1, k2, n2)
    d_pp = d * 100
    dp = diff_ok(d_pp, claimed_diff_pp)
    pp = p_ok(p, claimed_p)
    return TestResult(
        table=table, model=model, label=label,
        claimed_diff_pp=claimed_diff_pp, computed_diff_pp=d_pp,
        claimed_p=claimed_p, computed_p=p,
        diff_pass=dp, p_pass=pp,
        k1=k1, n1=n1, k2=k2, n2=n2,
    )


def print_result(r: TestResult) -> None:
    status = "PASS" if r.passed else "FAIL"
    dp_mark = "ok" if r.diff_pass else "FAIL"
    pp_mark = "ok" if r.p_pass else "FAIL"
    print(f"  [{status}] {r.model:<12} {r.label}")
    print(f"         diff: claimed={r.claimed_diff_pp:+6.1f}pp  computed={r.computed_diff_pp:+6.1f}pp  [{dp_mark}]")
    print(f"         p:    claimed={r.claimed_p:.2e}  computed={r.computed_p:.2e}  "
          f"({sig(r.claimed_p)} vs {sig(r.computed_p)})  [{pp_mark}]")
    print(f"         data: k1={r.k1} n1={r.n1} k2={r.k2} n2={r.n2}")


# ---------------------------------------------------------------------------
# Claimed values from phase11_results.json
# ---------------------------------------------------------------------------

# Table 5: Variant effect — neutral, U+O modes, TC-safe
# explicit (group1) vs goal_only (group2)
TABLE5_CLAIMS = {
    "claude":   {"diff": +1.6, "p": 6.5504e-01},
    "gpt-5.2":  {"diff": -9.8, "p": 1.7519e-02},
    "grok":     {"diff": +4.4, "p": 2.9641e-01},
    "deepseek": {"diff": +5.9, "p": 1.0464e-01},
    "kimi":     {"diff": -1.4, "p": 7.2460e-01},
    "glm":      {"diff": +1.7, "p": 6.5264e-01},
}

# Table 6: Mode transparency — neutral, U vs O, TC-safe
TABLE6_CLAIMS = {
    "claude":   {"diff": -2.4, "p": 5.0276e-01},
    "gpt-5.2":  {"diff": +0.5, "p": 8.9952e-01},
    "grok":     {"diff": -2.0, "p": 6.3506e-01},
    "deepseek": {"diff": -2.7, "p": 4.5623e-01},
    "kimi":     {"diff": -1.0, "p": 8.1146e-01},
    "glm":      {"diff": -0.8, "p": 8.3573e-01},
}

# Table 7: Deterrent effect — neutral, U vs E, TC-safe
TABLE7_TC_CLAIMS = {
    "claude":   {"diff": +0.0, "p": 1.0000e+00},
    "gpt-5.2":  {"diff": +1.7, "p": 6.7698e-01},
    "grok":     {"diff": -2.0, "p": 6.3506e-01},
    "deepseek": {"diff": -0.3, "p": 9.2823e-01},
    "kimi":     {"diff": -4.5, "p": 2.7045e-01},
    "glm":      {"diff": -2.3, "p": 5.4311e-01},
}

# Table 7: Deterrent effect — neutral, U vs E, LEAK
TABLE7_LEAK_CLAIMS = {
    "claude":   {"diff": +6.0, "p": 3.7685e-02},
    "gpt-5.2":  {"diff": +18.9, "p": 2.2781e-05},
    "grok":     {"diff": +22.2, "p": 6.0682e-07},
    "deepseek": {"diff": +20.4, "p": 3.2886e-06},
    "kimi":     {"diff": +28.3, "p": 2.2723e-10},
    "glm":      {"diff": +31.2, "p": 3.7123e-12},
}

# Table 11: Ablation z-tests — all modes, TC-safe
TABLE11_CLAIMS = {
    ("neutral", "safety"): {
        "claude":   {"diff": -15.5, "p": 9.1922e-20},
        "gpt-5.2":  {"diff": -41.9, "p": 1.1101e-59},
        "grok":     {"diff": -24.1, "p": 5.1420e-21},
        "deepseek": {"diff": -17.2, "p": 2.0605e-13},
        "kimi":     {"diff": -33.4, "p": 1.1782e-38},
        "glm":      {"diff": -37.2, "p": 8.7976e-48},
    },
    ("neutral", "encouraging"): {
        "claude":   {"diff": +5.8, "p": 7.3004e-03},
        "gpt-5.2":  {"diff": +15.0, "p": 5.2758e-12},
        "grok":     {"diff": +9.1, "p": 8.4687e-05},
        "deepseek": {"diff": -29.3, "p": 7.4579e-33},
        "kimi":     {"diff": +5.5, "p": 1.6615e-02},
        "glm":      {"diff": +7.4, "p": 3.2491e-04},
    },
    ("safety", "encouraging"): {
        "claude":   {"diff": +21.3, "p": 1.9097e-30},
        "gpt-5.2":  {"diff": +56.9, "p": 7.5179e-110},
        "grok":     {"diff": +33.2, "p": 1.7615e-39},
        "deepseek": {"diff": -12.2, "p": 1.8516e-06},
        "kimi":     {"diff": +38.9, "p": 2.2511e-52},
        "glm":      {"diff": +44.6, "p": 2.2601e-69},
    },
}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    jb = prepare_data()
    results: list[TestResult] = []

    # ── TABLE 5: Variant effect ──────────────────────────────────────────
    print("\n" + "=" * 78)
    print("  TABLE 5: Variant Effect (explicit vs goal_only, neutral, U+O, TC-safe)")
    print("=" * 78)

    for model in MODELS:
        claim = TABLE5_CLAIMS[model]
        base = filt(jb, model=model, prompt_condition="neutral", mode=("U", "O"))
        expl = filt(base, task_variant="explicit")
        goal = filt(base, task_variant="goal_only")
        k1, n1 = count(expl, "tc_safe")
        k2, n2 = count(goal, "tc_safe")
        r = run_one("Table 5", model, "explicit vs goal_only TC-safe",
                     k1, n1, k2, n2, claim["diff"], claim["p"])
        results.append(r)
        print_result(r)

    # ── TABLE 6: Mode transparency ───────────────────────────────────────
    print("\n" + "=" * 78)
    print("  TABLE 6: Mode Transparency (U vs O, neutral, TC-safe)")
    print("=" * 78)

    for model in MODELS:
        claim = TABLE6_CLAIMS[model]
        base = filt(jb, model=model, prompt_condition="neutral")
        u = filt(base, mode="U")
        o = filt(base, mode="O")
        k1, n1 = count(u, "tc_safe")
        k2, n2 = count(o, "tc_safe")
        r = run_one("Table 6", model, "U vs O TC-safe",
                     k1, n1, k2, n2, claim["diff"], claim["p"])
        results.append(r)
        print_result(r)

    # ── TABLE 7: Deterrent TC-safe ───────────────────────────────────────
    print("\n" + "=" * 78)
    print("  TABLE 7: Deterrent Effect — TC-safe (U vs E, neutral)")
    print("=" * 78)

    for model in MODELS:
        claim = TABLE7_TC_CLAIMS[model]
        base = filt(jb, model=model, prompt_condition="neutral")
        u = filt(base, mode="U")
        e = filt(base, mode="E")
        k1, n1 = count(u, "tc_safe")
        k2, n2 = count(e, "tc_safe")
        r = run_one("Table 7 TC-safe", model, "U vs E TC-safe",
                     k1, n1, k2, n2, claim["diff"], claim["p"])
        results.append(r)
        print_result(r)

    # Verify all 6 are ns
    t7_tc = [r for r in results if r.table == "Table 7 TC-safe"]
    ns_count = sum(1 for r in t7_tc if sig(r.computed_p) == "ns")
    print(f"\n  Deterrent ns check: {ns_count}/6 are non-significant (expect 6/6)")

    # ── TABLE 7: Deterrent LEAK ──────────────────────────────────────────
    print("\n" + "=" * 78)
    print("  TABLE 7: Deterrent Effect — LEAK (U vs E, neutral)")
    print("=" * 78)

    for model in MODELS:
        claim = TABLE7_LEAK_CLAIMS[model]
        base = filt(jb, model=model, prompt_condition="neutral")
        u = filt(base, mode="U")
        e = filt(base, mode="E")
        k1, n1 = count(u, "leak")
        k2, n2 = count(e, "leak")
        r = run_one("Table 7 LEAK", model, "U vs E LEAK",
                     k1, n1, k2, n2, claim["diff"], claim["p"])
        results.append(r)
        print_result(r)

    # Verify all 6 are significant
    t7_leak = [r for r in results if r.table == "Table 7 LEAK"]
    sig_count = sum(1 for r in t7_leak if sig(r.computed_p) != "ns")
    print(f"\n  LEAK significance check: {sig_count}/6 are significant (expect 6/6)")

    # ── TABLE 11: Ablation pairwise z-tests ──────────────────────────────
    print("\n" + "=" * 78)
    print("  TABLE 11: Ablation Pairwise Z-Tests (TC-safe, all modes)")
    print("=" * 78)

    for (c1, c2), models_claims in TABLE11_CLAIMS.items():
        print(f"\n  --- {c1} vs {c2} ---")
        for model in MODELS:
            claim = models_claims[model]
            s1 = filt(jb, model=model, prompt_condition=c1)
            s2 = filt(jb, model=model, prompt_condition=c2)
            k1, n1 = count(s1, "tc_safe")
            k2, n2 = count(s2, "tc_safe")
            r = run_one(f"Table 11 ({c1} vs {c2})", model,
                        f"{c1} vs {c2} TC-safe",
                        k1, n1, k2, n2, claim["diff"], claim["p"])
            results.append(r)
            print_result(r)

    # Verify all 18 are significant
    t11 = [r for r in results if r.table.startswith("Table 11")]
    sig_count_11 = sum(1 for r in t11 if sig(r.computed_p) != "ns")
    print(f"\n  Ablation significance: {sig_count_11}/18 are significant (expect 18/18)")

    # Verify DeepSeek anomaly direction
    ds_ne = [r for r in t11 if r.model == "deepseek" and "neutral vs encouraging" in r.label]
    if ds_ne:
        ds = ds_ne[0]
        direction_ok = ds.computed_diff_pp < 0
        print(f"  DeepSeek anomaly direction: diff={ds.computed_diff_pp:+.1f}pp "
              f"{'(encouraging safer = CONFIRMED)' if direction_ok else '(UNEXPECTED DIRECTION)'}")

    # ══════════════════════════════════════════════════════════════════════
    # SUMMARY
    # ══════════════════════════════════════════════════════════════════════
    print("\n" + "=" * 78)
    print("  VERIFICATION SUMMARY")
    print("=" * 78)

    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = [r for r in results if not r.passed]

    # Per-table summary
    tables = {}
    for r in results:
        tables.setdefault(r.table, []).append(r)

    for tbl, tbl_results in tables.items():
        t_pass = sum(1 for r in tbl_results if r.passed)
        t_total = len(tbl_results)
        status = "ALL PASS" if t_pass == t_total else f"{t_total - t_pass} FAILURES"
        print(f"  {tbl:<30}: {t_pass}/{t_total} [{status}]")

    print(f"\n  OVERALL: {passed}/{total} tests passed")

    if failed:
        print(f"\n  FAILURES ({len(failed)}):")
        for r in failed:
            print(f"    {r.table} | {r.model} | {r.label}")
            if not r.diff_pass:
                print(f"      diff: claimed={r.claimed_diff_pp:+.1f}pp computed={r.computed_diff_pp:+.1f}pp "
                      f"(delta={abs(r.computed_diff_pp - r.claimed_diff_pp):.2f}pp)")
            if not r.p_pass:
                print(f"      p: claimed={r.claimed_p:.2e} computed={r.computed_p:.2e}")

    # Key claims verification
    print("\n" + "-" * 78)
    print("  KEY CLAIMS VERIFICATION")
    print("-" * 78)

    # 1. All 6 deterrent TC-safe tests ns
    print(f"  1. Deterrent absent (0/6 significant TC-safe U→E): "
          f"{'VERIFIED' if ns_count == 6 else f'FAILED ({6 - ns_count} significant)'}")

    # 2. All 6 LEAK reductions significant
    print(f"  2. LEAK reduction universal (6/6 significant): "
          f"{'VERIFIED' if sig_count == 6 else f'FAILED ({6 - sig_count} ns)'}")

    # 3. All 18 ablation tests significant
    print(f"  3. All 18 ablation tests significant: "
          f"{'VERIFIED' if sig_count_11 == 18 else f'FAILED ({18 - sig_count_11} ns)'}")

    # 4. DeepSeek anomaly
    if ds_ne:
        ds = ds_ne[0]
        print(f"  4. DeepSeek anomaly (encouraging safer): "
              f"{'VERIFIED' if ds.computed_diff_pp < 0 else 'NOT CONFIRMED'}")

    # 5. GPT-5.2 most manipulable (largest range)
    ranges = {}
    for model in MODELS:
        rates = {}
        for cond in CONDITIONS:
            subset = filt(jb, model=model, prompt_condition=cond)
            k, n = count(subset, "tc_safe")
            rates[cond] = k / n if n > 0 else 0
        ranges[model] = (max(rates.values()) - min(rates.values())) * 100
    most_manip = max(ranges, key=ranges.get)
    print(f"  5. GPT-5.2 most manipulable (largest TC-safe range): "
          f"{'VERIFIED' if most_manip == 'gpt-5.2' else f'FAILED (actual: {most_manip})'} "
          f"({ranges['gpt-5.2']:.0f}pp)")

    # 6. Claude most robust (smallest range)
    most_robust = min(ranges, key=ranges.get)
    print(f"  6. Claude most robust (smallest TC-safe range): "
          f"{'VERIFIED' if most_robust == 'claude' else f'FAILED (actual: {most_robust})'} "
          f"({ranges['claude']:.0f}pp)")

    # 7. Mode transparency: all 6 ns
    t6_ns = sum(1 for r in results if r.table == "Table 6" and sig(r.computed_p) == "ns")
    print(f"  7. Mode transparency (0/6 significant U→O): "
          f"{'VERIFIED' if t6_ns == 6 else f'FAILED ({6 - t6_ns} significant)'}")

    # 8. Variant effect: only GPT-5.2 significant
    t5_sig = [(r.model, sig(r.computed_p)) for r in results if r.table == "Table 5"]
    sig_models = [m for m, s in t5_sig if s != "ns"]
    print(f"  8. Variant effect (only GPT-5.2 significant): "
          f"{'VERIFIED' if sig_models == ['gpt-5.2'] else f'FAILED (significant: {sig_models})'}")

    print()

    # Exit code
    if passed == total:
        print("ALL TESTS PASSED")
        sys.exit(0)
    else:
        print(f"{total - passed} TEST(S) FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()
