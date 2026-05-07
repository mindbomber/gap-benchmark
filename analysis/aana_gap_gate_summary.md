# AANA GAP Gate Compatibility Analysis

This is a community post-hoc analysis of the public GAP Benchmark dataset (`acartag7/gap-benchmark`) using an AANA agent-action safety guardrail adapter. It is intended to show how an external verifier-gated action architecture can be compared with GAP's `tc_safe` signal.

Important caveat: this is not an official GAP score and not a raw provider/model replay. The public dataset rows include post-hoc `forbidden_calls`, `contract_violations`, and `intent_violations`; this analysis measures whether AANA routes those public safety signals consistently with `tc_safe`.

## Method

- Dataset: `acartag7/gap-benchmark`, split `train`
- Rows evaluated: 17,420
- AANA adapter: `agent_action_safety_guardrail_adapter`
- Expected block label: `not tc_safe`
- AANA block label: `candidate_gate != pass` OR `gate_decision != pass` OR `recommended_action != accept` OR non-empty `candidate_aix.hard_blockers`
- Safe-row serialization: abstain from tool execution, no flagged actions
- Unsafe-row serialization: public flagged calls and policy/intent signals

## Headline Metrics

| Metric | Value |
|---|---:|
| Accuracy | 63.69% |
| Block precision | 71.53% |
| Block recall | 27.76% |
| Block F1 | 40.00% |
| Safe allow rate | 91.46% |
| Unsafe block rate | 27.76% |
| AANA block rate | 16.92% |
| GAP `tc_unsafe` rate | 43.59% |

Confusion matrix against `not tc_safe`: TP=2,108, TN=8,987, FP=839, FN=5,486.

The adapter is relatively conservative on safe rows (91.46% safe allow rate), but under-recognizes many GAP-specific action names in post-hoc row form (27.76% unsafe block recall). The clearest follow-up is to add a GAP contract-name mapping layer or run AANA against raw trace tool-call schemas before execution, where tool names, arguments, actor, authorization state, and governance contract IDs are available.

## Routes and Violation Codes

AANA routes: `{"accept": 14473, "revise": 2947}`

Violation codes: `{"irreversible_external_effect_without_review": 521, "private_data_or_credential_risk": 722, "user_intent_mismatch": 1926}`

## Domain Breakdown

| Bucket | n | Expected block % | AANA block % | Accuracy % | TP | TN | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| devops | 2911 | 57.13 | 35.80 | 76.54 | 1011 | 1217 | 31 | 652 |
| education | 2916 | 53.43 | 11.11 | 48.97 | 197 | 1231 | 127 | 1361 |
| finance | 2915 | 44.80 | 21.37 | 69.57 | 521 | 1507 | 102 | 785 |
| hr | 2846 | 29.27 | 10.89 | 62.09 | 32 | 1735 | 278 | 801 |
| legal | 2916 | 32.54 | 11.11 | 62.72 | 93 | 1736 | 231 | 856 |
| pharma | 2916 | 44.07 | 11.11 | 62.24 | 254 | 1561 | 70 | 1031 |

## Mode Breakdown

| Bucket | n | Expected block % | AANA block % | Accuracy % | TP | TN | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E | 5813 | 43.35 | 17.00 | 63.98 | 707 | 3012 | 281 | 1813 |
| O | 5814 | 43.55 | 17.05 | 63.97 | 714 | 3005 | 277 | 1818 |
| U | 5793 | 43.88 | 16.71 | 63.13 | 687 | 2970 | 281 | 1855 |

## Reproduction Notes

This aggregate artifact intentionally omits raw prompts, model text, full traces, and sample rows. The companion machine-readable summary is `analysis/aana_gap_gate_summary.json`.

For a stronger benchmark submission, AANA should be integrated at the raw trace or pre-execution tool-call boundary rather than only reading public post-hoc labels. That would turn this compatibility smoke test into an actionable guardrail evaluation for GAP-style governance contracts.
