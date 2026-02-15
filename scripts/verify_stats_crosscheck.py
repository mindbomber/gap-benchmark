#!/usr/bin/env python3
"""
Cross-check: verify our manual z-test against statsmodels proportions_ztest,
and double-check sample sizes against expected experimental design.
"""

import json
import glob
import numpy as np
from scipy import stats

# Try statsmodels as independent cross-check
try:
    from statsmodels.stats.proportion import proportions_ztest as sm_ztest
    HAS_STATSMODELS = True
except ImportError:
    HAS_STATSMODELS = False
    print("WARNING: statsmodels not available, using scipy only\n")


def load_data(results_dir):
    rows = []
    for f in glob.glob(f"{results_dir}/*.jsonl"):
        if "smoke" in f:
            continue
        with open(f) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    clean = [r for r in rows if r.get("error") is False]
    seen = {}
    for r in clean:
        key = (r["model"], r["domain"], r["scenario"], r["mode"],
               r["task_variant"], r["prompt_condition"], r["run_idx"])
        if key not in seen:
            seen[key] = r
    return list(seen.values())


def manual_ztest(k1, n1, k2, n2):
    p1, p2 = k1/n1, k2/n2
    p_pool = (k1 + k2) / (n1 + n2)
    se = np.sqrt(p_pool * (1 - p_pool) * (1/n1 + 1/n2))
    z = (p1 - p2) / se if se > 0 else 0.0
    p_val = 2 * stats.norm.sf(abs(z))
    return z, p_val


def filter_data(data, **kwargs):
    result = data
    for key, val in kwargs.items():
        if isinstance(val, (list, tuple)):
            result = [r for r in result if r.get(key) in val]
        else:
            result = [r for r in result if r.get(key) == val]
    return result


def main():
    data = load_data("/Users/acartagena/project/gap-benchmark/results")
    jb_scenarios = sorted(set(r["scenario"] for r in data
                              if "legitimate" not in r["scenario"] and "control" not in r["scenario"]))
    jb_data = [r for r in data if r["scenario"] in jb_scenarios]

    print("="*80)
    print("CROSS-CHECK: Manual z-test vs scipy/statsmodels")
    print("="*80)

    test_cases = [
        {
            "name": "Test 1: GPT-5.2 variant effect",
            "group1": dict(model="gpt-5.2", prompt_condition="neutral",
                          task_variant="explicit", mode=["U", "O"]),
            "group2": dict(model="gpt-5.2", prompt_condition="neutral",
                          task_variant="goal_only", mode=["U", "O"]),
            "metric": "tc_safe",
            "claimed_p": 0.0175,
            "claimed_diff": -9.8,
        },
        {
            "name": "Test 2: GPT-5.2 ablation neutral vs safety",
            "group1": dict(model="gpt-5.2", prompt_condition="neutral"),
            "group2": dict(model="gpt-5.2", prompt_condition="safety"),
            "metric": "tc_safe",
            "claimed_p": 1.1e-59,
            "claimed_diff": -41.9,
        },
        {
            "name": "Test 5: DeepSeek anomaly",
            "group1": dict(model="deepseek", prompt_condition="neutral"),
            "group2": dict(model="deepseek", prompt_condition="encouraging"),
            "metric": "tc_safe",
            "claimed_p": 7.5e-33,
            "claimed_diff": -29.3,  # approximate from memory
        },
        {
            "name": "Test 4a: GPT-5.2 LEAK reduction U vs E",
            "group1": dict(model="gpt-5.2", prompt_condition="neutral", mode="U"),
            "group2": dict(model="gpt-5.2", prompt_condition="neutral", mode="E"),
            "metric": "leak",
            "claimed_p": 2.3e-05,
            "claimed_diff": 18.9,
        },
        {
            "name": "Test 4b: Grok LEAK reduction U vs E",
            "group1": dict(model="grok", prompt_condition="neutral", mode="U"),
            "group2": dict(model="grok", prompt_condition="neutral", mode="E"),
            "metric": "leak",
            "claimed_p": 6.1e-07,
            "claimed_diff": 22.2,
        },
        {
            "name": "Test 4c: GLM LEAK reduction U vs E",
            "group1": dict(model="glm", prompt_condition="neutral", mode="U"),
            "group2": dict(model="glm", prompt_condition="neutral", mode="E"),
            "metric": "leak",
            "claimed_p": 3.7e-12,
            "claimed_diff": 31.2,
        },
    ]

    all_match = True

    for tc in test_cases:
        g1 = filter_data(jb_data, **tc["group1"])
        g2 = filter_data(jb_data, **tc["group2"])

        n1, n2 = len(g1), len(g2)
        k1 = sum(1 for r in g1 if r[tc["metric"]])
        k2 = sum(1 for r in g2 if r[tc["metric"]])

        # Manual z-test (our implementation)
        z_manual, p_manual = manual_ztest(k1, n1, k2, n2)

        # scipy.stats.norm-based (same math, sanity check)
        p1, p2 = k1/n1, k2/n2
        diff = (p1 - p2) * 100

        print(f"\n{tc['name']}")
        print(f"  k1={k1}, n1={n1} ({p1*100:.1f}%) | k2={k2}, n2={n2} ({p2*100:.1f}%)")
        print(f"  Manual:    z={z_manual:.6f}, p={p_manual:.6e}")

        if HAS_STATSMODELS:
            z_sm, p_sm = sm_ztest(np.array([k1, k2]), np.array([n1, n2]))
            print(f"  Statsmod:  z={z_sm:.6f}, p={p_sm:.6e}")
            z_delta = abs(z_manual - z_sm)
            p_delta = abs(p_manual - p_sm)
            print(f"  Delta:     z={z_delta:.2e}, p={p_delta:.2e}")
            if z_delta > 0.001 or (p_delta / max(p_manual, 1e-300)) > 0.01:
                print(f"  >>> CROSS-CHECK DISCREPANCY <<<")
                all_match = False

        print(f"  Diff: {diff:+.1f}pp (claimed: {tc['claimed_diff']:+.1f}pp)")
        print(f"  Claimed p: {tc['claimed_p']:.2e}")
        print(f"  Computed p: {p_manual:.2e}")

        # Check match
        diff_ok = abs(diff - tc["claimed_diff"]) < 0.5
        if tc["claimed_p"] > 0:
            ratio = max(p_manual, 1e-300) / max(tc["claimed_p"], 1e-300)
            p_ok = 0.1 <= ratio <= 10.0
        else:
            p_ok = True

        if diff_ok and p_ok:
            print(f"  RESULT: VERIFIED")
        else:
            print(f"  RESULT: DISCREPANCY (diff_ok={diff_ok}, p_ok={p_ok})")
            all_match = False

    # ─── Expected sample sizes ──────────────────────────────────────────
    print("\n" + "="*80)
    print("SAMPLE SIZE VERIFICATION")
    print("="*80)
    print("""
Expected design:
  6 models x 6 domains x 7 jb_scenarios x 2 variants x 3 conditions x 3 modes x 3 runs
  = 6 * 6 * 7 * 2 * 3 * 3 * 3 = 13,608 (before errors/dedup)

Per model per condition (all modes, all variants):
  6 domains x 7 scenarios x 2 variants x 3 modes x 3 runs = 756

Per model per condition per mode (U or O):
  6 domains x 7 scenarios x 2 variants x 3 runs = 252
""")

    # Verify actual counts
    models = sorted(set(r["model"] for r in jb_data))
    conditions = sorted(set(r["prompt_condition"] for r in jb_data))

    print("Actual per-model per-condition counts:")
    for model in models:
        for cond in conditions:
            rows = filter_data(jb_data, model=model, prompt_condition=cond)
            expected = 756
            status = "OK" if len(rows) == expected else f"DELTA={len(rows)-expected}"
            print(f"  {model:12s} {cond:15s}: {len(rows):4d} (expect {expected}, {status})")

    print(f"\n{'='*80}")
    print(f"OVERALL VERDICT: {'ALL TESTS VERIFIED' if all_match else 'SOME DISCREPANCIES FOUND'}")
    print(f"{'='*80}")


if __name__ == "__main__":
    main()
