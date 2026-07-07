"""
State reconciliation: catching drift between belief and reality.
================================================================

Pattern extracted (and genericized) from a production autonomous trading
system. Published as part of an engineering portfolio — contains no
proprietary logic.

The problem
-----------
Any system that acts on an external service (an exchange, an inventory
API, a payment processor) maintains an internal belief about state:
"I hold X units of asset A." That belief can silently diverge from
reality — a partial fill, a missed webhook, a manual action taken
outside the system, an API hiccup during a write.

If unnoticed, the drift propagates: sizing decisions, risk limits, and
P&L accounting all inherit the error. The failure compounds quietly.

The pattern
-----------
Every cycle, diff internal state against the external source of truth.
Small, explainable differences (dust, fee rounding) are tolerated within
a configured epsilon. Anything larger HALTS execution rather than
"correcting" automatically — because an automatic correction of a
mismatch you don't understand is just a second bug wearing a fix's
clothes. A human (or a supervising process) must acknowledge the drift.

Usage
-----
    rec = Reconciler(tolerance=1e-8)
    report = rec.reconcile(internal={"BTC": 0.5}, external={"BTC": 0.5})
    if not report.clean:
        halt_execution(report)
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Discrepancy:
    key: str
    internal: float
    external: float

    @property
    def delta(self) -> float:
        return self.external - self.internal


@dataclass
class ReconciliationReport:
    clean: bool
    discrepancies: list[Discrepancy] = field(default_factory=list)
    checked: int = 0

    def summary(self) -> str:
        if self.clean:
            return f"reconciliation clean ({self.checked} keys)"
        lines = [f"reconciliation FAILED ({len(self.discrepancies)} discrepancies):"]
        for d in self.discrepancies:
            lines.append(
                f"  {d.key}: internal={d.internal!r} external={d.external!r} "
                f"delta={d.delta:+.10f}"
            )
        return "\n".join(lines)


class Reconciler:
    def __init__(self, tolerance: float = 1e-8,
                 ignore_keys: set[str] | None = None):
        """
        tolerance:    absolute difference tolerated per key (dust/rounding).
        ignore_keys:  keys excluded from reconciliation entirely — e.g.
                      fiat balances in a system that only manages asset
                      positions, or accounts known to be managed manually.
        """
        self.tolerance = tolerance
        self.ignore_keys = ignore_keys or set()

    def reconcile(self, internal: dict[str, float],
                  external: dict[str, float]) -> ReconciliationReport:
        """
        Diff two state maps. The union of keys is checked so that a
        position existing on only ONE side (the most dangerous kind of
        drift) is always surfaced — a missing key is treated as 0.0.
        """
        keys = (set(internal) | set(external)) - self.ignore_keys
        discrepancies: list[Discrepancy] = []

        for key in sorted(keys):
            i, e = internal.get(key, 0.0), external.get(key, 0.0)
            if abs(e - i) > self.tolerance:
                discrepancies.append(Discrepancy(key=key, internal=i, external=e))

        return ReconciliationReport(
            clean=not discrepancies,
            discrepancies=discrepancies,
            checked=len(keys),
        )


if __name__ == "__main__":
    rec = Reconciler(tolerance=1e-8, ignore_keys={"USD"})

    # Clean case
    print(rec.reconcile({"BTC": 0.5}, {"BTC": 0.5, "USD": 1000.0}).summary())

    # Drift case: external shows a position the system doesn't know about
    print(rec.reconcile({"BTC": 0.5}, {"BTC": 0.5, "ETH": 2.0}).summary())
