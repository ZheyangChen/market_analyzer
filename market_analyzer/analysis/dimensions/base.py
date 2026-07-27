from __future__ import annotations

from math import isfinite
from typing import Protocol

from market_analyzer.models.company import CompanySnapshot, PeerGroup
from market_analyzer.models.dimensions import (
    ComponentSpec,
    DimensionMeasurement,
    DimensionScore,
)

# A cross-sectional percentile is only meaningful with enough peers to rank against. Below this,
# every stock would land at an extreme of the scale purely as an artefact of sample size.
MIN_CROSS_SECTION = 3


class DimensionModule(Protocol):
    """Layer 2a: measures one dimension for one stock.

    Modules declare their natural direction instead of negating internally, so direction handling
    lives in exactly one place (`normalize_cross_section`) and cannot drift between modules.
    """

    name: str
    higher_is_better: bool

    def measure(self, company: CompanySnapshot, peer_group: PeerGroup) -> DimensionMeasurement:
        """Return the raw value of this dimension for `company`, or a missing measurement."""


def measure_universe(
    module: DimensionModule, peer_groups: dict[str, PeerGroup]
) -> dict[str, DimensionMeasurement]:
    """Run one dimension module across every stock in the universe for a single date."""
    measurements: dict[str, DimensionMeasurement] = {}
    for symbol, peer_group in peer_groups.items():
        company = peer_group.base_company()
        if company is None:
            measurements[symbol] = DimensionMeasurement(
                dimension=module.name, raw_value=None, note="no company data"
            )
            continue
        measurements[symbol] = module.measure(company, peer_group)
    return measurements


def normalize_composite_cross_section(
    measurements: dict[str, DimensionMeasurement],
    components: tuple[ComponentSpec, ...],
    min_coverage: float = 0.5,
) -> dict[str, DimensionScore]:
    """Layer 2b for a composite dimension: standardise each component, *then* combine.

    Blending components before standardisation is the defect this replaces. Reweighting whichever
    components happen to exist changes what the blended number *means* per company — a firm scored
    from two components was being ranked against one scored from four, as though they measured the
    same thing.

    Standardising first makes every component a comparable percentile, so combining only the
    available ones is coherent. Two further guards:

    - **Coverage shrinkage.** The combined score is pulled toward the neutral midpoint in
      proportion to the weight that was missing. Knowing less should mean claiming less, rather
      than letting a confident two-component reading outrank a lukewarm four-component one.
    - **A coverage floor.** Below `min_coverage` the dimension reports `None` instead of guessing.
    """
    percentiles: dict[str, dict[str, float]] = {name.name: {} for name in components}
    for spec in components:
        component_values = {
            symbol: measurement.components.get(spec.name)
            for symbol, measurement in measurements.items()
        }
        usable = {
            symbol: value
            for symbol, value in component_values.items()
            if value is not None and isfinite(value)
        }
        if len(usable) < MIN_CROSS_SECTION:
            continue
        for symbol, rank in _percentile_ranks(usable).items():
            percentiles[spec.name][symbol] = rank if spec.higher_is_better else 1.0 - rank

    dimension = next(iter(measurements.values())).dimension if measurements else ""
    total_weight = sum(spec.weight for spec in components)
    population = max(
        (len(ranks) for ranks in percentiles.values()), default=0
    )

    scores: dict[str, DimensionScore] = {}
    for symbol, measurement in measurements.items():
        present = {
            spec: percentiles[spec.name][symbol]
            for spec in components
            if symbol in percentiles[spec.name]
        }
        covered = sum(spec.weight for spec in present)
        coverage = covered / total_weight if total_weight else 0.0
        component_scores = {spec.name: round(value, 6) for spec, value in present.items()}

        if not present or coverage < min_coverage:
            scores[symbol] = DimensionScore(
                dimension=measurement.dimension or dimension,
                symbol=symbol,
                score=None,
                raw_value=measurement.raw_value,
                peer_count=population,
                note=(
                    f"component coverage {coverage:.0%} is below the {min_coverage:.0%} floor; "
                    "the dimension cannot be scored comparably"
                    if present
                    else (measurement.note or "no component was measurable")
                ),
                component_coverage=round(coverage, 4),
                component_scores=component_scores,
            )
            continue

        blended = sum(spec.weight * value for spec, value in present.items()) / covered
        # Shrink toward neutral by the missing weight so partial information claims less.
        shrunk = coverage * blended + (1.0 - coverage) * 0.5
        note = measurement.note
        if coverage < 1.0:
            missing = sorted(spec.name for spec in components if spec not in present)
            note = (
                f"scored on {coverage:.0%} of component weight and shrunk toward neutral; "
                f"missing {', '.join(missing)}"
            )
        scores[symbol] = DimensionScore(
            dimension=measurement.dimension or dimension,
            symbol=symbol,
            score=round(shrunk, 6),
            raw_value=measurement.raw_value,
            peer_count=population,
            note=note,
            component_coverage=round(coverage, 4),
            component_scores=component_scores,
        )
    return scores


def _percentile_ranks(values: dict[str, float]) -> dict[str, float]:
    """Percentile rank in [0, 1], averaging ranks within ties."""
    ordered = sorted(values.items(), key=lambda item: item[1])
    ranks: dict[str, float] = {}
    index = 0
    while index < len(ordered):
        end = index
        while end + 1 < len(ordered) and ordered[end + 1][1] == ordered[index][1]:
            end += 1
        shared = (index + end) / 2
        for position in range(index, end + 1):
            ranks[ordered[position][0]] = shared
        index = end + 1
    count = len(ordered)
    return {symbol: (rank / (count - 1) if count > 1 else 0.5) for symbol, rank in ranks.items()}


def normalize_cross_section(
    measurements: dict[str, DimensionMeasurement], higher_is_better: bool
) -> dict[str, DimensionScore]:
    """Layer 2b: turn raw measurements into comparable percentile scores.

    Rank-based rather than z-score based on purpose: percentile ranks are robust to outliers and
    to shifts in the absolute level of a metric between regimes, both of which are common in
    financial data and both of which would distort a mean/standard-deviation scaling.

    The result is always oriented so that **higher is better**, regardless of the dimension's
    natural direction. Stocks with no measurement receive `score=None` and are excluded from the
    ranking rather than being parked at the midpoint, which would fabricate an opinion.
    """
    available = {
        symbol: measurement
        for symbol, measurement in measurements.items()
        if measurement.available and isfinite(measurement.raw_value)
    }
    dimension = next(iter(measurements.values())).dimension if measurements else ""

    if len(available) < MIN_CROSS_SECTION:
        return {
            symbol: DimensionScore(
                dimension=measurement.dimension or dimension,
                symbol=symbol,
                score=None,
                raw_value=measurement.raw_value,
                peer_count=len(available),
                note=(
                    f"cross-section of {len(available)} is too small to rank "
                    f"(need {MIN_CROSS_SECTION})"
                ),
            )
            for symbol, measurement in measurements.items()
        }

    # Average ranks within ties so that identical raw values receive identical scores.
    ordered = sorted(available.items(), key=lambda item: item[1].raw_value)
    ranks: dict[str, float] = {}
    index = 0
    while index < len(ordered):
        end = index
        while end + 1 < len(ordered) and ordered[end + 1][1].raw_value == ordered[index][1].raw_value:
            end += 1
        shared_rank = (index + end) / 2
        for position in range(index, end + 1):
            ranks[ordered[position][0]] = shared_rank
        index = end + 1

    count = len(ordered)
    scores: dict[str, DimensionScore] = {}
    for symbol, measurement in measurements.items():
        if symbol not in ranks:
            note = measurement.note
            if measurement.raw_value is not None and not isfinite(measurement.raw_value):
                note = "raw measurement is not finite"
            scores[symbol] = DimensionScore(
                dimension=measurement.dimension or dimension,
                symbol=symbol,
                score=None,
                raw_value=measurement.raw_value,
                peer_count=count,
                note=note or "not measurable",
            )
            continue
        percentile = ranks[symbol] / (count - 1) if count > 1 else 0.5
        scores[symbol] = DimensionScore(
            dimension=measurement.dimension or dimension,
            symbol=symbol,
            score=percentile if higher_is_better else 1.0 - percentile,
            raw_value=measurement.raw_value,
            peer_count=count,
            note=measurement.note,
        )
    return scores
