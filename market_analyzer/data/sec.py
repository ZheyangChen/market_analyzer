from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import replace
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError

from market_analyzer.data.cache import JsonCache
from market_analyzer.data.providers import ProviderError
from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod


class SecEdgarError(ProviderError):
    pass


class SecCompanyFactsProvider:
    """Fetch normalized fundamentals from SEC EDGAR companyfacts."""

    TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
    FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

    def __init__(
        self,
        user_agent: str | None = None,
        cache: JsonCache | None = None,
        timeout_seconds: int = 20,
    ) -> None:
        self.user_agent = user_agent or os.getenv(
            "SEC_USER_AGENT", "market-analyzer/0.1 contact@example.com"
        )
        self.cache = cache or JsonCache(Path(".cache/market_analyzer/sec"))
        self.timeout_seconds = timeout_seconds

    def get_company_snapshot(self, symbol: str) -> CompanySnapshot:
        normalized = _normalize_symbol(symbol)
        mapping = self._ticker_mapping()
        if normalized not in mapping:
            raise SecEdgarError(f"SEC ticker mapping has no entry for {normalized}")

        cik, title = mapping[normalized]
        facts = self._company_facts(cik)
        snapshot = parse_sec_company_facts(facts, symbol=normalized, fallback_name=title)
        return snapshot

    def _ticker_mapping(self) -> dict[str, tuple[str, str]]:
        cached = self.cache.read("company_tickers")
        if cached is None:
            cached = _open_json(self.TICKERS_URL, self.user_agent, self.timeout_seconds)
            self.cache.write("company_tickers", cached)

        mapping: dict[str, tuple[str, str]] = {}
        for item in cached.values():
            ticker = str(item.get("ticker", "")).upper()
            cik = str(item.get("cik_str", "")).zfill(10)
            title = str(item.get("title", ""))
            if ticker and cik:
                mapping[ticker] = (cik, title)
        return mapping

    def _company_facts(self, cik: str) -> dict[str, object]:
        cache_key = f"companyfacts_{cik}"
        cached = self.cache.read(cache_key)
        if cached is not None:
            return cached

        payload = _open_json(self.FACTS_URL.format(cik=cik), self.user_agent, self.timeout_seconds)
        self.cache.write(cache_key, payload)
        return payload


class PriceOverlayProvider:
    """Overlay quote/price fields from one provider onto fundamentals from another."""

    def __init__(self, fundamentals_provider: object, price_provider: object) -> None:
        self.fundamentals_provider = fundamentals_provider
        self.price_provider = price_provider

    def get_company_snapshot(self, symbol: str) -> CompanySnapshot:
        fundamentals = self.fundamentals_provider.get_company_snapshot(symbol)
        try:
            price = self.price_provider.get_company_snapshot(symbol)
        except ProviderError as exc:
            return replace(
                fundamentals,
                source_notes=(
                    *fundamentals.source_notes,
                    f"Price overlay unavailable for {symbol.upper()}: {exc}",
                ),
            )

        # Market-derived fields belong to the price provider; fundamentals only fill gaps.
        market_price = _prefer(price.market_price, fundamentals.market_price)
        market_cap = _prefer(price.market_cap, fundamentals.market_cap)
        latest_annual = fundamentals.financials.latest_annual() if fundamentals.financials else None
        shares = latest_annual.shares_outstanding if latest_annual is not None else None

        derived_notes: list[str] = []
        if market_cap is None and market_price is not None and shares is not None:
            market_cap = market_price * shares
            derived_notes.append(
                "Market cap derived from price multiplied by last reported share count."
            )

        trailing_pe = _prefer(price.trailing_pe, fundamentals.trailing_pe)
        price_to_sales = _prefer(price.price_to_sales, fundamentals.price_to_sales)
        price_to_book = _prefer(price.price_to_book, fundamentals.price_to_book)
        if latest_annual is not None:
            if trailing_pe is None and market_price is not None and latest_annual.diluted_eps:
                trailing_pe = market_price / latest_annual.diluted_eps
                derived_notes.append(
                    "Trailing P/E derived from last fiscal-year diluted EPS, not trailing "
                    "twelve months; it will lag a company whose earnings are changing."
                )
            if price_to_sales is None and market_cap is not None and latest_annual.revenue:
                price_to_sales = market_cap / latest_annual.revenue
                derived_notes.append("Price/sales derived from last fiscal-year revenue.")
            if price_to_book is None and market_cap is not None and latest_annual.shareholders_equity:
                price_to_book = market_cap / latest_annual.shareholders_equity
                derived_notes.append("Price/book derived from last fiscal-year equity.")

        return replace(
            fundamentals,
            profile=replace(
                fundamentals.profile,
                currency=price.profile.currency or fundamentals.profile.currency,
                exchange=price.profile.exchange or fundamentals.profile.exchange,
            ),
            market_price=market_price,
            market_cap=market_cap,
            enterprise_value=_prefer(price.enterprise_value, fundamentals.enterprise_value),
            trailing_pe=trailing_pe,
            forward_pe=_prefer(price.forward_pe, fundamentals.forward_pe),
            price_to_sales=price_to_sales,
            price_to_book=price_to_book,
            ev_to_ebitda=_prefer(price.ev_to_ebitda, fundamentals.ev_to_ebitda),
            peg_ratio=_prefer(price.peg_ratio, fundamentals.peg_ratio),
            dividend_yield=_prefer(price.dividend_yield, fundamentals.dividend_yield),
            source_notes=(*fundamentals.source_notes, *price.source_notes, *derived_notes),
        )


def _prefer(primary: float | None, fallback: float | None) -> float | None:
    """Return `primary` unless it is missing. Explicit, so a legitimate 0.0 is not dropped."""
    return primary if primary is not None else fallback


def parse_sec_company_facts(
    payload: dict[str, object], symbol: str, fallback_name: str = ""
) -> CompanySnapshot:
    facts = payload.get("facts", {})
    if not isinstance(facts, dict):
        raise SecEdgarError("SEC companyfacts payload has no facts object")

    annual_years = _annual_years(facts)
    annual = tuple(_build_period(facts, fiscal_year=year, fp="FY") for year in annual_years[:5])
    quarterly = tuple(_build_period(facts, fiscal_year=year, fp=fp) for year, fp in _quarter_keys(facts)[:8])

    notes = ["SEC EDGAR companyfacts API."]
    if quarterly:
        notes.append(
            "Quarterly cash-flow figures are derived by differencing consecutive year-to-date "
            "filings, because SEC 10-Q cash-flow statements are cumulative rather than discrete."
        )

    return CompanySnapshot(
        profile=CompanyProfile(
            symbol=symbol.upper(),
            name=str(payload.get("entityName") or fallback_name),
            currency="USD",
        ),
        financials=FinancialStatement(annual=annual, quarterly=quarterly),
        source_notes=tuple(notes),
    )


def _build_period(facts: dict[str, object], fiscal_year: int, fp: str) -> FinancialStatementPeriod:
    # Flow concepts cover a period and may need deriving from year-to-date figures.
    revenue = _flow_value(facts, REVENUE_TAGS, "USD", fiscal_year, fp)
    gross_profit = _flow_value(facts, GROSS_PROFIT_TAGS, "USD", fiscal_year, fp)
    operating_income = _flow_value(facts, OPERATING_INCOME_TAGS, "USD", fiscal_year, fp)
    net_income = _flow_value(facts, NET_INCOME_TAGS, "USD", fiscal_year, fp)
    diluted_eps = _flow_value(facts, DILUTED_EPS_TAGS, "USD/shares", fiscal_year, fp)
    operating_cash_flow = _flow_value(facts, OPERATING_CASH_FLOW_TAGS, "USD", fiscal_year, fp)
    capex = _flow_value(facts, CAPEX_TAGS, "USD", fiscal_year, fp)
    # Balance-sheet concepts are point-in-time and never derived.
    cash = _fact_value(facts, CASH_TAGS, "USD", fiscal_year, fp)
    shareholders_equity = _fact_value(facts, EQUITY_TAGS, "USD", fiscal_year, fp)
    shares = _fact_value(facts, SHARES_TAGS, "shares", fiscal_year, fp, taxonomy="dei")

    total_debt = _total_debt(facts, fiscal_year, fp)
    free_cash_flow = None
    if operating_cash_flow is not None and capex is not None:
        free_cash_flow = operating_cash_flow - abs(capex)

    return FinancialStatementPeriod(
        period=f"{fiscal_year} {fp}",
        fiscal_year=fiscal_year,
        revenue=revenue,
        gross_profit=gross_profit,
        operating_income=operating_income,
        net_income=net_income,
        diluted_eps=diluted_eps,
        free_cash_flow=free_cash_flow,
        cash=cash,
        total_debt=total_debt,
        shareholders_equity=shareholders_equity,
        shares_outstanding=shares,
    )


def _annual_years(facts: dict[str, object]) -> tuple[int, ...]:
    years: set[int] = set()
    for fact in _facts_for_tags(facts, REVENUE_TAGS, "USD"):
        if fact.get("fp") == "FY" and fact.get("form") in {"10-K", "10-K/A"}:
            year = _as_int(fact.get("fy"))
            if year is not None:
                years.add(year)
    return tuple(sorted(years, reverse=True))


def _quarter_keys(facts: dict[str, object]) -> tuple[tuple[int, str], ...]:
    keys: set[tuple[int, str]] = set()
    for fact in _facts_for_tags(facts, REVENUE_TAGS, "USD"):
        fp = str(fact.get("fp") or "")
        if fp in {"Q1", "Q2", "Q3", "Q4"} and fact.get("form") in {"10-Q", "10-Q/A"}:
            year = _as_int(fact.get("fy"))
            if year is not None:
                keys.add((year, fp))
    return tuple(sorted(keys, key=lambda item: (item[0], item[1]), reverse=True))


def _flow_value(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    fiscal_year: int,
    fp: str,
    taxonomy: str = "us-gaap",
) -> float | None:
    """Value for a flow concept covering exactly `fp`.

    Income-statement concepts are filed as discrete period facts and are returned directly.
    Cash-flow concepts are only ever filed cumulatively in a 10-Q — US GAAP requires a
    year-to-date cash-flow statement, not a discrete quarterly one — so there is no 3-month
    fact to select. Recover the quarter by differencing consecutive year-to-date figures.
    """
    discrete = _fact_value(facts, tags, unit, fiscal_year, fp, taxonomy=taxonomy)
    if discrete is not None:
        return discrete

    prior_fp = PRIOR_QUARTER.get(fp)
    if prior_fp is None:
        return None
    current_ytd = _ytd_value(facts, tags, unit, fiscal_year, fp, taxonomy)
    prior_ytd = _ytd_value(facts, tags, unit, fiscal_year, prior_fp, taxonomy)
    if current_ytd is None or prior_ytd is None:
        return None
    return current_ytd - prior_ytd


def _ytd_value(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    fiscal_year: int,
    fp: str,
    taxonomy: str = "us-gaap",
) -> float | None:
    window = QUARTER_YTD_DURATION_DAYS.get(fp)
    if window is None:
        return None
    return _fact_value(
        facts, tags, unit, fiscal_year, fp, taxonomy=taxonomy, duration_days=window
    )


def _fact_value(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    fiscal_year: int,
    fp: str,
    taxonomy: str = "us-gaap",
    duration_days: tuple[int, int] | None = None,
) -> float | None:
    window = duration_days or (FY_DURATION_DAYS if fp == "FY" else QUARTER_DURATION_DAYS)
    for tag in tags:
        candidates = []
        for fact in _facts_for_tag(facts, taxonomy, tag, unit):
            if _as_int(fact.get("fy")) != fiscal_year:
                continue
            if fact.get("fp") != fp:
                continue
            if fp == "FY" and fact.get("form") not in {"10-K", "10-K/A"}:
                continue
            if fp != "FY" and fact.get("form") not in {"10-Q", "10-Q/A", "10-K", "10-K/A"}:
                continue
            if not _duration_matches(fact, window):
                continue
            value = _as_float(fact.get("val"))
            if value is not None:
                candidates.append((str(fact.get("end") or ""), str(fact.get("filed") or ""), value))
        if candidates:
            # Latest period end wins, then the most recent filing. Never rank by `val`:
            # that silently prefers the largest number, which picks cumulative over discrete.
            candidates.sort(key=lambda candidate: candidate[:2], reverse=True)
            return candidates[0][2]
    return None


def _duration_matches(fact: dict[str, object], window: tuple[int, int]) -> bool:
    """Reject facts whose period length falls outside `window`.

    A 10-Q reports both the discrete quarter and the cumulative year-to-date figure with
    identical fy/fp/end/filed, so period length is the only way to tell them apart.
    Instantaneous facts (balance-sheet items, which carry no `start`) always match.
    """
    days = _fact_duration_days(fact)
    if days is None:
        return True
    low, high = window
    return low <= days <= high


def _fact_duration_days(fact: dict[str, object]) -> int | None:
    start, end = fact.get("start"), fact.get("end")
    if not start or not end:
        return None
    try:
        return (date.fromisoformat(str(end)) - date.fromisoformat(str(start))).days
    except ValueError:
        return None


def _facts_for_tags(
    facts: dict[str, object], tags: tuple[str, ...], unit: str, taxonomy: str = "us-gaap"
) -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for tag in tags:
        result.extend(_facts_for_tag(facts, taxonomy, tag, unit))
    return result


def _facts_for_tag(
    facts: dict[str, object], taxonomy: str, tag: str, unit: str
) -> list[dict[str, object]]:
    taxonomy_facts = facts.get(taxonomy, {})
    if not isinstance(taxonomy_facts, dict):
        return []
    concept = taxonomy_facts.get(tag, {})
    if not isinstance(concept, dict):
        return []
    units = concept.get("units", {})
    if not isinstance(units, dict):
        return []
    values = units.get(unit, [])
    if not isinstance(values, list):
        return []
    return [value for value in values if isinstance(value, dict)]


def _total_debt(facts: dict[str, object], fiscal_year: int, fp: str) -> float | None:
    current = _sum_fact_values(facts, CURRENT_DEBT_TAGS, "USD", fiscal_year, fp)
    noncurrent = _fact_value(facts, NONCURRENT_DEBT_TAGS, "USD", fiscal_year, fp) or 0
    if current or noncurrent:
        return current + noncurrent
    total = _fact_value(facts, TOTAL_DEBT_TAGS, "USD", fiscal_year, fp)
    if total is not None:
        return total
    return None


def _sum_fact_values(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    fiscal_year: int,
    fp: str,
    taxonomy: str = "us-gaap",
) -> float:
    total = 0.0
    for tag in tags:
        value = _fact_value(facts, (tag,), unit, fiscal_year, fp, taxonomy=taxonomy)
        if value is not None:
            total += value
    return total


def _open_json(url: str, user_agent: str, timeout_seconds: int) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": user_agent,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace").strip()
        detail = f"HTTP {exc.code}"
        if body:
            detail = f"{detail}: {body[:200]}"
        raise SecEdgarError(f"could not fetch SEC data: {detail}") from exc
    except URLError as exc:
        raise SecEdgarError(f"could not fetch SEC data: {exc.reason}") from exc
    except OSError as exc:
        raise SecEdgarError(f"could not fetch SEC data: {exc}") from exc


def _normalize_symbol(symbol: str) -> str:
    normalized = symbol.strip().upper()
    if not normalized:
        raise SecEdgarError("empty symbol provided")
    return normalized


def _as_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_int(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# Accepted period lengths in days. Fiscal years run 52-53 weeks (up to 371 days), and
# 13-14 week quarters run 91-98 days; the bounds stay loose enough for both conventions
# while still excluding a cumulative half-year (~181) or nine-month (~273) figure.
FY_DURATION_DAYS = (320, 400)
QUARTER_DURATION_DAYS = (60, 120)

# Cumulative year-to-date windows, used to recover a discrete quarter by differencing when
# only cumulative facts were filed. Q1 year-to-date is already the discrete quarter.
QUARTER_YTD_DURATION_DAYS = {
    "Q1": (60, 120),
    "Q2": (150, 215),
    "Q3": (240, 305),
    "Q4": FY_DURATION_DAYS,
}
PRIOR_QUARTER = {"Q2": "Q1", "Q3": "Q2", "Q4": "Q3"}

REVENUE_TAGS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
)
GROSS_PROFIT_TAGS = ("GrossProfit",)
OPERATING_INCOME_TAGS = ("OperatingIncomeLoss",)
NET_INCOME_TAGS = ("NetIncomeLoss", "ProfitLoss")
DILUTED_EPS_TAGS = ("EarningsPerShareDiluted",)
OPERATING_CASH_FLOW_TAGS = (
    "NetCashProvidedByUsedInOperatingActivities",
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
)
CAPEX_TAGS = (
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
)
CASH_TAGS = (
    "CashAndCashEquivalentsAtCarryingValue",
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
)
TOTAL_DEBT_TAGS = (
    "LongTermDebtAndFinanceLeaseObligations",
    "LongTermDebt",
)
CURRENT_DEBT_TAGS = (
    "LongTermDebtAndFinanceLeaseObligationsCurrent",
    "LongTermDebtCurrent",
    "ShortTermBorrowings",
    "CommercialPaper",
    "OtherShortTermBorrowings",
)
NONCURRENT_DEBT_TAGS = (
    "LongTermDebtAndFinanceLeaseObligationsNoncurrent",
    "LongTermDebtNoncurrent",
)
EQUITY_TAGS = (
    "StockholdersEquity",
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
)
SHARES_TAGS = ("EntityCommonStockSharesOutstanding",)
