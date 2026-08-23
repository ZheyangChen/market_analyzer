from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from market_analyzer.backtest.diagnostic import DiagnosticBatch
from market_analyzer.reports.layered_json import layered_result_to_dict

SCHEMA_VERSION = "market-analyzer.diagnostic-batch.v2"


def diagnostic_batch_to_json(batch: DiagnosticBatch) -> str:
    return json.dumps(diagnostic_batch_to_dict(batch), indent=2)


def diagnostic_batch_to_dict(batch: DiagnosticBatch) -> dict[str, Any]:
    rows = []
    for case in batch.cases:
        recommendation = case.analysis.recommendation_for(case.symbol)
        forward = case.forward_return
        rows.append(
            {
                "symbol": case.symbol,
                "reference_symbols": list(case.reference_symbols),
                "quality_opportunity_score_0_100": _percent(case.opportunity_score),
                "decision_support_label": (
                    recommendation.action.value if recommendation is not None else "no action"
                ),
                "buy_score_0_100": (
                    _percent(recommendation.buy_score) if recommendation is not None else None
                ),
                "symbol_return_percent": (
                    _percent(forward.symbol_return) if forward is not None else None
                ),
                "benchmark_return_percent": (
                    _percent(forward.benchmark_return) if forward is not None else None
                ),
                "excess_return_percentage_points": (
                    _percent(forward.excess_return) if forward is not None else None
                ),
                "realized_outcome_bucket": (
                    _outcome_bucket(forward.excess_return) if forward is not None else None
                ),
                "evaluation_error": case.evaluation_error,
            }
        )
    outcomes = tuple(
        case.forward_return for case in batch.cases if case.forward_return is not None
    )
    evaluation_errors = {
        case.symbol: case.evaluation_error
        for case in batch.cases
        if case.evaluation_error is not None
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "experiment": {
            "as_of": batch.as_of,
            "horizon_days": batch.horizon_days,
            "benchmark_symbol": batch.benchmark_symbol,
            "model_policy": (
                f"Frozen {batch.analysis.model_version}; no tuning during this run."
            ),
            "analysis_provider": batch.analysis_provider,
            "outcome_provider": batch.outcome_provider,
            "normalization_policy": (
                "One shared candidate-plus-reference population for every candidate in the batch."
            ),
            "shared_reference_symbols": list(batch.shared_reference_symbols),
            "selection_warning": (
                "Diagnostic cohort deliberately mixes known types of companies and is not an "
                "unbiased point-in-time market sample."
            ),
        },
        "summary": dict(batch.summary),
        "rows": rows,
        "shared_analysis": layered_result_to_dict(
            batch.analysis,
            outcomes,
            evaluation_errors,
        ),
        "benchmark_error": batch.benchmark_error,
    }


def _percent(value: float | None) -> float | None:
    return round(value * 100, 2) if value is not None else None


def _outcome_bucket(excess_return: float) -> str:
    if excess_return >= 0.25:
        return "strong outperformer"
    if excess_return >= 0.05:
        return "outperformer"
    if excess_return > -0.05:
        return "roughly market"
    if excess_return > -0.25:
        return "underperformer"
    return "severe underperformer"
