from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite

from market_analyzer.models.dimensions import DimensionScore, Expectation


@dataclass(frozen=True)
class MarketContext:
    """Layer-3 information that is not specific to any single stock.

    Kept separate from dimension scores on purpose: market regime and policy conditions are
    *shared* factors. Folding them into per-stock scores would count the same effect once per
    holding and make a portfolio look more diversified in its reasoning than it really is.

    Fields are optional so the combiner degrades to stock-specific reasoning rather than
    refusing to run, but what was and was not available is always reported.
    """

    as_of: str | None = None
    market_trend_score: float | None = None
    sector_scores: dict[str, float] = field(default_factory=dict)
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _validate_unit_score(self.market_trend_score, "market trend score")
        for sector, score in self.sector_scores.items():
            _validate_unit_score(score, f"sector score for {sector}")


@dataclass(frozen=True)
class ExpectationParams:
    """Weights and behaviour for combining dimension scores.

    Starts deliberately dumb. Equal weighting is the baseline any cleverer combiner has to beat,
    and with correlated stocks and overlapping return windows the effective sample size is far
    smaller than the row count, so every free parameter is an overfitting opportunity.
    """

    dimension_weights: dict[str, float] = field(default_factory=dict)
    min_dimensions: int = 1
    # How much the market regime is allowed to shift a stock-specific view. Small by default:
    # a shared factor should tilt a ranking, not dominate it.
    market_trend_influence: float = 0.0

    def __post_init__(self) -> None:
        if self.min_dimensions < 1:
            raise ValueError("min_dimensions must be at least 1")
        for dimension, weight in self.dimension_weights.items():
            if not isfinite(weight) or weight < 0:
                raise ValueError(f"weight for {dimension} must be finite and non-negative")
        if (
            not isfinite(self.market_trend_influence)
            or not 0.0 <= self.market_trend_influence <= 1.0
        ):
            raise ValueError("market_trend_influence must be inside [0, 1]")


def combine_scores(
    symbol: str,
    horizon_days: int,
    scores: tuple[DimensionScore, ...],
    context: MarketContext | None = None,
    params: ExpectationParams | None = None,
) -> Expectation:
    """Layer 3: blend dimension scores into one expectation, with an uncertainty estimate.

    The output is monotonic in expected excess return versus the benchmark. It is not a price
    target — predicting a level is far harder than predicting an ordering, and layer 4 only needs
    the ordering.
    """
    params = params or ExpectationParams()
    context = context or MarketContext()

    usable = tuple(score for score in scores if score.available)
    if len(usable) < max(1, params.min_dimensions):
        return Expectation(
            symbol=symbol,
            horizon_days=horizon_days,
            expected_score=None,
            uncertainty=1.0,
            dimension_scores=scores,
            context_notes=(*context.notes, "too few dimensions available to form a view"),
        )

    weights = {
        score.dimension: params.dimension_weights.get(score.dimension, 1.0) for score in usable
    }
    total_weight = sum(weights.values())
    if total_weight <= 0:
        return Expectation(
            symbol=symbol,
            horizon_days=horizon_days,
            expected_score=None,
            uncertainty=1.0,
            dimension_scores=scores,
            context_notes=(*context.notes, "all dimension weights are zero"),
        )

    blended = sum(weights[s.dimension] * s.score for s in usable) / total_weight

    notes = list(context.notes)
    if context.market_trend_score is not None and params.market_trend_influence:
        influence = params.market_trend_influence
        blended = (1 - influence) * blended + influence * context.market_trend_score
        notes.append(
            f"tilted {influence:.0%} toward market trend score {context.market_trend_score:.2f}"
        )
    elif context.market_trend_score is None:
        notes.append("no market-regime input; view is stock-specific only")

    return Expectation(
        symbol=symbol,
        horizon_days=horizon_days,
        expected_score=blended,
        uncertainty=_uncertainty(usable, len(scores)),
        dimension_scores=scores,
        context_notes=tuple(notes),
    )


def _uncertainty(usable: tuple[DimensionScore, ...], total: int) -> float:
    """Rough confidence proxy in [0, 1], where 1 is least certain.

    Two things make a view weak: few dimensions contributing, and those dimensions disagreeing.
    Both are counted, because a single dimension agreeing with itself is not conviction.
    """
    coverage = len(usable) / total if total else 0.0
    if len(usable) < 2:
        disagreement = 0.5
    else:
        mean = sum(score.score for score in usable) / len(usable)
        variance = sum((score.score - mean) ** 2 for score in usable) / len(usable)
        # Scores are percentiles in [0,1], whose maximum possible variance is 0.25.
        disagreement = min(1.0, (variance / 0.25) ** 0.5)
    return round(min(1.0, 0.5 * (1 - coverage) + 0.5 * disagreement), 4)


def _validate_unit_score(value: float | None, label: str) -> None:
    if value is not None and (not isfinite(value) or not 0.0 <= value <= 1.0):
        raise ValueError(f"{label} must be finite and inside [0, 1]")
