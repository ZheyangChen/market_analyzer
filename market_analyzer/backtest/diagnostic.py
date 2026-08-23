from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import sqrt

from market_analyzer.backtest.evaluate import ForwardReturn, build_forward_return
from market_analyzer.data.providers import CompanyDataProvider, ProviderError
from market_analyzer.data.yahoo import YahooFinanceProvider
from market_analyzer.layered_pipeline import LayeredPipeline, LayeredRequest, LayeredResult
from market_analyzer.model_specs import BASELINE_MODEL_VERSION, model_spec
from market_analyzer.reference_sets import references_for


@dataclass(frozen=True)
class DiagnosticCase:
    symbol: str
    reference_symbols: tuple[str, ...]
    analysis: LayeredResult
    forward_return: ForwardReturn | None = None
    evaluation_error: str | None = None

    @property
    def opportunity_score(self) -> float | None:
        recommendation = self.analysis.recommendation_for(self.symbol)
        return (
            recommendation.expectation.expected_score
            if recommendation is not None
            else None
        )


@dataclass(frozen=True)
class DiagnosticBatch:
    as_of: str
    horizon_days: int
    benchmark_symbol: str
    analysis: LayeredResult
    shared_reference_symbols: tuple[str, ...]
    analysis_provider: str
    outcome_provider: str
    cases: tuple[DiagnosticCase, ...]
    benchmark_error: str | None = None
    summary: dict[str, float | int | None] = field(default_factory=dict)


def run_diagnostic_batch(
    symbols: tuple[str, ...],
    as_of: str,
    horizon_days: int,
    analysis_provider: CompanyDataProvider,
    price_provider: YahooFinanceProvider,
    benchmark_symbol: str = "SPY",
    model_version: str = BASELINE_MODEL_VERSION,
) -> DiagnosticBatch:
    """Freeze one point-in-time analysis, then evaluate its forward outcomes."""
    frozen = freeze_diagnostic_batch(
        symbols=symbols,
        as_of=as_of,
        horizon_days=horizon_days,
        analysis_provider=analysis_provider,
        benchmark_symbol=benchmark_symbol,
        model_version=model_version,
    )
    return evaluate_diagnostic_batch(frozen, price_provider)


def freeze_diagnostic_batch(
    symbols: tuple[str, ...],
    as_of: str,
    horizon_days: int,
    analysis_provider: CompanyDataProvider,
    benchmark_symbol: str = "SPY",
    model_version: str = BASELINE_MODEL_VERSION,
) -> DiagnosticBatch:
    """Create a point-in-time batch without requesting any future price."""
    normalized_symbols = _normalized_unique(symbols)
    local_references: dict[str, tuple[str, ...]] = {}
    for symbol in normalized_symbols:
        references = references_for((symbol,))
        if not references:
            raise ValueError(f"no declared reference set for {symbol}")
        local_references[symbol] = references

    # Absolute quality scores must share one population if candidates will later be ranked
    # against each other. Running one pipeline per candidate would produce incomparable local
    # percentiles (for example, best retailer versus worst semiconductor).
    shared_references = references_for(normalized_symbols)
    pipeline = model_spec(model_version).build_pipeline(analysis_provider)
    analysis = pipeline.run(
        LayeredRequest(
            candidate_symbols=normalized_symbols,
            reference_symbols=shared_references,
            as_of=as_of,
            horizon_days=horizon_days,
        )
    )
    analyses = [
        DiagnosticCase(
            symbol=symbol,
            reference_symbols=local_references[symbol],
            analysis=analysis,
        )
        for symbol in normalized_symbols
    ]
    analysis_provider_name = type(analysis_provider).__name__
    cases = tuple(analyses)
    return DiagnosticBatch(
        as_of=as_of,
        horizon_days=horizon_days,
        benchmark_symbol=benchmark_symbol.upper(),
        analysis=analysis,
        shared_reference_symbols=shared_references,
        analysis_provider=analysis_provider_name,
        outcome_provider="",
        cases=cases,
        summary=summarize_diagnostic(cases),
    )


def evaluate_diagnostic_batch(
    frozen: DiagnosticBatch,
    price_provider: YahooFinanceProvider,
) -> DiagnosticBatch:
    """Attach outcomes to an already-frozen analysis batch."""
    if any(case.forward_return is not None for case in frozen.cases):
        raise ValueError("diagnostic batch has already been evaluated")

    outcome_provider_name = type(price_provider).__name__
    end = _horizon_end(frozen.as_of, frozen.horizon_days)
    try:
        benchmark = price_provider.get_price_series(
            frozen.benchmark_symbol, frozen.as_of, end
        )
    except ProviderError as exc:
        cases = tuple(
            DiagnosticCase(
                symbol=case.symbol,
                reference_symbols=case.reference_symbols,
                analysis=case.analysis,
                evaluation_error=f"benchmark unavailable: {exc}",
            )
            for case in frozen.cases
        )
        return replace(
            frozen,
            outcome_provider=outcome_provider_name,
            cases=cases,
            benchmark_error=str(exc),
            summary=summarize_diagnostic(cases),
        )

    evaluated: list[DiagnosticCase] = []
    for case in frozen.cases:
        try:
            prices = price_provider.get_price_series(
                case.symbol, frozen.as_of, end
            )
        except ProviderError as exc:
            evaluated.append(
                DiagnosticCase(
                    symbol=case.symbol,
                    reference_symbols=case.reference_symbols,
                    analysis=case.analysis,
                    evaluation_error=str(exc),
                )
            )
            continue
        forward = build_forward_return(
            case.symbol,
            frozen.as_of,
            frozen.horizon_days,
            prices,
            benchmark,
        )
        evaluated.append(
            DiagnosticCase(
                symbol=case.symbol,
                reference_symbols=case.reference_symbols,
                analysis=case.analysis,
                forward_return=forward,
                evaluation_error=(
                    None
                    if forward is not None
                    else "forward return endpoints were unavailable or stale"
                ),
            )
        )

    cases = tuple(evaluated)
    return replace(
        frozen,
        outcome_provider=outcome_provider_name,
        cases=cases,
        benchmark_error=None,
        summary=summarize_diagnostic(cases),
    )


def summarize_diagnostic(
    cases: tuple[DiagnosticCase, ...],
) -> dict[str, float | int | None]:
    pairs = [
        (case.opportunity_score, case.forward_return.excess_return)
        for case in cases
        if case.opportunity_score is not None and case.forward_return is not None
    ]
    high = [outcome for score, outcome in pairs if score >= 0.75]
    low = [outcome for score, outcome in pairs if score <= 0.25]
    outcomes = [outcome for _, outcome in pairs]
    buy_cases = [
        case
        for case in cases
        if case.forward_return is not None
        and case.analysis.recommendation_for(case.symbol) is not None
        and case.analysis.recommendation_for(case.symbol).action.value == "buy"
    ]
    return {
        "case_count": len(cases),
        "scored_count": sum(case.opportunity_score is not None for case in cases),
        "evaluated_count": sum(case.forward_return is not None for case in cases),
        "score_excess_return_spearman": _spearman(pairs),
        "mean_excess_return": _mean(outcomes),
        "median_excess_return": _median(outcomes),
        "positive_excess_rate": (
            sum(outcome > 0 for outcome in outcomes) / len(outcomes) if outcomes else None
        ),
        "high_score_count": len(high),
        "high_score_mean_excess_return": _mean(high),
        "high_score_median_excess_return": _median(high),
        "low_score_count": len(low),
        "low_score_mean_excess_return": _mean(low),
        "low_score_median_excess_return": _median(low),
        "high_minus_low_mean_excess_return": (
            _mean(high) - _mean(low) if high and low else None
        ),
        "high_minus_low_median_excess_return": (
            _median(high) - _median(low) if high and low else None
        ),
        "buy_label_count": len(buy_cases),
        "buy_label_median_excess_return": _median(
            [case.forward_return.excess_return for case in buy_cases]
        ),
        "buy_label_positive_excess_rate": (
            sum(case.forward_return.excess_return > 0 for case in buy_cases) / len(buy_cases)
            if buy_cases
            else None
        ),
    }


def _spearman(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 3:
        return None
    score_ranks = _average_ranks([score for score, _ in pairs])
    outcome_ranks = _average_ranks([outcome for _, outcome in pairs])
    score_mean = _mean(score_ranks)
    outcome_mean = _mean(outcome_ranks)
    numerator = sum(
        (score - score_mean) * (outcome - outcome_mean)
        for score, outcome in zip(score_ranks, outcome_ranks, strict=True)
    )
    score_variance = sum((score - score_mean) ** 2 for score in score_ranks)
    outcome_variance = sum((outcome - outcome_mean) ** 2 for outcome in outcome_ranks)
    denominator = sqrt(score_variance * outcome_variance)
    return numerator / denominator if denominator else None


def _average_ranks(values: list[float]) -> list[float]:
    ordered = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(ordered):
        end = index
        while end + 1 < len(ordered) and ordered[end + 1][1] == ordered[index][1]:
            end += 1
        shared_rank = (index + end) / 2 + 1
        for position in range(index, end + 1):
            ranks[ordered[position][0]] = shared_rank
        index = end + 1
    return ranks


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[midpoint]
    return (ordered[midpoint - 1] + ordered[midpoint]) / 2


def _horizon_end(as_of: str, horizon_days: int) -> str:
    from datetime import date, timedelta

    return (date.fromisoformat(as_of) + timedelta(days=horizon_days)).isoformat()


def _normalized_unique(symbols: tuple[str, ...]) -> tuple[str, ...]:
    normalized: list[str] = []
    for symbol in symbols:
        candidate = symbol.strip().upper()
        if candidate and candidate not in normalized:
            normalized.append(candidate)
    if not normalized:
        raise ValueError("at least one diagnostic symbol is required")
    return tuple(normalized)
