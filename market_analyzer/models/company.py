from __future__ import annotations

from dataclasses import dataclass, field

from market_analyzer.models.financials import FinancialStatement
from market_analyzer.models.market import PriceSeries


@dataclass(frozen=True)
class CompanyProfile:
    symbol: str
    name: str = ""
    sector: str = ""
    industry: str = ""
    description: str = ""
    currency: str = "USD"
    exchange: str = ""


@dataclass(frozen=True)
class CompanySnapshot:
    profile: CompanyProfile
    market_price: float | None = None
    market_price_basis: str = ""
    market_cap: float | None = None
    enterprise_value: float | None = None
    trailing_pe: float | None = None
    forward_pe: float | None = None
    price_to_sales: float | None = None
    price_to_book: float | None = None
    ev_to_ebitda: float | None = None
    peg_ratio: float | None = None
    dividend_yield: float | None = None
    financials: FinancialStatement | None = None
    prices: PriceSeries | None = None
    source_notes: tuple[str, ...] = ()
    # Exact historical date this snapshot can prove it represents. `None` means either a current
    # snapshot or a provider that could not honour a historical request.
    point_in_time_as_of: str | None = None

    @property
    def symbol(self) -> str:
        return self.profile.symbol


@dataclass(frozen=True)
class PeerGroup:
    base_symbol: str
    companies: tuple[CompanySnapshot, ...] = field(default_factory=tuple)

    def base_company(self) -> CompanySnapshot | None:
        for company in self.companies:
            if company.symbol == self.base_symbol:
                return company
        return None

    def peers(self) -> tuple[CompanySnapshot, ...]:
        return tuple(company for company in self.companies if company.symbol != self.base_symbol)
