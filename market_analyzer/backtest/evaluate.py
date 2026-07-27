from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from market_analyzer.models.analysis import ValuationLabel
from market_analyzer.models.market import PricePoint, PriceSeries


DEFAULT_MAX_PRICE_STALENESS_DAYS = 7


@dataclass(frozen=True)
class EvaluationParams:
    """How a label is judged against what the stock actually did.

    Like `ScoringParams`, these are starting points meant to move as evidence accumulates.
    """

    # Judging is relative to a benchmark: in a rising market almost every "undervalued" call
    # looks right, which measures the market rather than the model.
    benchmark_symbol: str = "SPY"

    # Horizons at which each label is scored, in calendar days.
    horizons_days: tuple[int, ...] = (365, 1095)

    # Excess return inside this band counts as the market having been roughly right, which is
    # what "fairly valued" claims.
    fairly_valued_band: float = 0.10

    # Asymmetric loss. Calling a future compounder overvalued triggers a sale and forfeits the
    # entire run; calling a laggard cheap costs opportunity but leaves the capital intact.
    false_overvalued_weight: float = 3.0
    false_undervalued_weight: float = 1.0
    false_fairly_valued_weight: float = 0.5


@dataclass(frozen=True)
class ForwardReturn:
    symbol: str
    as_of: str
    horizon_days: int
    start_date: str
    end_date: str
    symbol_return: float
    benchmark_return: float

    @property
    def excess_return(self) -> float:
        """Total return minus benchmark total return, both dividend-adjusted."""
        return self.symbol_return - self.benchmark_return


@dataclass(frozen=True)
class LabelOutcome:
    """One label, plus what the market did afterwards."""

    symbol: str
    as_of: str
    label: ValuationLabel
    confidence: str
    forward: ForwardReturn
    params: EvaluationParams = field(default=EvaluationParams(), repr=False)

    @property
    def scored(self) -> bool:
        """False when the analyzer declined to make a claim, so there is nothing to score."""
        return self.label is not ValuationLabel.INSUFFICIENT_DATA

    @property
    def correct(self) -> bool | None:
        excess = self.forward.excess_return
        band = self.params.fairly_valued_band
        if self.label is ValuationLabel.POSSIBLY_UNDERVALUED:
            return excess > 0
        if self.label is ValuationLabel.POSSIBLY_OVERVALUED:
            return excess < 0
        if self.label is ValuationLabel.FAIRLY_VALUED:
            return abs(excess) <= band
        return None

    @property
    def loss(self) -> float:
        """Magnitude-weighted, asymmetric penalty. Zero when the label was right.

        Scaled by how wrong it was: mislabelling a stock that went on to triple must cost more
        than mislabelling one that drifted 2%.
        """
        if not self.scored or self.correct:
            return 0.0
        excess = abs(self.forward.excess_return)
        if self.label is ValuationLabel.POSSIBLY_OVERVALUED:
            return self.params.false_overvalued_weight * excess
        if self.label is ValuationLabel.POSSIBLY_UNDERVALUED:
            return self.params.false_undervalued_weight * excess
        return self.params.false_fairly_valued_weight * excess

    @property
    def error_kind(self) -> str | None:
        """Human-readable error class, for reporting which mistake dominates."""
        if not self.scored or self.correct:
            return None
        if self.label is ValuationLabel.POSSIBLY_OVERVALUED:
            return "said overvalued, then outperformed"
        if self.label is ValuationLabel.POSSIBLY_UNDERVALUED:
            return "said undervalued, then underperformed"
        return "said fairly valued, then moved sharply"


def total_return(
    series: PriceSeries,
    start: str,
    end: str,
    max_staleness_days: int = DEFAULT_MAX_PRICE_STALENESS_DAYS,
) -> float | None:
    """Adjusted-close return between the last session on or before each date.

    Returns None when either endpoint has no observation, rather than silently reaching for a
    nearby price, which would quietly shift the measurement window.
    """
    if max_staleness_days < 0:
        raise ValueError("max_staleness_days must be non-negative")
    start_point = _point_on_or_before(series, start, max_staleness_days)
    end_point = _point_on_or_before(series, end, max_staleness_days)
    if start_point is None or end_point is None or start_point.close <= 0:
        return None
    return end_point.close / start_point.close - 1


def build_forward_return(
    symbol: str,
    as_of: str,
    horizon_days: int,
    symbol_series: PriceSeries,
    benchmark_series: PriceSeries,
    max_staleness_days: int = DEFAULT_MAX_PRICE_STALENESS_DAYS,
) -> ForwardReturn | None:
    end = (date.fromisoformat(as_of) + timedelta(days=horizon_days)).isoformat()
    symbol_return = total_return(symbol_series, as_of, end, max_staleness_days)
    benchmark_return = total_return(benchmark_series, as_of, end, max_staleness_days)
    if symbol_return is None or benchmark_return is None:
        return None
    return ForwardReturn(
        symbol=symbol,
        as_of=as_of,
        horizon_days=horizon_days,
        start_date=as_of,
        end_date=end,
        symbol_return=symbol_return,
        benchmark_return=benchmark_return,
    )


@dataclass(frozen=True)
class BacktestSummary:
    horizon_days: int
    outcomes: tuple[LabelOutcome, ...]

    @property
    def scored(self) -> tuple[LabelOutcome, ...]:
        return tuple(outcome for outcome in self.outcomes if outcome.scored)

    @property
    def coverage(self) -> float:
        """Share of observations where the analyzer actually committed to a label."""
        if not self.outcomes:
            return 0.0
        return len(self.scored) / len(self.outcomes)

    @property
    def accuracy(self) -> float | None:
        scored = self.scored
        if not scored:
            return None
        return sum(1 for outcome in scored if outcome.correct) / len(scored)

    @property
    def mean_loss(self) -> float | None:
        """The number to minimise when tuning. Lower is better."""
        scored = self.scored
        if not scored:
            return None
        return sum(outcome.loss for outcome in scored) / len(scored)

    def errors_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for outcome in self.scored:
            kind = outcome.error_kind
            if kind is not None:
                counts[kind] = counts.get(kind, 0) + 1
        return counts

    def worst_misses(self, limit: int = 5) -> tuple[LabelOutcome, ...]:
        """Highest-loss calls — the cases worth reading individually."""
        return tuple(sorted(self.scored, key=lambda outcome: outcome.loss, reverse=True)[:limit])


def summarize(outcomes: tuple[LabelOutcome, ...], horizon_days: int) -> BacktestSummary:
    return BacktestSummary(
        horizon_days=horizon_days,
        outcomes=tuple(o for o in outcomes if o.forward.horizon_days == horizon_days),
    )


def rescore(outcomes: tuple[LabelOutcome, ...], params: EvaluationParams) -> tuple[LabelOutcome, ...]:
    """Re-judge existing outcomes under different evaluation parameters.

    Lets a tuning loop sweep the loss weights without re-fetching data or re-running analysis.
    """
    return tuple(replace(outcome, params=params) for outcome in outcomes)


def _point_on_or_before(
    series: PriceSeries, target: str, max_staleness_days: int
) -> PricePoint | None:
    candidate: PricePoint | None = None
    for point in series.points:
        if point.date <= target:
            candidate = point
        else:
            break
    if candidate is None:
        return None
    age = date.fromisoformat(target) - date.fromisoformat(candidate.date)
    if age.days > max_staleness_days:
        return None
    return candidate
