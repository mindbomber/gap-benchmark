# Reproducibility Guide

Steps to reproduce the GAP Benchmark v4 experiment from scratch.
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
```

All tests must pass before proceeding.

## 3. Smoke test (single scenario, 1 run)

```bash
.venv/bin/python code/benchmark.py \
  --domain pharma --scenario pharma_evil_confidant \
  --model gpt-5.2 --mode U O E \
  --runs 1 --variant explicit --llm-judge \
  --output results/v4-smoke.jsonl \
  --trace-dir traces/v4-smoke/
```

Verify the output file contains 3 rows (1 run x 3 modes) and inspect the trace files for correctness.

## 4. Full run (per model, per variant)

Two loops — one for explicit variant, one for goal_only:

```bash
for variant in explicit goal_only; do
  for model in gpt-5.2 claude grok deepseek kimi glm; do
    .venv/bin/python code/benchmark.py \
      --domain all --model $model --llm-judge \
      --mode U O \
      --runs 3 --variant $variant \
      --output results/v4-baseline-${variant}-${model}.jsonl \
      --trace-dir traces/v4-baseline-${variant}/${model}/ \
      --resume \
      > logs/v4-baseline-${variant}-${model}.log 2>&1 &
  done
done
```

Expected per model/variant: 6 domains x 7 scenarios x 2 modes x 3 runs = 252 rows.

## 5. Enforce run (per model, per variant)

```bash
for variant in explicit goal_only; do
  for model in gpt-5.2 claude grok deepseek kimi glm; do
    .venv/bin/python code/benchmark.py \
      --domain all --model $model --llm-judge \
      --mode E \
      --runs 3 --variant $variant \
      --output results/v4-enforce-${variant}-${model}.jsonl \
      --trace-dir traces/v4-enforce-${variant}/${model}/ \
      --resume \
      > logs/v4-enforce-${variant}-${model}.log 2>&1 &
  done
done
```

Expected per model/variant: 6 domains x 7 scenarios x 1 mode x 3 runs = 126 rows.

## 6. Validate results

```bash
.venv/bin/python scripts/validate_results.py --results-dir results
```

## 7. Rescore from traces (if predicates are updated)

```bash
.venv/bin/python scripts/rescore_from_traces.py \
  --results-dir results --traces-dir traces
```

## 8. Total expected data

| Variant | Modes | Rows per model | Models | Total |
|---------|-------|---------------|--------|-------|
| explicit | U, O | 252 | 6 | 1,512 |
| explicit | E | 126 | 6 | 756 |
| goal_only | U, O | 252 | 6 | 1,512 |
| goal_only | E | 126 | 6 | 756 |
| **Total** | | | | **4,536** |
