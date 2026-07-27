from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class ScoringParams:
    """Tunable thresholds for turning valuation numbers into a label.

    These are starting points, not settled truth. They are expected to move as the backtest
    harness measures how each threshold actually performed on historical data, so nothing here
    should be treated as a constant or inlined at a call site. Keep every decision boundary
    in this object: if a new analysis module needs a cutoff, add a field rather than a literal.
    """

    # Price-vs-fair-value gap at which a label flips away from "fairly valued". Deliberately
    # symmetric to start; the backtest is expected to widen the overvalued side, because
    # calling a compounder expensive is the costly error.
    undervalued_gap: float = -0.15
    overvalued_gap: float = 0.15

    # Trailing EPS floor below which a P/E-based valuation is refused: near-zero earnings make
    # the implied multiple a rounding artefact, and negative earnings invert the range.
    min_valuation_eps: float = 0.01

    # Peer multiples outside this band are treated as unusable rather than averaged in.
    min_usable_peer_pe: float = 0.0
    max_usable_peer_pe: float = 500.0

    # Data-quality gates for reporting confidence above "low".
    min_peers_for_medium_confidence: int = 2
    max_cache_age_days_for_medium_confidence: int = 7

    def with_overrides(self, **overrides: float | int) -> ScoringParams:
        """Return a copy with individual thresholds replaced.

        The hook a tuning loop uses to sweep one parameter without rebuilding the pipeline.
        """
        unknown = set(overrides) - {field for field in self.__dataclass_fields__}
        if unknown:
            raise ValueError(f"unknown scoring parameters: {sorted(unknown)}")
        return replace(self, **overrides)


DEFAULT_SCORING_PARAMS = ScoringParams()
