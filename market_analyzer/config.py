from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AnalyzerConfig:
    """Runtime configuration for one analysis request."""

    base_symbol: str
    peers: tuple[str, ...] = ()
    horizon_years: int = 5
    style: str = "balanced"
    report_date: str | None = None
    user_assumptions: dict[str, float] = field(default_factory=dict)

    @property
    def symbols(self) -> tuple[str, ...]:
        seen: list[str] = []
        for symbol in (self.base_symbol, *self.peers):
            normalized = symbol.strip().upper()
            if normalized and normalized not in seen:
                seen.append(normalized)
        return tuple(seen)
