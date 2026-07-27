from __future__ import annotations

import json
from dataclasses import asdict
from enum import Enum
from typing import Any

from market_analyzer.models.analysis import AnalysisReport


def report_to_json(report: AnalysisReport) -> str:
    return json.dumps(_normalize(asdict(report)), indent=2)


def _normalize(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    return value
