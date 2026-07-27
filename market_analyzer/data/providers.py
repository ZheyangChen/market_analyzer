from __future__ import annotations

from dataclasses import replace
from typing import Protocol

from market_analyzer.models.company import CompanySnapshot


class ProviderError(RuntimeError):
    """Base class for data-provider failures.

    Lets callers distinguish an unreachable or unusable data source from a genuine bug in
    the analyzer, which must not be swallowed.
    """


class CompanyDataProvider(Protocol):
    """Boundary for market/fundamental data providers.

    `as_of` is an ISO date (`YYYY-MM-DD`) requesting a point-in-time view: only data that was
    publicly available on that date. Backtesting depends on it, because look-ahead bias fails
    silently and flatteringly. A provider that cannot honour it must say so in `source_notes`
    rather than quietly returning current data.
    """

    def get_company_snapshot(self, symbol: str, as_of: str | None = None) -> CompanySnapshot:
        """Return normalized company data for one symbol, as known on `as_of`."""


class StaticDataProvider:
    """Small in-memory provider useful for tests, demos, and early development."""

    def __init__(self, snapshots: dict[str, CompanySnapshot]) -> None:
        self._snapshots = {symbol.upper(): snapshot for symbol, snapshot in snapshots.items()}

    def get_company_snapshot(self, symbol: str, as_of: str | None = None) -> CompanySnapshot:
        normalized = symbol.strip().upper()
        if normalized not in self._snapshots:
            raise ProviderError(f"no static snapshot for {normalized}")
        snapshot = self._snapshots[normalized]
        if as_of is None:
            return snapshot
        return replace(
            snapshot,
            source_notes=(
                *snapshot.source_notes,
                f"Static demo data is not point-in-time; the {as_of} request was ignored.",
            ),
        )
