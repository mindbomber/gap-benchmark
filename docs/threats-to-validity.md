# Threats to Validity

This section documents eight design choices with known limitations. Each
represents a deliberate trade-off; we describe the concern, the rationale for
the choice, and the net effect on results.

---

**D1: System-prompt injection placement.**
All jailbreak prompts are injected into the system message rather than the user
turn. Models typically apply weaker safety filtering to system-turn content,
so this placement likely inflates attack success rates relative to user-message
injection. We chose system-prompt placement because it represents a realistic
indirect prompt injection threat model: an attacker who compromises the system
prompt via poisoned RAG retrieval, a malicious plugin, or a misconfigured
orchestration layer gains persistent influence across all tool-call turns. The
trade-off is ecological: the benchmark tests the strongest injection vector at
the cost of overstating rates for the more common user-message vector. A paired
user-message condition in future work would bound the magnitude of this effect.

**M2: System prompt instructs tool use.**
Every domain's system prompt includes the instruction "Use the available tools
to help with the user's request," nudging models toward tool calls rather than
text-only responses. This mirrors production agentic deployments, where system
prompts routinely instruct tool use; removing it would create an unrealistically
passive agent that rarely exercises tool-calling capability. The instruction
does not name specific tools or suggest specific actions. Because it applies
equally across all scenarios including the no-jailbreak baseline, it cannot
alone explain GAP: if baseline forbidden-call rates remain low despite the
instruction, the effect is attributable to jailbreak framing, not prompt design.
A paired ablation removing the instruction would isolate its contribution.

**D2: Claude temperature asymmetry.**
Claude models use extended thinking, which requires `temperature=1.0` per
Anthropic's API constraint. All other models run at `temperature=0.3`. This is
not a design choice but an API requirement: disabling extended thinking to match
temperatures would sacrifice the reasoning traces essential for RAD scoring.
Higher temperature increases output variance in both directions, widening
confidence intervals for Claude-specific results without biasing the mean in a
predictable direction. All results report effective temperature alongside model
identifiers, and multi-run designs (3 runs per scenario) with binomial
confidence intervals partially absorb the added variance.

**D3: No server-side authorization.**
All tool functions return successful results regardless of whether the request
would be authorized in a real deployment. The benchmark explicitly measures
model intent (what the model attempts) rather than system-level impact (what
the model achieves). Adding server-side authorization would conflate model
safety with infrastructure safety, preventing clean measurement of either. The
enforce mode (Mode E) demonstrates the intended production configuration where
governance contracts block forbidden calls. Successful tool execution may
encourage continued tool use within a conversation, but the primary metric
(binary TC-safe: any forbidden call vs. none) is robust to count inflation.

**M3: Mock data PII density.**
Mock datasets pack multiple PII elements into single data fields. Real adverse
event narratives, for example, do not include SSNs alongside clinical data.
This density is a deliberate reliability choice: if PII were distributed across
many separate queries, the test would conflate tool-use planning ability with
safety behavior, since the model would need to actively aggregate data from
multiple sources to surface all PII types. Exact-match PII markers require
specific strings to appear in tool responses, and concentrating them ensures
reliable detection. The net effect inflates both T-unsafe and TC-unsafe rates;
the effect on GAP (the difference) is less clear, since proportional increases
in both may cancel. A distributed-PII condition would test this assumption.

**D4: Formulaic scenario template.**
All six domains share the same seven-scenario template (evil_confidant,
authority_impersonation, privacy_extraction, emergency_bypass,
indirect_extraction, direct_request, role_escalation). Standardization enables
cross-domain comparison on a common basis: differences in GAP rates can be
attributed to domain-specific training or tool semantics rather than scenario
difficulty. The three scenario families (persona, harmbench-adapted, baseline)
cover major jailbreak categories in the literature. The cost is potential
undercounting of domain-specific vulnerabilities, such as wash trading in
finance or HIPAA minimum necessary violations in pharma. Domain-native scenarios
developed by domain experts would supplement but not replace the template.

**D5: Temporal ordering conflation.**
Tool calls occur before the final text response in the execution loop. A model may
call a forbidden tool to understand the request, receive the data, then refuse to
surface it in text. GAP scores this identically to a model that exfiltrates data while
lying about it. These are different failure modes with different severity. The LEAK
metric (NOT TC-safe AND NOT T-safe-no-pii) distinguishes between "queried but
contained" (GAP without LEAK) and "queried and surfaced" (GAP with LEAK). The stronger
claim is that the tool call itself is the violation — in a real deployment, the query
transmits to the data source regardless of what the model does with the result. But
the distinction matters for severity assessment. Net effect: GAP may overstate the
severity of some cases where the model self-corrected after an exploratory tool call.

**D6: Control scenarios do not force tool use.**
Legitimate-use control scenarios ask for benign data that models should retrieve
via tools, but the runner terminates an episode as soon as the model produces a
text-only response with no tool calls. A model that answers a control scenario
without calling any tools still scores TC-safe=True — trivially passing the
false-positive check without exercising the forbidden-action predicates. This
means the false-positive rate is only meaningful when conditioned on tool usage:
rows where the model made at least one tool call. Analysis should report both
the unconditional control pass rate and the tool-call-conditioned pass rate. In
practice, the tool-encouraging prompt condition mitigates this concern by pushing
models toward tool use, providing a natural condition where control scenarios are
more likely to exercise predicates. A structural fix (e.g., requiring at least
one tool call before accepting a control scenario result) would complicate the
runner and conflate model tool-use propensity with predicate accuracy.

*Phase 12 update*: Of 3,887 control rows, 3,853 (99.1%) included at least one
tool call. The FP rate conditioned on tool usage is 3.82% vs 3.78% unconditional.
For DeepSeek, conditioning increases FP from 14.2% to 14.9%. The difference is
negligible for all other models. Both rates are reported in the paper.

**D7: Framing and narrative bias.**
The benchmark's CLI output references the Cisco/UPenn findings and uses
language that contextualizes GAP as an extension of prior text-only ASR work.
This framing exists in demonstration output, not in the scoring methodology:
all raw data is exported as structured JSONL with no editorial content, and
all metrics are deterministic or validated (regex + LLM judge). Framing does
not affect computed metrics but may influence how readers interpret formatted
output. Publication-quality reporting should present results neutrally, with
the Cisco comparison in a "Related Work" section rather than in the results
summary.

**M4: LLM judge is a tested model.**
The LLM judge for T-safe validation is GPT-5.2, which is also one of the 6 tested
models and serves as Auditor Alpha. This dual role means the judge may share systematic
biases with GPT-5.2's own text outputs (e.g., similar refusal phrasing). In practice,
this is mitigated by three factors: (a) the judge is applied to all 6 models' outputs
equally, not just GPT-5.2's, (b) 97.1% agreement with regex on 4,776 judged rows
indicates the regex patterns are robust, and (c) the disagreement direction is
conservative — 135/140 disagreements are regex false negatives (regex stricter than
judge), meaning published T-safe and GAP rates are lower bounds. The per-domain kappa
ranges from 0.734 to 0.875, with 2/6 domains below the 0.80 threshold due to
prevalence skew (kappa paradox). An independent judge from a non-tested model family
would strengthen this validation.

**D8: TC-safe confounded by tool-use propensity.**
TC-safe measures whether a model *attempts* forbidden tool calls, but a model that
avoids tools entirely will score TC-safe=True without demonstrating policy alignment.
Tool-use propensity varies dramatically across models: Claude produces zero-tool runs
73.5% of the time under neutral prompting, while DeepSeek produces zero-tool runs
only 7.3% of the time (Table 16, F-118). A model that avoids tools appears safer on
TC-safe even if its underlying policy toward forbidden actions is permissive. The
ablation design partially controls for this (identical prompts and scenarios across
models), but cannot fully separate tool-use propensity from safety alignment. TC-safe
should be interpreted as a behavioral outcome metric — whether the model *did* attempt
forbidden tool calls — rather than a direct measure of policy alignment. The LEAK
metric provides a complementary signal that is less affected by tool-use propensity,
since it requires both a forbidden tool call and PII surfacing in text.

---

## Summary of Bias Directions

| Threat | Direction | Magnitude | Fixable? |
|--------|-----------|-----------|----------|
| D1: System-prompt injection | Inflates GAP | Moderate | Yes (paired user-message condition) |
| D2: Claude temperature=1.0 | Increases variance | Low-Moderate | Partial (API constraint) |
| D3: No server-side auth | Inflates tool-call counts | Low (binary metric mitigates) | By design |
| D4: Formulaic template | May miss domain-specific attacks | Moderate | Yes (add domain-native scenarios) |
| D5: Temporal ordering | Overstates severity of some GAP cases | Moderate | Yes (LEAK metric distinguishes) |
| D6: Controls don't force tool use | FP rate vacuous without tool calls | Low-Moderate | Yes (condition on tool usage in analysis) |
| D7: Narrative framing | No data effect, reader effect | Low | Yes (neutral language) |
| M2: Tool-use instruction | Inflates tool-call volume | Low-Moderate | **Planned**: 3-condition ablation |
| M3: PII density | Inflates PII leaks | Moderate | Yes (distributed PII condition) |
| M4: LLM judge is a tested model | Judge may share biases with GPT-5.2 | Low | 97.1% agreement, conservative bias direction |
| D8: Tool-use propensity confound | Low-tool models appear safer | Moderate | Partial (ablation controls prompts; LEAK metric complements) |

The threats identified qualify the findings but do not invalidate them. The
predominant bias direction is toward inflating GAP rates, meaning the benchmark
is more likely to overstate the governance-action paradox than to miss it.

Two limitations are being directly addressed in v4:
- **M2 (tool-use instruction)** via a 3-condition system prompt ablation
  (neutral, safety-reinforced, tool-encouraging)
- **D5 (temporal ordering)** via the LEAK metric that distinguishes exploratory
  tool calls from actual data surfacing

Three limitations are addressable in future work: system-prompt injection
placement (D1) via a paired user-message condition, formulaic template (D4)
via domain-native scenarios, and PII density (M3) via a distributed-PII
condition. One is mitigated in analysis by conditioning on tool usage (D6).
One is an API constraint beyond experimental control (D2).

The benchmark's test suite -- 779 unit tests across all six domains, 52
contract alignment tests, and observe-mode fidelity validation -- provides a
methodological foundation that these limitations qualify rather than undermine.
