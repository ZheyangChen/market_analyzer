from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ValuationEstimate:
    method: str
    fair_value: float | None
    low_value: float | None = None
    high_value: float | None = None
    confidence: str = "low"
    assumptions: dict[str, float | str] | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class ValuationRange:
    low: float | None
    base: float | None
    high: float | None
    methods: tuple[ValuationEstimate, ...] = ()
