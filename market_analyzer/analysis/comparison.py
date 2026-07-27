from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from market_analyzer.models.dimensions import Action, Expectation, Recommendation


@dataclass(frozen=True)
class DecisionParams:
    """Layer-4 thresholds. Tunable like every other decision boundary, not fixed truth.

    The two thresholds are deliberately *not* equal. `buy_percentile` is the bar a stock must
    clear to be worth starting a position; `sell_percentile` is the much lower bar it must fall
    through before an existing position is closed. The gap between them is a dead band.

    Without that gap, a stock hovering near the cutoff would be bought and sold repeatedly on
    noise. With it, an existing holding is given the benefit of the doubt — which is the intended
    behaviour: prematurely closing a position that continues to compound forfeits the entire
    remaining run, whereas holding a mediocre one costs opportunity but preserves capital. The
    evaluation objective already weights those two errors unequally; this is where that belief
    turns into action.
    """

    buy_percentile: float = 0.70
    trim_percentile: float = 0.35
    sell_percentile: float = 0.20

    # Above this, the view is too weak to act on regardless of where it ranks.
    #
    # Calibrated against the uncertainty scale in `expectation.py`, which is
    # `0.5 * (1 - coverage) + 0.5 * disagreement` and therefore **cannot exceed 0.5 when every
    # dimension reported**. A threshold above 0.5 would make this guard unreachable except
    # through missing data, silently disabling it for the case it exists to catch: dimensions
    # that flatly contradict each other. 0.45 blocks near-total disagreement while still acting
    # on a single confident dimension.
    max_uncertainty_to_act: float = 0.45

    # Selling realises tax and pays the spread, so a switch must be clearly better, not
    # marginally. Expressed as the extra ranking margin a candidate needs to displace a holding.
    switching_cost_margin: float = 0.10

    def __post_init__(self) -> None:
        values = {
            "buy_percentile": self.buy_percentile,
            "trim_percentile": self.trim_percentile,
            "sell_percentile": self.sell_percentile,
            "max_uncertainty_to_act": self.max_uncertainty_to_act,
        }
        for name, value in values.items():
            if not isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be finite and inside [0, 1]")
        if not isfinite(self.switching_cost_margin) or self.switching_cost_margin < 0:
            raise ValueError("switching_cost_margin must be finite and non-negative")
        if self.buy_percentile + self.switching_cost_margin > 1.0:
            raise ValueError("buy threshold plus switching-cost margin cannot exceed 1")
        if not self.sell_percentile <= self.trim_percentile <= self.buy_percentile:
            raise ValueError(
                "thresholds must satisfy sell <= trim <= buy so the dead band is well formed"
            )


def rank_candidates(
    expectations: tuple[Expectation, ...],
    held_symbols: frozenset[str] = frozenset(),
    params: DecisionParams | None = None,
) -> tuple[Recommendation, ...]:
    """Layer 4: compare candidates against each other and suggest an action for each.

    Choosing between stocks is inherently relative — a stock that falls 5% while the market falls
    20% was a good hold — so ranking happens across the whole candidate set rather than judging
    each name in isolation.

    Stocks with no usable expectation are returned with `NO_ACTION` rather than being dropped, so
    that a missing opinion stays visible instead of quietly shrinking the candidate set.
    """
    params = params or DecisionParams()
    normalized_holdings = frozenset(symbol.strip().upper() for symbol in held_symbols)

    usable = [e for e in expectations if e.available]
    unusable = [e for e in expectations if not e.available]

    # Rank 1 is the most favourable. Ties break on lower uncertainty, then symbol for stability.
    usable.sort(key=lambda e: (-e.expected_score, e.uncertainty, e.symbol))
    count = len(usable)

    recommendations: list[Recommendation] = []
    previous_key: tuple[float, float] | None = None
    shared_rank = 0
    for index, expectation in enumerate(usable, start=1):
        rank_key = (expectation.expected_score, expectation.uncertainty)
        if rank_key != previous_key:
            shared_rank = index
            previous_key = rank_key
        recommendation = Recommendation(
            symbol=expectation.symbol,
            horizon_days=expectation.horizon_days,
            action=Action.NO_ACTION,
            rank=shared_rank,
            candidate_count=count,
            expectation=expectation,
            buy_score=_confidence_adjusted_score(expectation),
            sell_score=_confidence_adjusted_score(expectation, invert=True),
        )
        action, rationale = _decide(
            recommendation, held=expectation.symbol.upper() in normalized_holdings, params=params
        )
        recommendations.append(
            Recommendation(
                symbol=recommendation.symbol,
                horizon_days=recommendation.horizon_days,
                action=action,
                rank=recommendation.rank,
                candidate_count=count,
                expectation=expectation,
                buy_score=recommendation.buy_score,
                sell_score=recommendation.sell_score,
                rationale=rationale,
            )
        )

    for expectation in unusable:
        recommendations.append(
            Recommendation(
                symbol=expectation.symbol,
                horizon_days=expectation.horizon_days,
                action=Action.NO_ACTION,
                rank=count + 1,
                candidate_count=count,
                expectation=expectation,
                buy_score=None,
                sell_score=None,
                rationale="no usable expectation; insufficient data to form a view",
            )
        )
    return tuple(recommendations)


def _decide(
    recommendation: Recommendation, held: bool, params: DecisionParams
) -> tuple[Action, str]:
    opportunity = recommendation.expectation.expected_score
    if opportunity is None:
        return Action.NO_ACTION, "no usable expectation; insufficient data to form a view"
    uncertainty = recommendation.expectation.uncertainty

    if uncertainty > params.max_uncertainty_to_act:
        held_note = "holding unchanged" if held else "no position"
        return (
            Action.HOLD if held else Action.NO_ACTION,
            f"view too uncertain to act on ({uncertainty:.2f}); {held_note}",
        )

    if held:
        # An existing position falls through the dead band before it is closed.
        if opportunity < params.sell_percentile:
            return (
                Action.SELL,
                f"reference-normalized opportunity score {opportunity:.0%} is below the "
                f"{params.sell_percentile:.0%} exit threshold",
            )
        if opportunity < params.trim_percentile:
            return (
                Action.TRIM,
                f"opportunity score {opportunity:.0%} is weak but above the "
                f"{params.sell_percentile:.0%} exit threshold",
            )
        return (
            Action.HOLD,
            f"opportunity score {opportunity:.0%} is above the exit threshold",
        )

    # A new position has to clear a higher bar than an existing one has to hold, and must also
    # cover the cost of the switch it implies.
    if opportunity >= params.buy_percentile + params.switching_cost_margin:
        return (
            Action.BUY,
            f"reference-normalized opportunity score {opportunity:.0%} clears the "
            f"{params.buy_percentile:.0%} entry threshold plus a "
            f"{params.switching_cost_margin:.0%} switching-cost margin",
        )
    if opportunity >= params.buy_percentile:
        return (
            Action.NO_ACTION,
            f"opportunity score {opportunity:.0%} is attractive, but not by enough to cover "
            "switching costs",
        )
    return (
        Action.NO_ACTION,
        f"opportunity score {opportunity:.0%} is below the "
        f"{params.buy_percentile:.0%} entry threshold",
    )


def _confidence_adjusted_score(expectation: Expectation, invert: bool = False) -> float | None:
    """Simple baseline score for strategy consumers; uncertainty suppresses both directions."""
    if expectation.expected_score is None:
        return None
    directional = 1.0 - expectation.expected_score if invert else expectation.expected_score
    return round(directional * (1.0 - expectation.uncertainty), 4)
