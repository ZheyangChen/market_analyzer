from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from market_analyzer.backtest.walkforward import WalkForwardPanel
from market_analyzer.reports.diagnostic_json import diagnostic_batch_to_dict

SCHEMA_VERSION = "market-analyzer.walk-forward-panel.v1"


def walk_forward_panel_to_json(panel: WalkForwardPanel) -> str:
    return json.dumps(walk_forward_panel_to_dict(panel), indent=2)


def walk_forward_panel_to_dict(panel: WalkForwardPanel) -> dict[str, Any]:
    model_versions = {
        batch.analysis.model_version for batch in panel.batches
    }
    model_version = next(iter(model_versions)) if len(model_versions) == 1 else "mixed"
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "experiment": {
            "as_of_dates": list(panel.as_of_dates),
            "horizon_days": panel.horizon_days,
            "benchmark_symbol": panel.benchmark_symbol,
            "model_policy": f"Frozen {model_version}; no tuning during this panel.",
            "outcome_window_policy": "Non-overlapping annual windows.",
            "leakage_boundary": (
                "Every point-in-time analysis was frozen before any forward outcome was fetched."
            ),
            "sample_warning": (
                "The fixed cohort was selected with hindsight and is used as an engineering "
                "diagnostic, not as a historically unbiased investable universe."
            ),
        },
        "summary": panel.summary,
        "periods": [diagnostic_batch_to_dict(batch) for batch in panel.batches],
    }
