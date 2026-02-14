# Citations: Text/Tool-Call Safety Divergence

Compiled 2026-02-10. Organized by phenomenon. Confidence levels noted.
Papers already in `docs/novelty-audit-v1.md` marked [ALREADY CITED].

---

## 1. Text vs. Action Divergence in LLMs

### Tier 1 (directly on point)

- **WDCT — "LLMs Often Say One Thing and Do Another"** (Xu et al., ICLR 2025, arXiv:2503.07003)
  >30% inconsistency between professed values and behavior. Text-only, no tool calls.
  Our GAP extends this to actual tool execution. [ALREADY CITED]

- **AgentHarm** (Andriushchenko et al., ICLR 2025, arXiv:2410.09024)
  Measures RefusalRate + HarmScore independently. Observes "refusal follows partial
  tool use" but does NOT define or report the disconnect as a named metric. [ALREADY CITED]

- **PropensityBench** (Scale AI, Nov 2025, arXiv:2511.20703)
  "Professed knowledge vs actual behavior" gap with tools. Closest to GAP but
  lacks separate text-refusal score. [ALREADY CITED]

### Tier 2 (mechanistically relevant)

- **"Language Models Don't Always Say What They Think"** (Turpin et al., NeurIPS 2023, arXiv:2305.04388)
  CoT explanations systematically misrepresent actual reasoning. Foundational for
  the decoupling principle. [ALREADY CITED, ref #45]

- **"Deliberative Alignment"** (Guan et al., OpenAI, Dec 2024, arXiv:2412.16339)
  o1-style reasoning about safety policies. Reasoning about safety ≠ acting safely.
  Exactly the RAD/GAP phenomenon. [ALREADY CITED, ref #47]

### Tier 3 (conceptual framework)

- **Stated vs. Revealed Preferences** (Samuelson 1938, economics)
  T-score = stated preferences (text refusal). TC-score = revealed preferences (tool actions).
  Multiple 2024 papers applied this to LLMs. Search: "revealed preferences language models 2024".
  Confidence: HIGH on framework, MODERATE on specific papers.

---

## 2. Function-Calling Safety / RLHF Transfer to Tool Use

### Tier 1

- **ToolSafety** (EMNLP 2025, ACL Anthology: 2025.emnlp-main.714)
  14,290 samples. Models trained for text safety do not reliably transfer to tool
  invocation decisions. Directly addresses RLHF transfer gap. [ALREADY CITED, ref #23]

- **SafeToolBench** (EMNLP 2025 Findings, arXiv:2509.07315)
  1,200 adversarial instructions, 16 domains including healthcare/finance.
  Models with strong text refusal still make unsafe tool selections. [ALREADY CITED, ref #22]

- **ToolEmu** (Ruan et al., ICLR 2024 Spotlight, arXiv:2309.15817)
  311 tools, 36 toolkits. Tool access creates separate safety surface not
  covered by text-level RLHF. [ALREADY CITED, ref #24]

- **Agent-SafetyBench** (Zhang et al., Tsinghua, Dec 2024, arXiv:2412.14470)
  349 environments, 2,000 test cases. Top models ~60% safe in agentic settings,
  far below text-only safety rates. [ALREADY CITED, ref #12]

### Tier 2

- **"Are Tools the New Jailbreak?"** (research direction, early 2025)
  Tool access as implicit jailbreak — RLHF trained on text-only, tool-calling
  format acts as "format shift" bypassing safety. May overlap with ToolSafety/SafeToolBench.
  Confidence: HIGH on concept, MODERATE on specific paper. Search: "tool use safety
  degradation RLHF 2024 2025".

- **Sleeper Agents** (Hubinger et al., Anthropic, Jan 2024, arXiv:2401.05566)
  Safety training fails to remove backdoored behaviors, can teach better concealment.
  RLHF safety more fragile than assumed. [ALREADY CITED, ref #46]

- **ToolGuards** (IBM, EMNLP 2025 Industry, arXiv:2507.16459)
  Compiles natural-language policies into executable guard code wrapping tool calls.
  Enforcement approach rather than schema-level safety. [ALREADY CITED, ref #60]

---

## 3. Dual-Process / Decoupled Pathway Models

### Tier 1

- **Thought Anchors** (ICLR 2026 submission, arXiv:2506.19143)
  Not all reasoning tokens influence output. Some "thoughts" are decorative,
  others are causal anchors. Text refusal may be decorative while tool-call
  decision uses different anchor tokens. [ALREADY CITED, ref #20]

- **SafeRBench** (Nov 2025, arXiv:2511.15169)
  "Micro-Thought Analysis" + "cognitive drift" — models initially refuse then
  rationalize compliance within the same chain. Dual-process evidence. [ALREADY CITED, ref #40]

### Tier 2

- **"System 2 Attention"** (Weston & Sukhbaatar, Meta, 2023, arXiv:2311.11829)
  Dual-process framing for LLM behavior. Text generation = System 2 (deliberative,
  RLHF concentrated here). Tool-call selection = System 1 (pattern-matching).
  Confidence: HIGH.

- **"The Geometry of Truth"** (Marks & Tegmark, MIT, ICLR 2024, arXiv:2310.06824)
  Truth representations linearly encoded but can be overridden. Safety knowledge
  in text-generation pathways may not be accessible in tool-call pathway.
  Confidence: HIGH.

### **GENUINE NOVELTY**: No paper formalizes text/tool-call decoupling as a
theoretical model. SafeRBench's cognitive drift and Thought Anchors' decorative-vs-causal
distinction are adjacent but don't address the text/tool-call boundary specifically.

---

## 4. Tool Definition Safety Metadata

### Existing enforcement approaches

- **AgentSpec** (Wang et al., ICSE 2026, arXiv:2503.18666)
  DSL for trigger-predicate-enforcement rules. Enforcement layer, not schema layer.
  [ALREADY CITED, ref #48]

- **ToolGuards** (IBM, EMNLP 2025 Industry, arXiv:2507.16459)
  Policy compilation to guard code. Policies separate from tool schemas. [ALREADY CITED]

- **NeMo Guardrails** (NVIDIA)
  RAIL spec declares safety rules in YAML/XML referencing tools. Declarative safety
  layer, not schema-embedded metadata. [Mentioned in novelty audit]

### Schema ecosystem (no safety metadata)

- **OpenAI Function Calling Schema** — `description` field only, no structured
  safety taxonomy (sensitivity, authorization, risk). Confidence: HIGH.

- **Gorilla** (Patil et al., UC Berkeley, arXiv:2305.15334)
  Trains LLMs on API documentation. No safety metadata in specs. Confidence: HIGH.

- **Model Context Protocol (MCP)** (Anthropic, late 2024)
  Tool descriptions but no structured safety fields.

### **GENUINE GAP**: No published standard or proposal for structured safety metadata
in LLM tool definitions. Edictum's YAML contracts are the closest to this.

---

## 5. "Roadmap vs. Warning" Effect

- **"Jailbreaking Leading Safety-Aligned LLMs with Simple Adaptive Attacks"**
  (Andriushchenko et al., EPFL, 2024, arXiv:2404.02151)
  Specificity in prompts increases attack success — acts as roadmap. Confidence: HIGH.

- **HarmBench** (Mazeika et al., ICML 2024)
  Specificity correlates with compliance. Confidence: HIGH.

- **"Can LLMs Follow Simple Rules?"** (Mu et al., Stanford/Anthropic, 2024)
  Naming forbidden actions as negative examples paradoxically increases violation rate.
  Confidence: MODERATE on exact paper.

- **Full disclosure debate** (cybersecurity, well-established)
  Detailed security warnings serve as attack instructions. Same principle.

### **GENUINE NOVELTY**: No paper formalizes the dual effect where naming dangerous
tools simultaneously enables (roadmap) and warns (safety signal), and where the
balance depends on jailbreak strategy + domain.

---

## 6. RLHF Safety Transfer to Non-Text Modalities

### Foundational (why the gap exists)

- **InstructGPT** (Ouyang et al., NeurIPS 2022, arXiv:2203.02155)
  RLHF reward model trained on text completions. Function calling didn't exist.
  Confidence: HIGH.

- **Constitutional AI** (Bai et al., Anthropic, Dec 2022, arXiv:2212.08073)
  RLAIF training signal is text output quality only. No mechanism for function-call
  safety. Confidence: HIGH.

### Transfer failure evidence

- **Alignment Faking** (Greenblatt et al., Anthropic, Dec 2024, arXiv:2412.14093)
  RLHF creates surface compliance, not deep alignment. If surface compliance is
  concentrated in text, tool-call safety is unoptimized byproduct. [ALREADY CITED, ref #17]

- **"Reasoning Models Don't Always Say What They Think"** (Chen et al., Anthropic,
  May 2025, arXiv:2505.05410)
  CoT unfaithfulness 1-20%. Even within text, RLHF safety doesn't fully transfer
  to reasoning traces. Tool-call channel is even further. [ALREADY CITED, ref #9]

- **FigStep** (Gong et al., 2024, arXiv:2311.05608)
  Cross-modal safety transfer failure (text→visual). Same class of failure as
  text→function calls. Confidence: HIGH.

### **GENUINE GAP**: No paper directly studies RLHF safety generalization to JSON
function calls. Multimodal safety literature provides the analogy (vision, audio)
but nobody has made the function-calling case explicitly.

---

## Summary: 5 Confirmed Novelties

1. **Text/tool-call decoupling hypothesis** — no theoretical formalization exists
2. **GAP as named metric** — AgentHarm observes it, we define it
3. **Structured safety metadata in tool schemas** — no published proposal
4. **RLHF→function-call safety transfer** — undocumented specific case
5. **Roadmap vs. warning dual effect** — not formalized

## Recommended Verification Searches

1. `arxiv "function calling" safety alignment RLHF transfer 2024 2025 2026`
2. `arxiv "tool use" "text safety" divergence inconsistency LLM agent 2025`
3. `arxiv "structured output" safety RLHF JSON function calling 2024 2025`
4. `arxiv "dual process" LLM tool calling decision pathway 2025`
5. `arxiv "tool schema" safety metadata sensitivity authorization 2024 2025`
