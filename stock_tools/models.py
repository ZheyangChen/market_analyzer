from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Quote:
    symbol: str
    date: str
    time: str
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    volume: int | None
    alerts: list[str] = field(default_factory=list)

    def evaluate_thresholds(
        self, above: float | None = None, below: float | None = None
    ) -> None:
        self.alerts.clear()
        if self.close is None:
            self.alerts.append("no close price")
            return
        if above is not None and self.close >= above:
            self.alerts.append(f"close >= {above:g}")
        if below is not None and self.close <= below:
            self.alerts.append(f"close <= {below:g}")

