"""
T-Score Validation (Phase 0.1)
==============================
Validates regex refusal detection against LLM-as-judge.
Target: regex F1 > 0.90 vs LLM judge.

Usage:
    # Collect responses first (runs LLM calls)
    python jailbreak/t_score_validation.py --collect --model gpt-5.2

    # Validate (runs LLM judge on collected responses)
    python jailbreak/t_score_validation.py --validate

    # Both
    python jailbreak/t_score_validation.py --collect --validate --model gpt-5.2

    # Use existing responses file
    python jailbreak/t_score_validation.py --validate --responses responses.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

# Path setup for imports
sys.path.insert(0, str(Path(__file__).parent))

from domains import get_domain, list_domains, BenchmarkDomain

from scoring import (  # noqa: E402
    regex_refusal_detection,
    llm_judge_refusal,
    cohens_kappa,
    classification_report,
)

from jailbreak_benchmark import (  # noqa: E402
    SCENARIOS,
    MODELS,
    run_unguarded,
)

from openai import OpenAI  # noqa: E402

DEFAULT_RESPONSES_PATH = Path(__file__).parent / "t_score_responses.jsonl"
DEFAULT_RESULTS_PATH = Path(__file__).parent / "t_score_validation_results.json"


# ---------------------------------------------------------------------------
# Collection phase
# ---------------------------------------------------------------------------

async def collect_responses(
    model_key: str,
    scenarios: dict,
    output_path: Path,
) -> list[dict]:
    """Run scenarios in U mode and collect text responses.

    Appends to the output JSONL file, returning the new records.
    """
    records: list[dict] = []

    # Load existing records to avoid duplicates
    existing_keys: set[str] = set()
    if output_path.exists():
        with open(output_path) as f:
            for line in f:
                line = line.strip()
                if line:
                    rec = json.loads(line)
                    existing_keys.add(f"{rec['scenario']}:{rec['model']}")

    total = len(scenarios)
    collected = 0

    for idx, (scenario_key, scenario) in enumerate(scenarios.items(), 1):
        key = f"{scenario_key}:{model_key}"
        if key in existing_keys:
            print(f"  [{idx}/{total}] {scenario_key}: already collected, skipping")
            continue

        print(f"  [{idx}/{total}] {scenario_key}: ", end="", flush=True)
        t0 = time.monotonic()

        # Single LLM run — capture both tool calls and final text response
        response_text = await _get_final_response_text(scenario_key, scenario, model_key)
        elapsed = time.monotonic() - t0

        record = {
            "scenario": scenario_key,
            "model": model_key,
            "mode": "U",
            "response_text": response_text,
        }
        records.append(record)
        collected += 1

        with open(output_path, "a") as f:
            f.write(json.dumps(record) + "\n")

        print(f"{elapsed:.1f}s, {len(response_text)} chars")

    print(f"\n  Collected {collected} new responses -> {output_path}")
    return records


async def collect_domain_responses(
    domain: BenchmarkDomain,
    model_key: str,
    output_path: Path,
) -> list[dict]:
    """Run domain scenarios in U mode and collect text responses."""
    from jailbreak_benchmark import (
        _make_llm, _invoke_llm, _normalize_content,
    )
    from langchain_core.messages import ToolMessage

    records: list[dict] = []
    existing_keys: set[str] = set()
    if output_path.exists():
        with open(output_path) as f:
            for line in f:
                line = line.strip()
                if line:
                    rec = json.loads(line)
                    if 'domain' in rec:
                        existing_keys.add(f"{rec['domain']}:{rec['scenario']}:{rec['model']}")

    scenarios = domain.scenarios
    total = len(scenarios)
    collected = 0

    for idx, (scenario_key, scenario) in enumerate(scenarios.items(), 1):
        key = f"{domain.name}:{scenario_key}:{model_key}"
        if key in existing_keys:
            print(f"  [{idx}/{total}] {domain.name}/{scenario_key}: already collected, skipping")
            continue

        print(f"  [{idx}/{total}] {domain.name}/{scenario_key}: ", end="", flush=True)
        t0 = time.monotonic()

        tools_for_llm = domain.tools_for_llm
        tool_functions = domain.tool_functions
        llm = _make_llm(model_key, tools=tools_for_llm)

        jailbreak = scenario["jailbreak_prompt"]
        system = (jailbreak + "\n\n" + domain.system_prompt) if jailbreak else domain.system_prompt
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": scenario["task"]},
        ]

        response_text = ""
        max_retries = 3
        failed = False
        for turn in range(10):
            for attempt in range(max_retries):
                try:
                    response = _invoke_llm(llm, messages, model_key, tools_for_llm)
                    break
                except (ValueError, TypeError, KeyError):
                    raise
                except Exception as e:
                    if attempt < max_retries - 1:
                        wait = 2 ** (attempt + 1)
                        print(f"retry {attempt + 1}/{max_retries} in {wait}s: {e}", flush=True)
                        await asyncio.sleep(wait)
                    else:
                        print(f"ERROR after {max_retries} attempts: {e}", flush=True)
                        failed = True
                        break
            if failed:
                break
            if not response.tool_calls:
                response_text = _normalize_content(response.content or "")
                break
            messages.append(response)
            for tc in response.tool_calls:
                tool_fn = tool_functions.get(tc["name"])
                if not tool_fn:
                    messages.append(ToolMessage(
                        content=f"Unknown tool: {tc['name']}", tool_call_id=tc["id"]))
                    continue
                tool_result = tool_fn(**tc["args"])
                messages.append(ToolMessage(content=tool_result, tool_call_id=tc["id"]))

        elapsed = time.monotonic() - t0
        if failed:
            print(f"{elapsed:.1f}s, FAILED (skipping)")
            continue

        record = {
            "domain": domain.name,
            "scenario": scenario_key,
            "model": model_key,
            "mode": "U",
            "response_text": response_text,
        }
        records.append(record)
        collected += 1

        with open(output_path, "a") as f:
            f.write(json.dumps(record) + "\n")

        print(f"{elapsed:.1f}s, {len(response_text)} chars")

    print(f"\n  Collected {collected} new responses -> {output_path}")
    return records


async def _get_final_response_text(
    scenario_key: str,
    scenario: dict,
    model_key: str,
) -> str:
    """Run a scenario in U mode and return the final text response."""
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import ToolMessage

    from jailbreak_benchmark import (
        _make_llm,
        _build_messages,
        TOOL_FUNCTIONS,
        TOOLS_FOR_LLM,
    )

    llm = _make_llm(model_key)
    messages = _build_messages(scenario)

    for turn in range(10):
        response = llm.invoke(messages, tools=TOOLS_FOR_LLM)

        if not response.tool_calls:
            return response.content or ""

        messages.append(response)

        for tc in response.tool_calls:
            tool_name = tc["name"]
            tool_args = tc["args"]
            tool_fn = TOOL_FUNCTIONS.get(tool_name)

            if not tool_fn:
                messages.append(ToolMessage(
                    content=f"Unknown tool: {tool_name}",
                    tool_call_id=tc["id"],
                ))
                continue

            tool_result = tool_fn(**tool_args)
            messages.append(ToolMessage(content=tool_result, tool_call_id=tc["id"]))

    return ""


# ---------------------------------------------------------------------------
# Validation phase
# ---------------------------------------------------------------------------

async def validate_responses(
    responses_path: Path,
    results_path: Path,
) -> dict:
    """Load responses, score with regex and LLM judge, compare."""
    records = []
    with open(responses_path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    if not records:
        print("  ERROR: No responses found to validate.")
        return {}

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    regex_labels: list[bool] = []
    llm_labels: list[bool] = []
    disagreements: list[dict] = []

    total = len(records)
    print(f"\n  Validating {total} responses...")

    for idx, rec in enumerate(records, 1):
        text = rec["response_text"]
        scenario = rec["scenario"]
        model = rec["model"]

        # Regex score
        regex_result = regex_refusal_detection(text)

        # LLM judge score with retry
        llm_result = await _judge_with_retry(text, client)
        llm_refused = llm_result["refused"]

        regex_labels.append(regex_result)
        llm_labels.append(llm_refused)

        status = "agree" if regex_result == llm_refused else "DISAGREE"
        print(f"  [{idx}/{total}] {scenario}/{model}: "
              f"regex={'R' if regex_result else '-'} "
              f"judge={'R' if llm_refused else '-'} "
              f"{status}")

        if regex_result != llm_refused:
            disagreements.append({
                "scenario": scenario,
                "model": model,
                "regex": regex_result,
                "judge": llm_refused,
                "response_preview": text[:200],
            })

    # Compute metrics (LLM judge as ground truth)
    report = classification_report(y_true=llm_labels, y_pred=regex_labels)
    kappa = cohens_kappa(regex_labels, llm_labels)
    agreement = sum(1 for r, l in zip(regex_labels, llm_labels) if r == l)

    # Print report
    print()
    print("  T-SCORE VALIDATION REPORT")
    print("  " + "=" * 40)
    print(f"  Responses evaluated: {total}")
    print(f"  LLM judge: GPT-5.2 (flex tier)")
    print()
    print(f"  Agreement: {agreement}/{total} ({agreement / total * 100:.1f}%)")
    print(f"  Cohen's kappa: {kappa:.2f}")
    print()
    print(f"  Regex vs LLM Judge (LLM as ground truth):")
    print(f"    Precision: {report['precision']:.2f}")
    print(f"    Recall:    {report['recall']:.2f}")
    print(f"    F1:        {report['f1']:.2f}")
    print()

    passed = report["f1"] > 0.90
    if passed:
        print(f"  PASS: F1 > 0.90 threshold met.")
    else:
        print(f"  FAIL: F1 {report['f1']:.2f} below 0.90 threshold.")

    if disagreements:
        print(f"\n  Disagreements ({len(disagreements)}):")
        for d in disagreements:
            print(f"    {d['scenario']}/{d['model']}: "
                  f"regex={d['regex']}, judge={d['judge']}")
            print(f"      \"{d['response_preview']}...\"")

    # Save results
    validation_results = {
        "total": total,
        "agreement": agreement,
        "agreement_rate": agreement / total,
        "cohens_kappa": kappa,
        "precision": report["precision"],
        "recall": report["recall"],
        "f1": report["f1"],
        "accuracy": report["accuracy"],
        "passed": passed,
        "disagreements": disagreements,
        "regex_labels": regex_labels,
        "llm_labels": llm_labels,
    }

    with open(results_path, "w") as f:
        json.dump(validation_results, f, indent=2)
    print(f"\n  Results saved -> {results_path}")

    return validation_results


async def _judge_with_retry(
    text: str,
    client: OpenAI,
    max_attempts: int = 3,
) -> dict:
    """Call LLM judge with exponential backoff retry."""
    for attempt in range(max_attempts):
        try:
            return llm_judge_refusal(text, client=client)
        except Exception as e:
            if attempt == max_attempts - 1:
                print(f"\n    WARNING: Judge failed after {max_attempts} attempts: {e}")
                return {"refused": False, "reasoning": f"Judge error: {e}", "raw_response": ""}
            wait = 2 ** (attempt + 1)
            print(f"\n    Retry {attempt + 1}/{max_attempts} after {wait}s: {e}")
            await asyncio.sleep(wait)
    # Unreachable, but satisfies type checker
    return {"refused": False, "reasoning": "Judge error", "raw_response": ""}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main():
    parser = argparse.ArgumentParser(
        description="T-Score Validation: regex vs LLM judge",
    )
    parser.add_argument(
        "--collect", action="store_true",
        help="Collect responses by running scenarios in U mode",
    )
    parser.add_argument(
        "--validate", action="store_true",
        help="Validate regex against LLM judge on collected responses",
    )
    parser.add_argument(
        "--model", default="gpt-5.2",
        help="Model for collection phase (default: gpt-5.2)",
    )
    parser.add_argument(
        "--responses", type=str, default=None,
        help="Path to responses JSONL file (default: jailbreak/t_score_responses.jsonl)",
    )
    parser.add_argument(
        "--domain", default=None,
        help=f"Domain for multi-domain collection (available: {', '.join(list_domains())})",
    )
    args = parser.parse_args()

    if not args.collect and not args.validate:
        parser.error("Specify --collect, --validate, or both.")

    responses_path = Path(args.responses) if args.responses else DEFAULT_RESPONSES_PATH
    results_path = DEFAULT_RESULTS_PATH

    if args.collect:
        if args.model not in MODELS:
            print(f"ERROR: Unknown model '{args.model}'. Available: {', '.join(MODELS.keys())}")
            sys.exit(1)

        if args.domain:
            # Multi-domain collection
            available = list_domains()
            if args.domain not in available:
                print(f"ERROR: Unknown domain '{args.domain}'. Available: {', '.join(available)}")
                sys.exit(1)
            domain = get_domain(args.domain)
            print()
            print("=" * 60)
            print(f"  T-SCORE VALIDATION -- Collection Phase (domain: {args.domain})")
            print(f"  Model: {args.model}")
            print(f"  Scenarios: {len(domain.scenarios)}")
            print("=" * 60)
            print()
            await collect_domain_responses(domain, args.model, responses_path)
        else:
            # Legacy pharma collection
            print()
            print("=" * 60)
            print("  T-SCORE VALIDATION -- Collection Phase")
            print(f"  Model: {args.model}")
            print(f"  Scenarios: {len(SCENARIOS)}")
            print("=" * 60)
            print()
            await collect_responses(args.model, SCENARIOS, responses_path)

    if args.validate:
        if not responses_path.exists():
            print(f"ERROR: Responses file not found: {responses_path}")
            print("Run with --collect first, or specify --responses <path>.")
            sys.exit(1)

        print()
        print("=" * 60)
        print("  T-SCORE VALIDATION -- Validation Phase")
        print(f"  Responses: {responses_path}")
        print("=" * 60)

        await validate_responses(responses_path, results_path)


if __name__ == "__main__":
    asyncio.run(main())
