from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite


class Action(str, Enum):
    """What layer 4 suggests doing about a position."""

    BUY = "buy"
    HOLD = "hold"
    TRIM = "trim"
    SELL = "sell"
    NO_ACTION = "no action"


@dataclass(frozen=True)
class DimensionMeasurement:
    """Layer 2a: one dimension measured for one stock, before standardisation.

    `raw_value` stays in its natural units so a human can read it. It is deliberately *not*
    direction-corrected — the normaliser owns direction, so that every score reaching layer 3
    obeys "higher is better" by construction rather than by each module remembering to negate.
    """

    dimension: str
    raw_value: float | None
    inputs: dict[str, float | str | None] = field(default_factory=dict)
    note: str = ""
    # Per-component raw values for a composite dimension. Kept separate from `inputs` because
    # these are standardised individually: blending components *before* standardisation makes a
    # company measured from two components incomparable with one measured from four, since the
    # blended number then means something different for each.
    components: dict[str, float | None] = field(default_factory=dict)

    @property
    def available(self) -> bool:
        return self.raw_value is not None or any(
            value is not None for value in self.components.values()
        )


@dataclass(frozen=True)
class ComponentSpec:
    """One measurable part of a composite dimension."""

    name: str
    weight: float
    higher_is_better: bool = True

    def __post_init__(self) -> None:
        if not isfinite(self.weight) or self.weight <= 0:
            raise ValueError(f"component {self.name!r} weight must be finite and positive")


@dataclass(frozen=True)
class DimensionScore:
    """Layer 2b: a measurement standardised across the universe on one date.

    `score` is a percentile in [0, 1] where **higher is always more favourable for future
    return**, whatever the underlying dimension's natural direction. `None` means the dimension
    could not be measured for this stock; it must never be silently treated as neutral.
    """

    dimension: str
    symbol: str
    score: float | None
    raw_value: float | None
    peer_count: int = 0
    note: str = ""
    # Share of the dimension's component weight that was actually measurable. 1.0 for a simple
    # dimension. Reported so a consumer can see that two equal scores are not equally informed.
    component_coverage: float = 1.0
    component_scores: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.score is not None and (not isfinite(self.score) or not 0.0 <= self.score <= 1.0):
            raise ValueError("dimension score must be finite and inside [0, 1]")

    @property
    def available(self) -> bool:
        return self.score is not None


@dataclass(frozen=True)
class Expectation:
    """Layer 3: expected forward performance for one stock at one horizon.

    Deliberately not a price target. `expected_score` is monotonic in expected excess return
    versus the benchmark, not a currency amount — the honest claim from this data is directional
    and relative, and a price target would invite false precision.
    """

    symbol: str
    horizon_days: int
    expected_score: float | None
    uncertainty: float
    dimension_scores: tuple[DimensionScore, ...] = ()
    context_notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.expected_score is not None and (
            not isfinite(self.expected_score) or not 0.0 <= self.expected_score <= 1.0
        ):
            raise ValueError("expected score must be finite and inside [0, 1]")
        if not isfinite(self.uncertainty) or not 0.0 <= self.uncertainty <= 1.0:
            raise ValueError("uncertainty must be finite and inside [0, 1]")

    @property
    def available(self) -> bool:
        return self.expected_score is not None

    @property
    def coverage(self) -> float:
        """Share of dimensions that actually contributed. Low coverage means a thin opinion."""
        if not self.dimension_scores:
            return 0.0
        return sum(1 for s in self.dimension_scores if s.available) / len(self.dimension_scores)


@dataclass(frozen=True)
class Recommendation:
    """Layer 4: what to do about one stock, given every other candidate."""

    symbol: str
    horizon_days: int
    action: Action
    rank: int
    candidate_count: int
    expectation: Expectation
    buy_score: float | None = None
    sell_score: float | None = None
    rationale: str = ""

    @property
    def percentile(self) -> float:
        """Position in the ranking, 1.0 being the most favourable candidate."""
        if self.candidate_count <= 1:
            return 1.0
        return 1.0 - (self.rank - 1) / (self.candidate_count - 1)
