from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PricePoint:
    date: str
    close: float
    volume: int | None = None


@dataclass(frozen=True)
class PriceSeries:
    symbol: str
    points: tuple[PricePoint, ...] = ()

    def latest_close(self) -> float | None:
        return self.points[-1].close if self.points else None
