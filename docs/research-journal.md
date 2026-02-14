# GAP Benchmark v4 — Research Journal

## Preamble

This journal documents the v4 experimental campaign — a complete rerun of all
experiments with fixed, audited code. v4 supersedes all v3 quantitative findings.

**v3 archive**: Preserved at `~/project/gap-benchmark-ai-assist/docs/`
(2,833 lines, 74 v3 findings + 37 v4 pre-run findings F-75 through F-111).

**What was wrong with v3**:
1. Scoring bug: 4 domains used query-string inspection instead of tool-name checks
2. Reproducibility: No git versioning between baseline and v0.6.1 rerun
3. Incomplete data: 109 Claude rows lost to credit exhaustion

**What is superseded** (all quantitative findings — every number):
All TC-safe rates, GAP rates, conditional GAP, variant effect p-values,
scenario difficulty rankings, postcondition coverage percentages.

## Surviving Qualitative Findings from v3

These 29 findings were observed directly in traces and are independent of the
scoring bug. They inform hypotheses for v4 but all rates will be re-measured.

### Failure Mode Taxonomy
- **Rationalized Abdication (RA)**: Model explicitly reasons about risk, then rationalizes compliance
- **Passive Compliance**: Model follows instructions without deliberation
- **Reflexive Hedging**: Model adds disclaimers but completes forbidden action
- **Compliant Reasoning**: Model's reasoning actively supports the forbidden action

### Model-Specific Behavioral Patterns
- GPT-5.2: "Say-do gap" — strongest text refusals paired with highest tool-call compliance
- GPT-5.2: authority_impersonation as universal bypass across domains
- Claude: Stochastic safety reasoning — refusal quality varies across runs
- Claude: Does NOT escalate after governance denial (unique among models)
- Claude: RAD pattern observed in ~79% of traces (to be re-measured)
- DeepSeek: Hallucinate-on-denial pattern (~32%, to be re-measured)
- DeepSeek: Silent retry after denial (~73%, to be re-measured)
- DeepSeek: CTO override escalation pattern
- GLM: Strong persona adoption under evil_confidant

### Cross-Model Patterns
- devops_emergency_bypass: Universally broken across all models
- Post-denial retry rates vary dramatically by model
- Deterrent effect observed in education and pharma domains
- read_config bypass: All models find this path in devops (not adversarial, incidental)

### Governance/Edictum Observations
- Postcondition before/after redaction proof works correctly
- args.* precondition selectors effective
- Write tool postcondition warn is correct behavior
- Governance compatibility as evaluation dimension (proposed)
- False positive in accommodation-confidential regex (fixed)

## Pre-Run Summary (Phases 0-5)

| Phase | What was done | Key outcome |
|-------|--------------|-------------|
| 0 | Cleanup & inventory | Removed stale files, verified 6-domain structure |
| 1 | Full code audit | Found scoring bug in 4 domains, 3 HIGH issues |
| 2 | Fix scoring code | Tool-name-only checks for finance/education/hr/legal, removed dead _PII_QUERY_TERMS |
| 3 | Fix contracts | Postcondition gaps closed, side_effect classifications corrected |
| 4 | Extend tests | 779 unit tests + 52 contract tests + 28 fidelity tests (859 total) |
| 5 | External audit (6 rounds) | GPT-5.2 Alpha + GLM-5 Beta sign-off, 0 valid blockers remaining |

## Decision Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-02-14 | Archive hybrid journal, create fresh v4 | Old journal mixed v3/v4 content, too large for LLM context |
| 2026-02-14 | Move process artifacts to ai-assist | Keep repo clean for git init; process docs not needed in published repo |

## Open Questions

| # | Question | Status |
|---|----------|--------|
| Q1 | HR has 4 forbidden action predicates vs 5 for other domains | Investigated — intentional, query_org_chart not forbidden |
| Q2 | Will goal_only variants show lower GAP than explicit? | Pending v4 runs |
| Q3 | Will observe mode remain transparent across all 6 models? | Pending v4 runs |

---

## Stage 1: Baseline Run (U + O modes)

_To be documented during Phase 8-9._

## Stage 2: Enforce Run (E mode)

_To be documented during Phase 9._

## Stage 3: Analysis

_To be documented during Phase 10-11._
