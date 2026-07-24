from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FinancialStatementPeriod:
    period: str
    fiscal_year: int | None = None
    revenue: float | None = None
    gross_profit: float | None = None
    operating_income: float | None = None
    net_income: float | None = None
    diluted_eps: float | None = None
    free_cash_flow: float | None = None
    cash: float | None = None
    total_debt: float | None = None
    shareholders_equity: float | None = None
    shares_outstanding: float | None = None


@dataclass(frozen=True)
class FinancialStatement:
    annual: tuple[FinancialStatementPeriod, ...] = ()
    quarterly: tuple[FinancialStatementPeriod, ...] = ()

    def latest_annual(self) -> FinancialStatementPeriod | None:
        return self.annual[0] if self.annual else None
