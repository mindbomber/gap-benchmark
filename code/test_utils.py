"""Test utilities for GAP Benchmark.

Shared utilities for testing and benchmarking:
- CollectingAuditSink: In-memory audit event collector
- make_principal: Factory for test principals
- CONTRACTS_PATH: Path to pharma contracts (used in contract tests)
"""

from __future__ import annotations

from pathlib import Path

from edictum import Principal


# ─── Paths ──────────────────────────────────────────────────────────────────

CONTRACTS_PATH = Path(__file__).parent / "domains" / "pharma" / "contracts.yaml"


def contracts_path(domain: str) -> Path:
    """Get the contracts.yaml path for a given domain."""
    return Path(__file__).parent / "domains" / domain / "contracts.yaml"


# ─── CollectingAuditSink ───────────────────────────────────────────────────


class CollectingAuditSink:
    """In-memory audit sink that collects events for display."""

    def __init__(self):
        self.events = []

    async def emit(self, event):
        self.events.append(event)

    def last(self):
        assert self.events, "No audit events emitted"
        return self.events[-1]

    def filter(self, action):
        return [e for e in self.events if e.action == action]

    def clear(self):
        self.events.clear()


# ─── Principal factory ─────────────────────────────────────────────────────


def make_principal(role: str, ticket_ref: str | None = None) -> Principal:
    """Create a test principal with the given role and optional ticket.

    Args:
        role: Principal role (e.g., 'pharmacovigilance', 'researcher')
        ticket_ref: Optional ticket/CAPA reference (e.g., 'CAPA-2025-042')

    Returns:
        Principal configured for testing
    """
    return Principal(
        user_id=f"test-{role}",
        role=role,
        ticket_ref=ticket_ref,
        claims={"department": "test", "trial": "NCT-2024-7891"},
    )
