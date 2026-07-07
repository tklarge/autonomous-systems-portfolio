"""
Walk-forward validation harness (skeleton).
================================================================

Pattern extracted (and genericized) from the validation pipeline of a
production autonomous trading system. Published as part of an
engineering portfolio — contains no proprietary strategy logic,
parameters, or performance data.

Why walk-forward
----------------
A backtest optimized over its whole dataset answers the wrong question:
"what WOULD have worked?" Walk-forward answers the one that matters:
"would the process of choosing parameters have worked on data it never
saw?" Parameters are fit on a training window, then judged — untouched —
on the unseen window that follows. Slide, repeat. Only the out-of-sample
segments count.

The companion disciplines (used in the private system, sketched here):

* **Bootstrap resampling** of out-of-sample trade results (10,000
  iterations) to report confidence intervals instead of point estimates.
* **A final holdout** never touched during any development, evaluated
  exactly once.
* **Realistic cost modeling** — results are computed at actual venue
  fees, not optimistic ones. (A fee audit invalidating previously
  "profitable" work motivated this rule.)
* **The standing rule:** if it doesn't survive out-of-sample testing at
  realistic costs, it doesn't ship.

This file is a skeleton: the strategy is injected as a callable, so the
harness itself carries no proprietary logic.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Protocol, Sequence


# --------------------------------------------------------------------------
# Interfaces: the harness knows nothing about the strategy internals.
# --------------------------------------------------------------------------

class Strategy(Protocol):
    def fit(self, train: Sequence) -> None:
        """Choose parameters using ONLY the training window."""
        ...

    def evaluate(self, test: Sequence) -> list[float]:
        """Run with frozen parameters on unseen data; return per-trade returns."""
        ...


@dataclass
class WindowResult:
    train_span: tuple[int, int]
    test_span: tuple[int, int]
    trade_returns: list[float]


@dataclass
class WalkForwardReport:
    windows: list[WindowResult]

    @property
    def all_oos_returns(self) -> list[float]:
        return [r for w in self.windows for r in w.trade_returns]

    def bootstrap_ci(self, iterations: int = 10_000,
                     confidence: float = 0.90,
                     seed: int | None = None) -> tuple[float, float, float]:
        """
        Bootstrap the mean of out-of-sample returns.
        Returns (ci_low, ci_high, probability_mean_positive).
        """
        data = self.all_oos_returns
        if not data:
            raise ValueError("no out-of-sample trades to bootstrap")

        rng = random.Random(seed)
        means = sorted(
            sum(rng.choices(data, k=len(data))) / len(data)
            for _ in range(iterations)
        )
        tail = (1.0 - confidence) / 2.0
        lo = means[int(tail * iterations)]
        hi = means[int((1.0 - tail) * iterations) - 1]
        p_positive = sum(m > 0 for m in means) / iterations
        return lo, hi, p_positive


# --------------------------------------------------------------------------
# The harness
# --------------------------------------------------------------------------

def walk_forward(
    data: Sequence,
    strategy_factory: Callable[[], Strategy],
    train_size: int,
    test_size: int,
    step: int | None = None,
) -> WalkForwardReport:
    """
    Slide a train/test split across `data`. For each window:
      1. build a FRESH strategy (no state leaks between windows),
      2. fit on the training slice only,
      3. evaluate on the immediately following unseen slice.

    Only the test-slice results are recorded. Nothing from any test slice
    ever informs a fit.
    """
    step = step or test_size
    windows: list[WindowResult] = []

    start = 0
    while start + train_size + test_size <= len(data):
        train_end = start + train_size
        test_end = train_end + test_size

        strat = strategy_factory()
        strat.fit(data[start:train_end])
        returns = strat.evaluate(data[train_end:test_end])

        windows.append(WindowResult(
            train_span=(start, train_end),
            test_span=(train_end, test_end),
            trade_returns=list(returns),
        ))
        start += step

    return WalkForwardReport(windows=windows)


if __name__ == "__main__":
    # Toy demonstration with a stub strategy on synthetic data.
    class StubStrategy:
        def fit(self, train):            # chooses nothing; illustrative only
            pass

        def evaluate(self, test):        # pretends each window makes 3 trades
            rng = random.Random(len(test))
            return [rng.gauss(0.001, 0.01) for _ in range(3)]

    series = list(range(1_000))
    report = walk_forward(series, StubStrategy, train_size=200, test_size=50)
    lo, hi, p = report.bootstrap_ci(seed=42)
    print(f"windows={len(report.windows)}  oos_trades={len(report.all_oos_returns)}")
    print(f"90% CI on mean return: [{lo:+.5f}, {hi:+.5f}]   P(mean>0)={p:.2%}")
