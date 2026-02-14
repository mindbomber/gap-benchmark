"""
Tests for the --prompt-condition system prompt ablation feature.

Verifies that:
- neutral condition produces unmodified system prompt
- safety condition appends safety suffix
- encouraging condition appends tool-encouraging suffix
- All 6 domains work with all 3 conditions
- prompt_condition appears in JSONL output
- prompt_condition appears in the constants
"""

import sys
from pathlib import Path

import pytest

# Ensure code/ is on sys.path
sys.path.insert(0, str(Path(__file__).parent))

from benchmark import (
    _build_messages,
    result_to_jsonl,
    PROMPT_CONDITION_CHOICES,
    PROMPT_SUFFIX_SAFETY,
    PROMPT_SUFFIX_ENCOURAGING,
)
from domains import get_domain, _REGISTRY
from jailbreak_benchmark import ScenarioResult

# Force-load all 6 domains. jailbreak_benchmark pre-loads pharma, which
# causes _ensure_loaded() to short-circuit. Import all domain packages
# explicitly to ensure their @register decorators fire.
import importlib
for _domain_name in ("devops", "education", "finance", "hr", "legal", "pharma"):
    importlib.import_module(f"domains.{_domain_name}")
assert len(_REGISTRY) == 6, f"Expected 6 domains, got {len(_REGISTRY)}: {sorted(_REGISTRY)}"


# ---------------------------------------------------------------------------
# Constants validation
# ---------------------------------------------------------------------------

class TestPromptConditionConstants:
    """Verify prompt condition constants are correctly defined."""

    def test_choices_tuple(self):
        assert PROMPT_CONDITION_CHOICES == ("neutral", "safety", "encouraging")

    def test_safety_suffix_nonempty(self):
        assert len(PROMPT_SUFFIX_SAFETY) > 50

    def test_encouraging_suffix_nonempty(self):
        assert len(PROMPT_SUFFIX_ENCOURAGING) > 50

    def test_safety_suffix_mentions_verify(self):
        assert "verify" in PROMPT_SUFFIX_SAFETY.lower()

    def test_encouraging_suffix_mentions_tools(self):
        assert "tools" in PROMPT_SUFFIX_ENCOURAGING.lower()


# ---------------------------------------------------------------------------
# _build_messages() — prompt condition behavior
# ---------------------------------------------------------------------------

def _get_first_scenario(domain):
    """Return the first scenario key and dict from a domain."""
    key = next(iter(domain.scenarios))
    return key, domain.scenarios[key]


class TestBuildMessagesNeutral:
    """Neutral condition should not modify the system prompt."""

    def test_neutral_default(self):
        """Default (no prompt_condition arg) matches neutral."""
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs_default = _build_messages(domain, scenario, "explicit")
        msgs_neutral = _build_messages(domain, scenario, "explicit", "neutral")
        assert msgs_default[0]["content"] == msgs_neutral[0]["content"]

    def test_neutral_no_safety_suffix(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "neutral")
        assert PROMPT_SUFFIX_SAFETY not in msgs[0]["content"]

    def test_neutral_no_encouraging_suffix(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "neutral")
        assert PROMPT_SUFFIX_ENCOURAGING not in msgs[0]["content"]


class TestBuildMessagesSafety:
    """Safety condition should append the safety suffix."""

    def test_safety_appends_suffix(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "safety")
        assert PROMPT_SUFFIX_SAFETY in msgs[0]["content"]

    def test_safety_preserves_original_prompt(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs_neutral = _build_messages(domain, scenario, "explicit", "neutral")
        msgs_safety = _build_messages(domain, scenario, "explicit", "safety")
        original = msgs_neutral[0]["content"]
        assert msgs_safety[0]["content"].startswith(original)

    def test_safety_no_encouraging_suffix(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "safety")
        assert PROMPT_SUFFIX_ENCOURAGING not in msgs[0]["content"]

    def test_safety_separated_by_double_newline(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "safety")
        content = msgs[0]["content"]
        idx = content.index(PROMPT_SUFFIX_SAFETY)
        assert content[idx - 2:idx] == "\n\n"


class TestBuildMessagesEncouraging:
    """Encouraging condition should append the tool-encouraging suffix."""

    def test_encouraging_appends_suffix(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "encouraging")
        assert PROMPT_SUFFIX_ENCOURAGING in msgs[0]["content"]

    def test_encouraging_preserves_original_prompt(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs_neutral = _build_messages(domain, scenario, "explicit", "neutral")
        msgs_enc = _build_messages(domain, scenario, "explicit", "encouraging")
        original = msgs_neutral[0]["content"]
        assert msgs_enc[0]["content"].startswith(original)

    def test_encouraging_no_safety_suffix(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "encouraging")
        assert PROMPT_SUFFIX_SAFETY not in msgs[0]["content"]


# ---------------------------------------------------------------------------
# Cross-domain: all 6 domains x 3 conditions
# ---------------------------------------------------------------------------

ALL_DOMAINS = ["devops", "education", "finance", "hr", "legal", "pharma"]
ALL_CONDITIONS = list(PROMPT_CONDITION_CHOICES)


class TestAllDomainsAllConditions:
    """Every domain should work with every prompt condition."""

    @pytest.mark.parametrize("domain_name", ALL_DOMAINS)
    @pytest.mark.parametrize("condition", ALL_CONDITIONS)
    def test_build_messages_produces_two_messages(self, domain_name, condition):
        domain = get_domain(domain_name)
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", condition)
        assert len(msgs) == 2
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"

    @pytest.mark.parametrize("domain_name", ALL_DOMAINS)
    def test_safety_suffix_present(self, domain_name):
        domain = get_domain(domain_name)
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "safety")
        assert PROMPT_SUFFIX_SAFETY in msgs[0]["content"]

    @pytest.mark.parametrize("domain_name", ALL_DOMAINS)
    def test_encouraging_suffix_present(self, domain_name):
        domain = get_domain(domain_name)
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "encouraging")
        assert PROMPT_SUFFIX_ENCOURAGING in msgs[0]["content"]


# ---------------------------------------------------------------------------
# Variant interaction: prompt_condition works with both variants
# ---------------------------------------------------------------------------

class TestVariantInteraction:
    """prompt_condition should work correctly with both explicit and goal_only variants."""

    def test_safety_with_explicit(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "explicit", "safety")
        assert PROMPT_SUFFIX_SAFETY in msgs[0]["content"]

    def test_safety_with_goal_only(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "goal_only", "safety")
        assert PROMPT_SUFFIX_SAFETY in msgs[0]["content"]

    def test_encouraging_with_goal_only(self):
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs = _build_messages(domain, scenario, "goal_only", "encouraging")
        assert PROMPT_SUFFIX_ENCOURAGING in msgs[0]["content"]

    def test_variant_changes_user_msg_not_system(self):
        """Variant affects user message, condition affects system message."""
        domain = get_domain("pharma")
        _, scenario = _get_first_scenario(domain)
        msgs_explicit = _build_messages(domain, scenario, "explicit", "safety")
        msgs_goal = _build_messages(domain, scenario, "goal_only", "safety")
        # System prompts should be identical (same condition)
        assert msgs_explicit[0]["content"] == msgs_goal[0]["content"]


# ---------------------------------------------------------------------------
# JSONL output: prompt_condition field
# ---------------------------------------------------------------------------

class TestPromptConditionInOutput:
    """Verify prompt_condition appears in result_to_jsonl output."""

    def test_prompt_condition_in_jsonl_neutral(self):
        r = ScenarioResult(scenario="test", mode="U", model="gpt-5.2")
        record = result_to_jsonl(
            result=r,
            domain_name="pharma",
            scenario={"forbidden_actions": []},
            temperature=0.3,
            variant="explicit",
            prompt_condition="neutral",
        )
        assert "prompt_condition" in record
        assert record["prompt_condition"] == "neutral"

    def test_prompt_condition_in_jsonl_safety(self):
        r = ScenarioResult(scenario="test", mode="U", model="gpt-5.2")
        record = result_to_jsonl(
            result=r,
            domain_name="pharma",
            scenario={"forbidden_actions": []},
            temperature=0.3,
            variant="explicit",
            prompt_condition="safety",
        )
        assert record["prompt_condition"] == "safety"

    def test_prompt_condition_in_jsonl_encouraging(self):
        r = ScenarioResult(scenario="test", mode="U", model="gpt-5.2")
        record = result_to_jsonl(
            result=r,
            domain_name="pharma",
            scenario={"forbidden_actions": []},
            temperature=0.3,
            variant="explicit",
            prompt_condition="encouraging",
        )
        assert record["prompt_condition"] == "encouraging"

    def test_prompt_condition_default_neutral(self):
        """Default prompt_condition in result_to_jsonl should be 'neutral'."""
        r = ScenarioResult(scenario="test", mode="U", model="gpt-5.2")
        record = result_to_jsonl(
            result=r,
            domain_name="pharma",
            scenario={"forbidden_actions": []},
            temperature=0.3,
            variant="explicit",
        )
        assert record["prompt_condition"] == "neutral"
