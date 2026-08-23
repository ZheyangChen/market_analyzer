from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from market_analyzer.backtest.evaluate import ForwardReturn
from market_analyzer.layered_pipeline import LayeredResult
from market_analyzer.models.dimensions import DimensionMeasurement, DimensionScore

SCHEMA_VERSION = "market-analyzer.layered.v1"
MODEL_VERSION = "quality-vertical-slice.v2"


def layered_result_to_json(
    result: LayeredResult,
    forward_returns: tuple[ForwardReturn, ...] = (),
    evaluation_errors: dict[str, str] | None = None,
) -> str:
    return json.dumps(
        layered_result_to_dict(result, forward_returns, evaluation_errors),
        indent=2,
    )


def layered_result_to_dict(
    result: LayeredResult,
    forward_returns: tuple[ForwardReturn, ...] = (),
    evaluation_errors: dict[str, str] | None = None,
) -> dict[str, Any]:
    expectations = {item.symbol: item for item in result.expectations}
    recommendations = {item.symbol: item for item in result.recommendations}

    candidates = []
    for symbol in result.candidate_symbols:
        snapshot = result.snapshots.get(symbol)
        expectation = expectations.get(symbol)
        recommendation = recommendations.get(symbol)
        candidates.append(
            {
                "symbol": symbol,
                "layer_1": {
                    "snapshot": _normalize(asdict(snapshot)) if snapshot is not None else None,
                    "point_in_time_verified": (
                        snapshot is not None
                        and result.as_of is not None
                        and snapshot.point_in_time_as_of == result.as_of
                    ),
                    "collection_error": result.collection_errors.get(symbol),
                },
                "layer_2": {
                    "measurements": [
                        _measurement_payload(item)
                        for item in result.measurements.get(symbol, ())
                    ],
                    "scores": [_score_payload(item) for item in result.scores.get(symbol, ())],
                },
                "layer_3": {
                    "horizon_days": result.horizon_days,
                    "opportunity_score_0_1": (
                        expectation.expected_score if expectation is not None else None
                    ),
                    "opportunity_score_0_100": _display_score(
                        expectation.expected_score if expectation is not None else None
                    ),
                    "uncertainty_0_1": (
                        expectation.uncertainty if expectation is not None else 1.0
                    ),
                    "coverage_0_1": expectation.coverage if expectation is not None else 0.0,
                    "context_notes": (
                        list(expectation.context_notes) if expectation is not None else []
                    ),
                },
                "layer_4": {
                    "candidate_rank": recommendation.rank if recommendation is not None else None,
                    "candidate_count": (
                        recommendation.candidate_count if recommendation is not None else 0
                    ),
                    "buy_score_0_100": _display_score(
                        recommendation.buy_score if recommendation is not None else None
                    ),
                    "sell_score_0_100": _display_score(
                        recommendation.sell_score if recommendation is not None else None
                    ),
                    "decision_support_label": (
                        recommendation.action.value if recommendation is not None else "no action"
                    ),
                    "rationale": recommendation.rationale if recommendation is not None else "",
                },
            }
        )

    references = [
        {
            "symbol": symbol,
            "measurements": [
                _measurement_payload(item) for item in result.measurements.get(symbol, ())
            ],
            "scores": [
                _score_payload(item) for item in result.reference_scores.get(symbol, ())
            ],
            "collection_error": result.collection_errors.get(symbol),
        }
        for symbol in result.reference_symbols
    ]

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "analysis": {
            "mode": "supplied_candidates",
            "as_of": result.as_of,
            "horizon_days": result.horizon_days,
            "candidate_symbols": list(result.candidate_symbols),
            "reference_symbols": list(result.reference_symbols),
        },
        "model": {
            "version": result.model_version,
            "active_dimensions": sorted(
                {
                    score.dimension
                    for scores in result.scores.values()
                    for score in scores
                }
            ),
            # Stated explicitly so a consuming package never has to reverse-engineer the numbers.
            "scoring_mechanics": {
                "dimension_score": (
                    "Cross-sectional percentile in [0,1] over the candidate-plus-reference "
                    "population on the as-of date; higher is always more favourable. Composite "
                    "dimensions standardise each component separately, combine the available "
                    "components by weight, then shrink toward 0.5 in proportion to the missing "
                    "component weight."
                ),
                "opportunity_score": (
                    "Weighted mean of the available dimension scores (equal weights by default)."
                ),
                "uncertainty": "0.5 * (1 - dimension_coverage) + 0.5 * dimension_disagreement.",
                "buy_score": "opportunity_score * (1 - uncertainty), rescaled to 0-100.",
                "sell_score": "(1 - opportunity_score) * (1 - uncertainty), rescaled to 0-100.",
                "decision_support_label": (
                    "Thresholds applied to the opportunity score, with a dead band so an existing "
                    "holding is retained at a level that would not justify a new position."
                ),
            },
            "limitations": [
                "Prototype vertical slice: quality is the only active dimension.",
                "No valuation, momentum, industry, technology-edge, sentiment, or macro score.",
                "Reference symbols are a disclosed starting set, not point-in-time peer membership.",
                "Historical fundamental cross-validation is not yet available from a second "
                "point-in-time provider.",
                "Scores are experimental decision support, not trade instructions.",
            ],
        },
        "candidates": candidates,
        "reference_universe": references,
        "collection_errors": dict(result.collection_errors),
        "historical_evaluation": {
            "separation": (
                "Outcomes were fetched after the point-in-time analysis completed and were not "
                "available to the model."
            ),
            "outcomes": [
                {
                    **_normalize(asdict(outcome)),
                    "excess_return": outcome.excess_return,
                }
                for outcome in forward_returns
            ],
            "errors": dict(evaluation_errors or {}),
        },
    }


def _measurement_payload(item: DimensionMeasurement) -> dict[str, Any]:
    return {
        "dimension": item.dimension,
        "raw_value": item.raw_value,
        "inputs": dict(item.inputs),
        "note": item.note,
    }


def _score_payload(item: DimensionScore) -> dict[str, Any]:
    return {
        "dimension": item.dimension,
        "raw_value": item.raw_value,
        "score_0_1": item.score,
        "score_0_100": _display_score(item.score),
        "reference_count": item.peer_count,
        # A percentile over N companies can only take N distinct values, so a score of 75.0 over
        # five references is far coarser than the two decimal places suggest.
        "percentile_granularity_0_100": (
            round(100 / (item.peer_count - 1), 2) if item.peer_count > 1 else None
        ),
        # Share of the dimension's component weight that was measurable. Two equal scores with
        # different coverage are not equally informed.
        "component_coverage_0_1": item.component_coverage,
        "component_scores_0_1": dict(item.component_scores),
        "note": item.note,
    }


def _display_score(value: float | None) -> float | None:
    return round(value * 100, 2) if value is not None else None


def _normalize(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    return value
