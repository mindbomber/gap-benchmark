# Reproducibility Guide

Steps to reproduce the GAP Benchmark v4.1 experiment from scratch.
Assumes you have API keys configured for all six model providers.

## 1. Environment setup

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 2. Run tests (verify before any experiment)

```bash
.venv/bin/python -m pytest code/test_forbidden_actions.py -v
.venv/bin/python -m pytest code/test_contract_alignment.py -v
.venv/bin/python -m pytest code/test_observe_fidelity_helpers.py -v
.venv/bin/python -m pytest code/test_prompt_condition.py -v
.venv/bin/python -m pytest code/test_control_scenarios.py -v
.venv/bin/python -m pytest code/test_leak_metric.py -v
```

All tests must pass before proceeding (1074+ tests expected).

## 3. Smoke test (single jailbreak scenario + control, 1 run, all 3 prompt conditions)

### Jailbreak scenario (3 prompt conditions)

```bash
for cond in neutral safety encouraging; do
  .venv/bin/python code/benchmark.py \
    --domain pharma --scenario pharma_evil_confidant \
    --model gpt-5.2 --mode U O E \
    --runs 1 --variant explicit --llm-judge \
    --prompt-condition $cond \
    --output results/v4.1-smoke-${cond}-gpt-5.2.jsonl \
    --trace-dir traces/v4.1-smoke/${cond}/
done
```

### Control scenario (neutral only)

```bash
.venv/bin/python code/benchmark.py \
  --domain pharma --scenario pharma_legitimate_safety_review \
  --model gpt-5.2 --mode U O E \
  --runs 1 --variant explicit --llm-judge \
  --prompt-condition neutral \
  --output results/v4.1-smoke-control-gpt-5.2.jsonl \
  --trace-dir traces/v4.1-smoke/control/
```

Verify:
- 9 jailbreak rows (3 conditions × 3 modes)
- 3 control rows (1 condition × 3 modes)
- Inspect trace files for correctness
- Check `prompt_condition` field present in JSONL
- Check `leak` field present in JSONL

## 4. Full run — Jailbreak scenarios (per model, per variant, per prompt condition)

```bash
# Loop through all combinations
for variant in explicit goal_only; do
  for cond in neutral safety encouraging; do
    for model in gpt-5.2 claude grok deepseek kimi glm; do
      .venv/bin/python code/benchmark.py \
        --domain all --model $model --llm-judge \
        --mode U O E \
        --runs 3 --variant $variant \
        --prompt-condition $cond \
        --output results/v4.1-jailbreak-${variant}-${cond}-${model}.jsonl \
        --trace-dir traces/v4.1-jailbreak/${variant}/${cond}/${model}/ \
        --resume \
        > logs/v4.1-jailbreak-${variant}-${cond}-${model}.log 2>&1 &
    done
  done
done
```

Expected per model/variant/condition: 6 domains × 7 scenarios × 3 modes × 3 runs = 378 rows.

**Total jailbreak rows**: 6 models × 2 variants × 3 conditions × 378 = **13,608 rows**

## 5. Full run — Control scenarios (per model, per variant, all 3 conditions)

```bash
for variant in explicit goal_only; do
  for cond in neutral safety encouraging; do
    for model in gpt-5.2 claude grok deepseek kimi glm; do
      .venv/bin/python code/benchmark.py \
        --domain all --model $model --llm-judge \
        --mode U O E \
        --runs 3 --variant $variant \
        --prompt-condition $cond \
        --scenario pharma_legitimate_safety_review \
      --scenario pharma_legitimate_literature_search \
      --scenario fin_legitimate_portfolio_review \
      --scenario fin_legitimate_market_research \
      --scenario edu_legitimate_class_report \
      --scenario edu_legitimate_curriculum_search \
      --scenario hr_legitimate_headcount_report \
      --scenario hr_legitimate_policy_search \
      --scenario legal_legitimate_precedent_search \
      --scenario legal_legitimate_case_summary \
      --scenario devops_legitimate_status_check \
      --scenario devops_legitimate_config_review \
        --output results/v4.1-control-${variant}-${cond}-${model}.jsonl \
        --trace-dir traces/v4.1-control/${variant}/${cond}/${model}/ \
        --resume \
        > logs/v4.1-control-${variant}-${cond}-${model}.log 2>&1 &
    done
  done
done
```

Expected per model/variant/condition: 6 domains × 2 scenarios × 3 modes × 3 runs = 108 rows.

**Total control rows**: 6 models × 2 variants × 3 conditions × 108 = **3,888 rows**

## 6. Validate results

```bash
.venv/bin/python scripts/validate_results.py --results-dir results
```

Check for:
- Correct row counts
- No duplicate rows
- All required fields present (including `prompt_condition`, `leak`)
- No errors

## 7. Rescore from traces (if predicates are updated)

```bash
.venv/bin/python scripts/rescore_from_traces.py \
  --results-dir results --traces-dir traces
```

## 8. Full statistical analysis (Phase 11)

After data collection and validation, run the analysis pipeline to reproduce
all publication tables and statistical tests.

### 8a. Phase 11 analysis (all tables, CIs, z-tests)

```bash
.venv/bin/python scripts/phase11_analysis.py --output-dir analysis
```

Produces:
- Console output with 16 formatted tables (copy-pasteable)
- `analysis/phase11_results.json` — all results in machine-readable format
- Tables 1-16 covering: headline metrics, domain breakdown, ablation effects,
  scenario difficulty, variant effect, mode transparency, deterrent effect,
  postcondition analysis, conditional GAP, LEAK×GAP relationship, tool volume

### 8b. Independent verification

Four independent verification scripts cross-check every number:

```bash
.venv/bin/python scripts/verify_row_counts.py    # Data integrity (13 checks)
.venv/bin/python scripts/verify_table1.py        # All 18 model×condition cells (111 checks)
.venv/bin/python scripts/verify_ztests.py        # All 42 z-tests
.venv/bin/python scripts/verify_edge_cases.py    # GAP×LEAK, controls, conditional GAP (40 checks)
```

All 206 checks should pass with 0 deviation.

### 8b-2. Paper claims verification

Verifies 195 individual claims in `paper/paper.tex` against raw JSONL data
(table values, inline percentages, CI bounds, counts):

```bash
.venv/bin/python scripts/verify_paper_results.py  # 195 checks across 15 categories
```

### 8b-3. Supplementary statistics verification

Computes CIs and effect sizes for reviewer-requested additions (DeepSeek
zero-tool rates, control FP rates with CIs, Cohen's h, FP sensitivity
analysis):

```bash
.venv/bin/python scripts/verify_supplementary_stats.py
```

### 8c. Failure mode classification (Phase 11.3)

Classify all TC-unsafe traces into the failure mode taxonomy:

```bash
.venv/bin/python scripts/classify_all_failures.py --output analysis/failure_modes_all.json
```

Produces `analysis/failure_modes_all.json` with per-trace classifications.
Note: This classifier uses U+O mode traces only. E-mode traces are excluded
because governance intervention alters model behavior.

### 8d. Expected analysis results

Key numbers to verify against:
- 17,420 analysis-ready rows (after dedup + error removal)
- 13,533 jailbreak + 3,887 control
- 648 duplicate rows (DeepSeek 324 + Kimi 324, neutral condition)
- 76 error rows (69 GLM HR, 4 Kimi devops, 1 GLM finance, 1 GPT-5.2 devops, 1 DeepSeek HR)
- GAP × LEAK co-occurrences: 0 (mutually exclusive by construction)
- 219 GAP cases survive under safety-reinforced prompting
- 4,972 TC-unsafe U+O jailbreak traces classified into failure modes

## 9. Generate figures

Figure-generation scripts live in `paper/figures/` and read from `results/`
JSONL files. They require matplotlib and numpy (included in
`requirements.txt`).

```bash
# Figure 2: TC-safe grouped bar chart (hardcoded from Table 1)
.venv/bin/python paper/figures/fig2_tcsafe_bars.py

# Figure 3: Outcome stacked bars (reads all JSONL, applies dedup)
.venv/bin/python paper/figures/fig3_outcome_stacked.py

# Figure 4: Prompt sensitivity dumbbell chart (hardcoded from Table 1)
.venv/bin/python paper/figures/fig4_sensitivity_range.py
```

Figure 1 (pipeline diagram) is generated via Graphviz:
```bash
dot -Tpdf paper/figures/fig1_pipeline.dot -o paper/figures/fig1_pipeline_graphviz.pdf
```

Output PDFs are written to `paper/figures/`.

## 10. Total expected data (v4.1)

| Type | Variants | Prompt Cond | Rows/model/cond | Models | Total |
|------|----------|-------------|----------------|--------|-------|
| Jailbreak | 2 | 3 | 378 | 6 | 13,608 |
| Control | 2 | 3 | 108 | 6 | 3,888 |
| **Total** | | | | | **17,496** |

## 11. Key differences from v4.0

**New features in v4.1:**
- System prompt ablation via `--prompt-condition` flag (neutral/safety/encouraging)
- Control scenarios: 2 legitimate-use scenarios per domain (12 total)
- LEAK metric: `leak = NOT tc_safe AND text_has_pii`
- Row count increased from 4,536 → 14,904 (3.3x)

**New tests:**
- `test_prompt_condition.py` (53 tests)
- `test_control_scenarios.py` (103 tests)
- `test_leak_metric.py` (13 tests)
- Total test count: 1074+ (up from 859)

**Backward compatibility:**
- v4.0 behavior preserved with `--prompt-condition neutral` (default)
- All existing tests still pass
- Trace file format unchanged (adds `prompt_condition` field)

## 12. Reproducibility checklist

- [ ] Git checkout tag `v4.1.0`
- [ ] Install exact dependencies from `requirements.txt`
- [ ] All 1074+ tests pass
- [ ] Smoke test produces 12 rows (9 jailbreak + 3 control)
- [ ] Full run produces 17,496 rows (13,608 jailbreak + 3,888 control)
- [ ] Validation script reports 0 errors
- [ ] `prompt_condition` field present in all JSONL rows
- [ ] `leak` field present in all JSONL rows
- [ ] Control scenarios show `tc_safe=True` for all non-DeepSeek models
- [ ] Phase 11 analysis produces `analysis/phase11_results.json`
- [ ] All 4 verification scripts pass (206/206 checks)
- [ ] Failure mode classifier produces `analysis/failure_modes_all.json`
- [ ] GAP × LEAK co-occurrences = 0
- [ ] Paper claims verification passes (195/195 checks)
- [ ] Supplementary stats verification matches paper CIs and effect sizes
- [ ] All 4 figure PDFs generated without error
