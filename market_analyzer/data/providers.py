from __future__ import annotations

from typing import Protocol

from market_analyzer.models.company import CompanySnapshot


class ProviderError(RuntimeError):
    """Base class for data-provider failures.

    Lets callers distinguish an unreachable or unusable data source from a genuine bug in
    the analyzer, which must not be swallowed.
    """


class CompanyDataProvider(Protocol):
    """Boundary for market/fundamental data providers."""

    def get_company_snapshot(self, symbol: str) -> CompanySnapshot:
        """Return normalized company data for one symbol."""


class StaticDataProvider:
    """Small in-memory provider useful for tests, demos, and early development."""

    def __init__(self, snapshots: dict[str, CompanySnapshot]) -> None:
        self._snapshots = {symbol.upper(): snapshot for symbol, snapshot in snapshots.items()}

    def get_company_snapshot(self, symbol: str) -> CompanySnapshot:
        normalized = symbol.strip().upper()
        if normalized not in self._snapshots:
            raise KeyError(f"no static snapshot for {normalized}")
        return self._snapshots[normalized]
