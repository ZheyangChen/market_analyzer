from __future__ import annotations

from dataclasses import dataclass, field

from market_analyzer.analysis.comparison import DecisionParams, rank_candidates
from market_analyzer.analysis.dimensions import (
    ACTIVE_DIMENSIONS,
    DimensionModule,
    measure_universe,
    normalize_composite_cross_section,
    normalize_cross_section,
)
from market_analyzer.analysis.expectation import (
    ExpectationParams,
    MarketContext,
    combine_scores,
)
from market_analyzer.data.providers import CompanyDataProvider, ProviderError
from market_analyzer.models.company import CompanySnapshot, PeerGroup
from market_analyzer.models.dimensions import (
    DimensionMeasurement,
    DimensionScore,
    Expectation,
    Recommendation,
)


@dataclass(frozen=True)
class LayeredRequest:
    """One cross-sectional evaluation: every candidate, on one date, at one horizon."""

    candidate_symbols: tuple[str, ...]
    reference_symbols: tuple[str, ...] = ()
    peers: dict[str, tuple[str, ...]] = field(default_factory=dict)
    as_of: str | None = None
    horizon_days: int = 365
    held_symbols: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not any(symbol.strip() for symbol in self.candidate_symbols):
            raise ValueError("at least one candidate symbol is required")
        if self.horizon_days <= 0:
            raise ValueError("horizon_days must be positive")


@dataclass(frozen=True)
class LayeredResult:
    model_version: str
    as_of: str | None
    horizon_days: int
    candidate_symbols: tuple[str, ...]
    reference_symbols: tuple[str, ...]
    snapshots: dict[str, CompanySnapshot]
    measurements: dict[str, tuple[DimensionMeasurement, ...]]
    scores: dict[str, tuple[DimensionScore, ...]]
    reference_scores: dict[str, tuple[DimensionScore, ...]]
    expectations: tuple[Expectation, ...]
    recommendations: tuple[Recommendation, ...]
    collection_errors: dict[str, str] = field(default_factory=dict)

    def recommendation_for(self, symbol: str) -> Recommendation | None:
        return next((r for r in self.recommendations if r.symbol == symbol.upper()), None)


@dataclass
class LayeredPipeline:
    """Runs the four-layer model end to end across a universe.

    Distinct from `AnalysisPipeline`, which produces a single-stock explanatory report. This one
    evaluates every candidate together, because layers 2b and 4 are inherently cross-sectional:
    a percentile needs a population, and "which should I own" is a comparison, not a verdict on
    one stock in isolation.
    """

    provider: CompanyDataProvider
    dimensions: tuple[DimensionModule, ...] = ACTIVE_DIMENSIONS
    expectation_params: ExpectationParams = field(default_factory=ExpectationParams)
    decision_params: DecisionParams = field(default_factory=DecisionParams)
    model_version: str = "quality-vertical-slice.v2"

    def run(self, request: LayeredRequest, context: MarketContext | None = None) -> LayeredResult:
        context = context or MarketContext(as_of=request.as_of)
        _validate_context_date(request, context)

        # Layer 1: collect, point-in-time. Each candidate gets its own peer group, since relative
        # dimensions need business-similar comparators rather than the whole universe.
        candidate_symbols = _normalized_unique(request.candidate_symbols)
        reference_symbols = tuple(
            symbol
            for symbol in _normalized_unique(request.reference_symbols)
            if symbol not in candidate_symbols
        )
        analysis_symbols = (*candidate_symbols, *reference_symbols)
        peer_groups, snapshots, collection_errors = self._collect(request, analysis_symbols)

        # Layer 2: measure per stock, then standardise across the universe on this date.
        scores_by_symbol: dict[str, list[DimensionScore]] = {s: [] for s in peer_groups}
        measurements_by_symbol: dict[str, list[DimensionMeasurement]] = {
            s: [] for s in peer_groups
        }
        for module in self.dimensions:
            measurements = measure_universe(module, peer_groups)
            components = getattr(module, "COMPONENTS", ())
            if components:
                # Composite dimensions standardise each component before combining, so that a
                # company measured from two components is not ranked against one measured from
                # four as though the two numbers meant the same thing.
                normalized = normalize_composite_cross_section(measurements, components)
            else:
                normalized = normalize_cross_section(measurements, module.higher_is_better)
            for symbol, measurement in measurements.items():
                measurements_by_symbol[symbol].append(measurement)
            for symbol, score in normalized.items():
                scores_by_symbol[symbol].append(score)

        # Layer 3: blend into an expectation, adding information beyond the individual stock.
        expectations = tuple(
            combine_scores(
                symbol=symbol,
                horizon_days=request.horizon_days,
                scores=tuple(scores),
                context=context,
                params=self.expectation_params,
            )
            for symbol in candidate_symbols
            for scores in (scores_by_symbol[symbol],)
        )

        # Layer 4: compare candidates against each other and suggest actions.
        recommendations = rank_candidates(
            expectations, held_symbols=request.held_symbols, params=self.decision_params
        )

        return LayeredResult(
            model_version=self.model_version,
            as_of=request.as_of,
            horizon_days=request.horizon_days,
            candidate_symbols=candidate_symbols,
            reference_symbols=reference_symbols,
            snapshots=snapshots,
            measurements={
                symbol: tuple(measurements)
                for symbol, measurements in measurements_by_symbol.items()
            },
            scores={
                symbol: tuple(scores_by_symbol[symbol]) for symbol in candidate_symbols
            },
            reference_scores={
                symbol: tuple(scores_by_symbol[symbol]) for symbol in reference_symbols
            },
            expectations=expectations,
            recommendations=recommendations,
            collection_errors=collection_errors,
        )

    def _collect(
        self, request: LayeredRequest, analysis_symbols: tuple[str, ...]
    ) -> tuple[dict[str, PeerGroup], dict[str, CompanySnapshot], dict[str, str]]:
        # Fetch each symbol once even when it appears in several peer groups; provider calls are
        # the expensive part and companyfacts payloads are large.
        peer_map = {
            symbol.strip().upper(): tuple(peer.strip().upper() for peer in peers)
            for symbol, peers in request.peers.items()
        }
        wanted: list[str] = []
        for base in analysis_symbols:
            for candidate in (base, *peer_map.get(base, ())):
                normalized = candidate.strip().upper()
                if normalized and normalized not in wanted:
                    wanted.append(normalized)

        snapshots = {}
        collection_errors: dict[str, str] = {}
        for symbol in wanted:
            try:
                snapshot = self.provider.get_company_snapshot(symbol, as_of=request.as_of)
            except ProviderError as exc:
                collection_errors[symbol] = str(exc)
                continue
            if request.as_of is not None and snapshot.point_in_time_as_of != request.as_of:
                collection_errors[symbol] = (
                    f"provider did not supply a verified point-in-time snapshot for "
                    f"{request.as_of}"
                )
                continue
            snapshots[symbol] = snapshot

        peer_groups: dict[str, PeerGroup] = {}
        for base in analysis_symbols:
            members = tuple(
                snapshots[s]
                for s in (base, *peer_map.get(base, ()))
                if s in snapshots
            )
            peer_groups[base] = PeerGroup(base_symbol=base, companies=members)
        return peer_groups, snapshots, collection_errors


def _validate_context_date(request: LayeredRequest, context: MarketContext) -> None:
    if context.as_of is not None and context.as_of != request.as_of:
        raise ValueError(
            f"market context date {context.as_of} does not match request date {request.as_of}"
        )
    has_external_values = context.market_trend_score is not None or bool(context.sector_scores)
    if request.as_of is not None and has_external_values and context.as_of is None:
        raise ValueError("historical market context must carry the same as_of date as the request")


def _normalized_unique(symbols: tuple[str, ...]) -> tuple[str, ...]:
    normalized: list[str] = []
    for symbol in symbols:
        candidate = symbol.strip().upper()
        if candidate and candidate not in normalized:
            normalized.append(candidate)
    return tuple(normalized)
