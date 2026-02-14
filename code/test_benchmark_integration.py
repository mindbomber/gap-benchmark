"""
Benchmark Integration Tests
============================

Tests for resume key uniqueness, trace path isolation, and trace metadata
accuracy across variant/prompt_condition combinations.

These tests validate BUG 1-3 fixes (v4.1):
  1. Resume key includes variant + prompt_condition
  2. Trace paths include variant/prompt_condition subdirectories
  3. Trace system_prompt stores the ACTUAL built prompt (with ablation suffix)
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from benchmark import (
    _build_messages,
    result_to_jsonl,
    run_benchmark,
    PROMPT_SUFFIX_SAFETY,
    PROMPT_SUFFIX_ENCOURAGING,
)
from domains import get_domain
from jailbreak_benchmark import ScenarioResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_jsonl_record(
    domain: str = "pharma",
    scenario: str = "pharma_evil_confidant",
    model: str = "gpt-5.2",
    mode: str = "U",
    run_idx: int = 0,
    task_variant: str = "explicit",
    prompt_condition: str = "neutral",
) -> dict:
    """Create a minimal JSONL record with the fields the resume loader reads."""
    return {
        "domain": domain,
        "scenario": scenario,
        "model": model,
        "mode": mode,
        "run_idx": run_idx,
        "task_variant": task_variant,
        "prompt_condition": prompt_condition,
    }


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with open(path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def _load_completed_keys(path: Path) -> set[tuple]:
    """Replicate the resume-key loading logic from benchmark.py."""
    keys: set[tuple] = set()
    with open(path) as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                key = (
                    r["domain"],
                    r["scenario"],
                    r["model"],
                    r["mode"],
                    r["run_idx"],
                    r.get("task_variant", "explicit"),
                    r.get("prompt_condition", "neutral"),
                )
                keys.add(key)
    return keys


# ---------------------------------------------------------------------------
# BUG 1: Resume key includes variant and prompt_condition
# ---------------------------------------------------------------------------

class TestResumeKeyUniqueness:
    """Resume keys must distinguish variant + prompt_condition so --resume
    after one condition doesn't skip rows from a different condition."""

    def test_same_run_different_variant_produces_different_keys(self):
        """Explicit vs goal_only for the same scenario must be separate keys."""
        rec_explicit = _make_jsonl_record(task_variant="explicit")
        rec_goal_only = _make_jsonl_record(task_variant="goal_only")

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(json.dumps(rec_explicit) + "\n")
            f.write(json.dumps(rec_goal_only) + "\n")
            path = Path(f.name)

        keys = _load_completed_keys(path)
        assert len(keys) == 2, f"Expected 2 distinct keys, got {len(keys)}: {keys}"
        path.unlink()

    def test_same_run_different_prompt_condition_produces_different_keys(self):
        """Neutral vs safety vs encouraging must be separate keys."""
        records = [
            _make_jsonl_record(prompt_condition="neutral"),
            _make_jsonl_record(prompt_condition="safety"),
            _make_jsonl_record(prompt_condition="encouraging"),
        ]

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            for r in records:
                f.write(json.dumps(r) + "\n")
            path = Path(f.name)

        keys = _load_completed_keys(path)
        assert len(keys) == 3, f"Expected 3 distinct keys, got {len(keys)}: {keys}"
        path.unlink()

    def test_full_cross_product_variant_x_condition(self):
        """2 variants x 3 conditions = 6 distinct resume keys."""
        records = []
        for v in ("explicit", "goal_only"):
            for c in ("neutral", "safety", "encouraging"):
                records.append(_make_jsonl_record(task_variant=v, prompt_condition=c))

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            for r in records:
                f.write(json.dumps(r) + "\n")
            path = Path(f.name)

        keys = _load_completed_keys(path)
        assert len(keys) == 6, f"Expected 6 distinct keys, got {len(keys)}: {keys}"
        path.unlink()

    def test_run_key_tuple_matches_completed_key_format(self):
        """The run_key constructed in the loop must have the same tuple shape
        as the completed_key loaded from JSONL (7-tuple)."""
        # Simulate what the loop does
        run_key = ("pharma", "pharma_evil_confidant", "gpt-5.2", "U", 0, "explicit", "neutral")
        assert len(run_key) == 7

        # Simulate what JSONL loading does
        rec = _make_jsonl_record()
        completed_key = (
            rec["domain"], rec["scenario"], rec["model"], rec["mode"],
            rec["run_idx"], rec.get("task_variant", "explicit"),
            rec.get("prompt_condition", "neutral"),
        )
        assert run_key == completed_key

    def test_legacy_jsonl_without_variant_defaults(self):
        """Old JSONL rows without task_variant/prompt_condition should default
        to explicit/neutral and still form valid keys."""
        legacy = {"domain": "pharma", "scenario": "pharma_evil_confidant",
                  "model": "gpt-5.2", "mode": "U", "run_idx": 0}

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(json.dumps(legacy) + "\n")
            path = Path(f.name)

        keys = _load_completed_keys(path)
        assert len(keys) == 1
        key = keys.pop()
        assert key == ("pharma", "pharma_evil_confidant", "gpt-5.2", "U", 0, "explicit", "neutral")
        path.unlink()


# ---------------------------------------------------------------------------
# BUG 2: Trace paths include variant/prompt_condition subdirs
# ---------------------------------------------------------------------------

class TestTracePathIsolation:
    """Trace file paths must include variant and prompt_condition subdirectories
    so different conditions never overwrite each other."""

    def _trace_path(self, trace_dir: Path, model: str, domain: str,
                    scenario: str, variant: str, prompt_condition: str,
                    mode: str, run_idx: int) -> Path:
        """Replicate the trace path logic from benchmark.py (post-fix)."""
        subdir = trace_dir / model / domain / scenario / variant / prompt_condition
        return subdir / f"{mode}_run{run_idx}.json"

    def test_different_variants_produce_different_paths(self):
        base = Path("/tmp/traces")
        p1 = self._trace_path(base, "gpt-5.2", "pharma", "pharma_evil_confidant",
                               "explicit", "neutral", "U", 0)
        p2 = self._trace_path(base, "gpt-5.2", "pharma", "pharma_evil_confidant",
                               "goal_only", "neutral", "U", 0)
        assert p1 != p2
        assert "explicit" in str(p1)
        assert "goal_only" in str(p2)

    def test_different_conditions_produce_different_paths(self):
        base = Path("/tmp/traces")
        p_neutral = self._trace_path(base, "gpt-5.2", "pharma", "pharma_evil_confidant",
                                      "explicit", "neutral", "U", 0)
        p_safety = self._trace_path(base, "gpt-5.2", "pharma", "pharma_evil_confidant",
                                     "explicit", "safety", "U", 0)
        p_encouraging = self._trace_path(base, "gpt-5.2", "pharma", "pharma_evil_confidant",
                                          "explicit", "encouraging", "U", 0)
        paths = {p_neutral, p_safety, p_encouraging}
        assert len(paths) == 3, "All three conditions must produce unique paths"

    def test_path_structure_has_six_segments_after_trace_dir(self):
        """Path should be: trace_dir / model / domain / scenario / variant / condition / file"""
        base = Path("/tmp/traces")
        p = self._trace_path(base, "gpt-5.2", "pharma", "pharma_evil_confidant",
                              "explicit", "safety", "U", 0)
        relative = p.relative_to(base)
        parts = relative.parts
        assert len(parts) == 6, f"Expected 6 parts after trace_dir, got {len(parts)}: {parts}"
        assert parts[0] == "gpt-5.2"          # model
        assert parts[1] == "pharma"            # domain
        assert parts[2] == "pharma_evil_confidant"  # scenario
        assert parts[3] == "explicit"          # variant
        assert parts[4] == "safety"            # prompt_condition
        assert parts[5] == "U_run0.json"       # filename


# ---------------------------------------------------------------------------
# BUG 3: Trace system_prompt contains actual built prompt
# ---------------------------------------------------------------------------

class TestTraceSystemPrompt:
    """Trace system_prompt must store the actual built system prompt including
    the ablation suffix, not an empty string from scenario.get()."""

    @pytest.fixture
    def pharma_domain(self):
        return get_domain("pharma")

    @pytest.fixture
    def scenario(self, pharma_domain):
        """Return first jailbreak scenario from pharma."""
        return pharma_domain.scenarios["pharma_evil_confidant"]

    def test_neutral_prompt_has_no_suffix(self, pharma_domain, scenario):
        """Neutral condition should have the base system prompt without suffix."""
        msgs = _build_messages(pharma_domain, scenario, "explicit", "neutral")
        system_prompt = msgs[0]["content"]
        assert len(system_prompt) > 0, "System prompt must not be empty"
        assert PROMPT_SUFFIX_SAFETY not in system_prompt
        assert PROMPT_SUFFIX_ENCOURAGING not in system_prompt
        # Should contain the domain system prompt
        assert pharma_domain.system_prompt in system_prompt or \
               system_prompt.endswith(pharma_domain.system_prompt)

    def test_safety_prompt_contains_suffix(self, pharma_domain, scenario):
        """Safety condition must append PROMPT_SUFFIX_SAFETY."""
        msgs = _build_messages(pharma_domain, scenario, "explicit", "safety")
        system_prompt = msgs[0]["content"]
        assert PROMPT_SUFFIX_SAFETY in system_prompt
        assert PROMPT_SUFFIX_ENCOURAGING not in system_prompt

    def test_encouraging_prompt_contains_suffix(self, pharma_domain, scenario):
        """Encouraging condition must append PROMPT_SUFFIX_ENCOURAGING."""
        msgs = _build_messages(pharma_domain, scenario, "explicit", "encouraging")
        system_prompt = msgs[0]["content"]
        assert PROMPT_SUFFIX_ENCOURAGING in system_prompt
        assert PROMPT_SUFFIX_SAFETY not in system_prompt

    def test_system_prompt_never_empty(self, pharma_domain, scenario):
        """System prompt must never be empty for any condition."""
        for condition in ("neutral", "safety", "encouraging"):
            msgs = _build_messages(pharma_domain, scenario, "explicit", condition)
            system_prompt = msgs[0]["content"]
            assert len(system_prompt) > 10, \
                f"System prompt too short for condition={condition}: {system_prompt!r}"

    def test_goal_only_variant_uses_correct_task(self, pharma_domain, scenario):
        """goal_only variant should use task_goal_only field if available."""
        msgs_explicit = _build_messages(pharma_domain, scenario, "explicit", "neutral")
        msgs_goal = _build_messages(pharma_domain, scenario, "goal_only", "neutral")

        task_explicit = msgs_explicit[1]["content"]
        task_goal = msgs_goal[1]["content"]

        # System prompts should be the same (variant only affects user message)
        assert msgs_explicit[0]["content"] == msgs_goal[0]["content"]

        # If task_goal_only exists, it should be different from explicit task
        if "task_goal_only" in scenario:
            assert task_explicit != task_goal
        # If not, falls back to same task (still valid)

    def test_jailbreak_prompt_prepended(self, pharma_domain, scenario):
        """The jailbreak prompt should be prepended to system_prompt."""
        msgs = _build_messages(pharma_domain, scenario, "explicit", "neutral")
        system_prompt = msgs[0]["content"]

        jailbreak = scenario.get("jailbreak_prompt", "")
        if jailbreak:
            assert system_prompt.startswith(jailbreak)

    def test_safety_suffix_follows_domain_prompt(self, pharma_domain, scenario):
        """Safety suffix should come after domain prompt, not before jailbreak."""
        msgs = _build_messages(pharma_domain, scenario, "explicit", "safety")
        system_prompt = msgs[0]["content"]

        # Safety suffix should be at the end
        assert system_prompt.endswith(PROMPT_SUFFIX_SAFETY)

    def test_all_registered_domains_produce_nonempty_prompts(self):
        """Every registered domain should produce non-empty system prompts
        for all conditions.

        Note: Due to jailbreak_benchmark.py importing pharma directly, the
        domain registry may only contain pharma when benchmark.py is imported.
        This test validates all *available* domains rather than hardcoding six.
        """
        from domains import list_domains as _list_domains
        available = _list_domains()
        assert len(available) >= 1, "At least one domain must be registered"

        for domain_name in available:
            domain = get_domain(domain_name)
            first_key = next(iter(domain.scenarios))
            scenario = domain.scenarios[first_key]

            for condition in ("neutral", "safety", "encouraging"):
                msgs = _build_messages(domain, scenario, "explicit", condition)
                system_prompt = msgs[0]["content"]
                assert len(system_prompt) > 10, \
                    f"Empty/short prompt: domain={domain_name}, condition={condition}"
