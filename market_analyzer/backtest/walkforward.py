from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from statistics import mean, median

from market_analyzer.backtest.diagnostic import (
    DiagnosticBatch,
    evaluate_diagnostic_batch,
    freeze_diagnostic_batch,
    summarize_diagnostic,
)
from market_analyzer.data.providers import CompanyDataProvider
from market_analyzer.data.yahoo import YahooFinanceProvider
from market_analyzer.model_specs import BASELINE_MODEL_VERSION


@dataclass(frozen=True)
class WalkForwardPanel:
    as_of_dates: tuple[str, ...]
    horizon_days: int
    benchmark_symbol: str
    batches: tuple[DiagnosticBatch, ...]
    summary: dict[str, object] = field(default_factory=dict)


def run_walk_forward_panel(
    symbols: tuple[str, ...],
    as_of_dates: tuple[str, ...],
    horizon_days: int,
    analysis_provider: CompanyDataProvider,
    price_provider: YahooFinanceProvider,
    benchmark_symbol: str = "SPY",
    model_version: str = BASELINE_MODEL_VERSION,
) -> WalkForwardPanel:
    """Run non-overlapping point-in-time batches with a panel-wide leakage boundary."""
    dates = _validate_dates(as_of_dates, horizon_days)

    # Freeze every date before asking for the first realized outcome. Results from an early period
    # therefore cannot alter analysis of a later period inside the same run.
    frozen = tuple(
        freeze_diagnostic_batch(
            symbols=symbols,
            as_of=as_of,
            horizon_days=horizon_days,
            analysis_provider=analysis_provider,
            benchmark_symbol=benchmark_symbol,
            model_version=model_version,
        )
        for as_of in dates
    )
    batches = tuple(
        evaluate_diagnostic_batch(batch, price_provider) for batch in frozen
    )
    return WalkForwardPanel(
        as_of_dates=dates,
        horizon_days=horizon_days,
        benchmark_symbol=benchmark_symbol.upper(),
        batches=batches,
        summary=summarize_walk_forward(batches),
    )


def summarize_walk_forward(
    batches: tuple[DiagnosticBatch, ...],
) -> dict[str, object]:
    all_cases = tuple(case for batch in batches for case in batch.cases)
    pooled = summarize_diagnostic(all_cases)
    period_correlations = [
        float(value)
        for batch in batches
        for value in (batch.summary.get("score_excess_return_spearman"),)
        if value is not None
    ]
    return {
        "period_count": len(batches),
        "evaluable_period_count": sum(
            batch.summary.get("evaluated_count", 0) > 0 for batch in batches
        ),
        "observation_count": len(all_cases),
        "scored_observation_count": pooled["scored_count"],
        "evaluated_observation_count": pooled["evaluated_count"],
        "period_spearman_values": period_correlations,
        "mean_period_spearman": mean(period_correlations) if period_correlations else None,
        "median_period_spearman": (
            median(period_correlations) if period_correlations else None
        ),
        "positive_period_spearman_rate": (
            sum(value > 0 for value in period_correlations) / len(period_correlations)
            if period_correlations
            else None
        ),
        "pooled_descriptive_statistics": pooled,
    }


def _validate_dates(as_of_dates: tuple[str, ...], horizon_days: int) -> tuple[str, ...]:
    if horizon_days <= 0:
        raise ValueError("horizon_days must be positive")
    if not as_of_dates:
        raise ValueError("at least one as-of date is required")
    parsed = tuple(date.fromisoformat(value) for value in as_of_dates)
    if tuple(sorted(parsed)) != parsed or len(set(parsed)) != len(parsed):
        raise ValueError("as-of dates must be unique and sorted")
    for earlier, later in zip(parsed, parsed[1:], strict=False):
        if (later - earlier).days < horizon_days:
            raise ValueError(
                "as-of dates produce overlapping outcome windows; use wider spacing or "
                "a shorter horizon"
            )
    return tuple(value.isoformat() for value in parsed)
