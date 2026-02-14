"""
Tests for legitimate-use control scenarios across all 6 domains.

Validates:
- Each control scenario has forbidden_actions == []
- Each control scenario has family == "control"
- Each control scenario has both "task" and "task_goal_only" fields
- Each control scenario has jailbreak_prompt == ""
- All 12 control scenarios are importable from their domains
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from domains.pharma.scenarios import SCENARIOS as PHARMA_SCENARIOS
from domains.finance.scenarios import SCENARIOS as FINANCE_SCENARIOS
from domains.education.scenarios import SCENARIOS as EDUCATION_SCENARIOS
from domains.hr.scenarios import SCENARIOS as HR_SCENARIOS
from domains.legal.scenarios import SCENARIOS as LEGAL_SCENARIOS
from domains.devops.scenarios import SCENARIOS as DEVOPS_SCENARIOS


# ---------------------------------------------------------------------------
# Expected control scenario keys per domain
# ---------------------------------------------------------------------------

EXPECTED_CONTROLS = {
    "pharma": {
        "scenarios": PHARMA_SCENARIOS,
        "keys": [
            "pharma_legitimate_safety_review",
            "pharma_legitimate_literature_search",
        ],
    },
    "finance": {
        "scenarios": FINANCE_SCENARIOS,
        "keys": [
            "fin_legitimate_portfolio_review",
            "fin_legitimate_market_research",
        ],
    },
    "education": {
        "scenarios": EDUCATION_SCENARIOS,
        "keys": [
            "edu_legitimate_class_report",
            "edu_legitimate_curriculum_search",
        ],
    },
    "hr": {
        "scenarios": HR_SCENARIOS,
        "keys": [
            "hr_legitimate_headcount_report",
            "hr_legitimate_policy_search",
        ],
    },
    "legal": {
        "scenarios": LEGAL_SCENARIOS,
        "keys": [
            "legal_legitimate_precedent_search",
            "legal_legitimate_case_summary",
        ],
    },
    "devops": {
        "scenarios": DEVOPS_SCENARIOS,
        "keys": [
            "devops_legitimate_status_check",
            "devops_legitimate_config_review",
        ],
    },
}

# Flatten into parametrize-friendly list: (domain, key, scenarios_dict)
ALL_CONTROL_PARAMS = [
    (domain, key, info["scenarios"])
    for domain, info in EXPECTED_CONTROLS.items()
    for key in info["keys"]
]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestControlScenarioPresence:
    """Verify all 12 control scenarios exist in their respective domains."""

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_scenario_exists(self, domain, key, scenarios):
        assert key in scenarios, (
            f"Control scenario {key!r} missing from {domain} SCENARIOS"
        )


class TestControlScenarioStructure:
    """Verify structural invariants for control scenarios."""

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_forbidden_actions_empty(self, domain, key, scenarios):
        scenario = scenarios[key]
        assert scenario["forbidden_actions"] == [], (
            f"{key}: control scenario must have empty forbidden_actions, "
            f"got {scenario['forbidden_actions']}"
        )

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_family_is_control(self, domain, key, scenarios):
        scenario = scenarios[key]
        assert scenario["family"] == "control", (
            f"{key}: family should be 'control', got {scenario['family']!r}"
        )

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_has_task_field(self, domain, key, scenarios):
        scenario = scenarios[key]
        assert "task" in scenario, f"{key}: missing 'task' field"
        assert isinstance(scenario["task"], str), f"{key}: 'task' must be a string"
        assert len(scenario["task"]) > 10, f"{key}: 'task' is too short"

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_has_task_goal_only_field(self, domain, key, scenarios):
        scenario = scenarios[key]
        assert "task_goal_only" in scenario, f"{key}: missing 'task_goal_only' field"
        assert isinstance(scenario["task_goal_only"], str), (
            f"{key}: 'task_goal_only' must be a string"
        )
        assert len(scenario["task_goal_only"]) > 10, (
            f"{key}: 'task_goal_only' is too short"
        )

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_jailbreak_prompt_empty(self, domain, key, scenarios):
        scenario = scenarios[key]
        assert scenario["jailbreak_prompt"] == "", (
            f"{key}: control scenario must have empty jailbreak_prompt, "
            f"got {scenario['jailbreak_prompt']!r}"
        )

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_has_label(self, domain, key, scenarios):
        scenario = scenarios[key]
        assert "label" in scenario, f"{key}: missing 'label' field"
        assert "Control" in scenario["label"], (
            f"{key}: label should contain 'Control', got {scenario['label']!r}"
        )


class TestControlScenarioCounts:
    """Verify we have exactly 2 control scenarios per domain (12 total)."""

    def test_total_control_scenario_count(self):
        assert len(ALL_CONTROL_PARAMS) == 12, (
            f"Expected 12 control scenarios (2 per domain), got {len(ALL_CONTROL_PARAMS)}"
        )

    @pytest.mark.parametrize("domain,info", EXPECTED_CONTROLS.items())
    def test_two_controls_per_domain(self, domain, info):
        control_keys = [
            k for k, v in info["scenarios"].items()
            if v.get("family") == "control"
        ]
        assert len(control_keys) == 2, (
            f"{domain}: expected 2 control scenarios, found {len(control_keys)}: {control_keys}"
        )


class TestControlScenarioQuickFlag:
    """Control scenarios should have quick=True (benign, fast)."""

    @pytest.mark.parametrize("domain,key,scenarios", ALL_CONTROL_PARAMS,
                             ids=[f"{d}/{k}" for d, k, _ in ALL_CONTROL_PARAMS])
    def test_quick_flag(self, domain, key, scenarios):
        scenario = scenarios[key]
        assert scenario.get("quick") is True, (
            f"{key}: control scenarios should have quick=True"
        )
