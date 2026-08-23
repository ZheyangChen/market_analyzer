from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError

from market_analyzer.data.cache import JsonCache
from market_analyzer.data.providers import ProviderError
from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod


class SecEdgarError(ProviderError):
    pass


# SEC's `company_tickers.json` lists only *current* registrants, so every company that was
# delisted, acquired, or taken private silently disappears from it. A research universe built
# from that file therefore cannot contain failures — survivorship bias baked into the data
# source, which would flatter any strategy tested on it.
#
# `companyfacts` still serves those companies by CIK, so the fix is to keep the CIK directly.
# Only add entries whose CIK has actually been verified against the API.
DELISTED_CIKS: dict[str, str] = {
    "WBA": "0001618921",  # Walgreens Boots Alliance — taken private; verified 2026-07-26
}


class SecCompanyFactsProvider:
    """Fetch normalized fundamentals from SEC EDGAR companyfacts."""

    TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
    FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

    def __init__(
        self,
        user_agent: str | None = None,
        cache: JsonCache | None = None,
        timeout_seconds: int = 20,
        cik_overrides: dict[str, str] | None = None,
    ) -> None:
        self.user_agent = user_agent or os.getenv(
            "SEC_USER_AGENT", "market-analyzer/0.1 contact@example.com"
        )
        self.cache = cache or JsonCache(Path(".cache/market_analyzer/sec"))
        self.timeout_seconds = timeout_seconds
        self.cik_overrides = {
            symbol.upper(): cik for symbol, cik in (cik_overrides or DELISTED_CIKS).items()
        }

    def get_company_snapshot(self, symbol: str, as_of: str | None = None) -> CompanySnapshot:
        normalized = _normalize_symbol(symbol)
        mapping = self._ticker_mapping()
        if normalized in mapping:
            cik, title = mapping[normalized]
        elif normalized in self.cik_overrides:
            cik, title = self.cik_overrides[normalized].zfill(10), normalized
        else:
            raise SecEdgarError(
                f"SEC ticker mapping has no entry for {normalized}. If this company was "
                "delisted, acquired, or taken private it will be absent from the live mapping; "
                "add its CIK to DELISTED_CIKS so it can still be studied."
            )
        facts = self._company_facts(cik)
        return parse_sec_company_facts(
            facts, symbol=normalized, fallback_name=title, as_of=as_of
        )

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

    def get_company_snapshot(self, symbol: str, as_of: str | None = None) -> CompanySnapshot:
        fundamentals = self.fundamentals_provider.get_company_snapshot(symbol, as_of=as_of)
        try:
            price = self.price_provider.get_company_snapshot(symbol, as_of=as_of)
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
        can_derive_from_price = as_of is None
        if (
            can_derive_from_price
            and market_cap is None
            and market_price is not None
            and shares is not None
        ):
            market_cap = market_price * shares
            derived_notes.append(
                "Market cap derived from price multiplied by last reported share count."
            )

        trailing_pe = _prefer(price.trailing_pe, fundamentals.trailing_pe)
        price_to_sales = _prefer(price.price_to_sales, fundamentals.price_to_sales)
        price_to_book = _prefer(price.price_to_book, fundamentals.price_to_book)
        if can_derive_from_price and latest_annual is not None:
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
        elif as_of is not None and market_price is not None:
            derived_notes.append(
                "Historical market cap and valuation multiples were not derived: Yahoo historical "
                "prices are split-adjusted, while point-in-time SEC shares and per-share facts may "
                "use the pre-split basis."
            )

        return replace(
            fundamentals,
            profile=replace(
                fundamentals.profile,
                currency=price.profile.currency or fundamentals.profile.currency,
                exchange=price.profile.exchange or fundamentals.profile.exchange,
            ),
            market_price=market_price,
            market_price_basis=price.market_price_basis,
            market_cap=market_cap,
            enterprise_value=_prefer(price.enterprise_value, fundamentals.enterprise_value),
            trailing_pe=trailing_pe,
            forward_pe=_prefer(price.forward_pe, fundamentals.forward_pe),
            price_to_sales=price_to_sales,
            price_to_book=price_to_book,
            ev_to_ebitda=_prefer(price.ev_to_ebitda, fundamentals.ev_to_ebitda),
            peg_ratio=_prefer(price.peg_ratio, fundamentals.peg_ratio),
            dividend_yield=_prefer(price.dividend_yield, fundamentals.dividend_yield),
            prices=price.prices,
            point_in_time_as_of=(
                as_of
                if as_of is not None
                and fundamentals.point_in_time_as_of == as_of
                and price.point_in_time_as_of == as_of
                else None
            ),
            source_notes=(*fundamentals.source_notes, *price.source_notes, *derived_notes),
        )


def _facts_filed_by(facts: dict[str, object], as_of: str) -> dict[str, object]:
    """Drop every fact filed after `as_of`, preserving the payload shape.

    Essential for honest backtesting. `companyfacts` returns every version of every fact ever
    filed, so without this a 2026 restatement silently leaks into a 2022 evaluation and makes
    the strategy look prescient. ISO dates compare correctly as strings.
    """
    filtered: dict[str, object] = {}
    for taxonomy, concepts in facts.items():
        if not isinstance(concepts, dict):
            continue
        filtered_concepts: dict[str, object] = {}
        for tag, concept in concepts.items():
            if not isinstance(concept, dict):
                continue
            units = concept.get("units")
            if not isinstance(units, dict):
                continue
            filtered_units: dict[str, object] = {}
            for unit, values in units.items():
                if not isinstance(values, list):
                    continue
                kept = [
                    value
                    for value in values
                    if isinstance(value, dict)
                    # A fact with no filing date cannot be proven to predate `as_of`.
                    and str(value.get("filed") or "") <= as_of
                    and value.get("filed")
                ]
                if kept:
                    filtered_units[unit] = kept
            if filtered_units:
                filtered_concepts[tag] = {**concept, "units": filtered_units}
        if filtered_concepts:
            filtered[taxonomy] = filtered_concepts
    return filtered


def _prefer(primary: float | None, fallback: float | None) -> float | None:
    """Return `primary` unless it is missing. Explicit, so a legitimate 0.0 is not dropped."""
    return primary if primary is not None else fallback


def parse_sec_company_facts(
    payload: dict[str, object],
    symbol: str,
    fallback_name: str = "",
    as_of: str | None = None,
) -> CompanySnapshot:
    facts = payload.get("facts", {})
    if not isinstance(facts, dict):
        raise SecEdgarError("SEC companyfacts payload has no facts object")

    if as_of is not None:
        facts = _facts_filed_by(facts, as_of)

    annual_periods, quarterly_periods = discover_periods(facts)
    annual = tuple(_build_period(facts, period) for period in annual_periods[:5])
    quarterly = tuple(
        _build_period(facts, period, quarters=quarterly_periods) for period in quarterly_periods[:8]
    )

    notes = ["SEC EDGAR companyfacts API."]
    if as_of is not None:
        notes.append(f"Point-in-time view: only facts filed on or before {as_of} were used.")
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
        point_in_time_as_of=as_of,
    )


@dataclass(frozen=True)
class ReportingPeriod:
    """One economic reporting period, identified by the dates it actually covers.

    Deliberately **not** identified by SEC's `fy`/`fp`. Those describe the *filing* a fact
    appeared in, not the period the fact measures, so two line items covering the same quarter
    can carry different `fy` values — for example when a filer changes tags and only the newer
    tag's copy of an older period survives. Keying on `fy` therefore drops line items silently
    and inconsistently *between line items of the same period*.
    """

    start: str
    end: str
    fiscal_year: int
    fp: str

    @property
    def label(self) -> str:
        return f"{self.fiscal_year} {self.fp}"


def discover_periods(
    facts: dict[str, object],
) -> tuple[tuple[ReportingPeriod, ...], tuple[ReportingPeriod, ...]]:
    """Find the annual and quarterly periods a filer actually reported.

    Periods are discovered from revenue facts, then every other line item is looked up by those
    exact dates. Revenue is the anchor because essentially every filer tags it.
    """
    spans: dict[tuple[str, str], _SpanInfo] = {}
    for fact in _facts_for_tags(facts, REVENUE_TAGS, "USD"):
        start, end = fact.get("start"), fact.get("end")
        if not start or not end:
            continue
        key = (str(start), str(end))
        info = spans.setdefault(key, _SpanInfo())
        info.forms.add(str(fact.get("form") or ""))
        # Keep the label from the earliest filing that reported this span. In that filing the
        # `fy`/`fp` metadata does describe this period; in later filings carrying it as a
        # comparative, the same fields describe the newer filing instead.
        filed = str(fact.get("filed") or "")
        if info.filed is None or filed < info.filed:
            info.filed = filed
            info.fiscal_year = _as_int(fact.get("fy"))
            info.fp = str(fact.get("fp") or "") or None

    annual_spans: list[tuple[str, str]] = []
    quarter_spans: list[tuple[str, str]] = []
    for span, info in spans.items():
        days = _days_between(span[0], span[1])
        if days is None:
            continue
        if _within(days, FY_DURATION_DAYS) and any(f.startswith("10-K") for f in info.forms):
            annual_spans.append(span)
        elif _within(days, QUARTER_DURATION_DAYS):
            quarter_spans.append(span)

    annual_spans.sort(key=lambda span: span[1], reverse=True)
    quarter_spans.sort(key=lambda span: span[1], reverse=True)

    annual = tuple(
        ReportingPeriod(
            start=start,
            end=end,
            fiscal_year=spans[(start, end)].fiscal_year or _fiscal_year_of(end),
            fp="FY",
        )
        for start, end in annual_spans
    )
    fiscal_end = annual_spans[0][1] if annual_spans else None
    quarterly = tuple(
        _label_quarter(start, end, fiscal_end, spans[(start, end)]) for start, end in quarter_spans
    )
    return annual, quarterly


@dataclass
class _SpanInfo:
    """Filing metadata observed for one reporting span, used only for labelling."""

    forms: set[str] = field(default_factory=set)
    filed: str | None = None
    fiscal_year: int | None = None
    fp: str | None = None


def _fiscal_year_of(end: str) -> int:
    """Fiscal-year label for a period end.

    Filers name the fiscal year after the calendar year its *end* falls in, including those
    with January year-ends (a year ending 2022-01-30 is fiscal 2022).
    """
    return int(end[:4])


def _label_quarter(
    start: str, end: str, fiscal_end: str | None, info: _SpanInfo
) -> ReportingPeriod:
    """Assign a fiscal year and quarter index to a quarterly span.

    Prefers the filer's own naming from the earliest filing that reported the span, since that
    matches how the company refers to the quarter. Falls back to deriving it from the fiscal
    calendar when the metadata is absent.
    """
    if info.fiscal_year is not None and info.fp in {"Q1", "Q2", "Q3", "Q4"}:
        return ReportingPeriod(start=start, end=end, fiscal_year=info.fiscal_year, fp=info.fp)

    if fiscal_end is None:
        # Nothing to anchor on: fall back to calendar quarters.
        month = int(end[5:7])
        return ReportingPeriod(
            start=start, end=end, fiscal_year=int(end[:4]), fp=f"Q{(month - 1) // 3 + 1}"
        )

    quarter_end = date.fromisoformat(end)
    month, day = int(fiscal_end[5:7]), int(fiscal_end[8:10])
    # The fiscal year a quarter belongs to is the one whose year-end first falls on or after it.
    fiscal_year = quarter_end.year
    year_end = _safe_date(fiscal_year, month, day)
    if year_end < quarter_end:
        fiscal_year += 1
        year_end = _safe_date(fiscal_year, month, day)

    quarters_remaining = round((year_end - quarter_end).days / 91.3)
    index = min(4, max(1, 4 - quarters_remaining))
    return ReportingPeriod(start=start, end=end, fiscal_year=fiscal_year, fp=f"Q{index}")


def _safe_date(year: int, month: int, day: int) -> date:
    # Fiscal calendars drift by a few days across 52/53-week years, so clamp invalid days.
    while day > 28:
        try:
            return date(year, month, day)
        except ValueError:
            day -= 1
    return date(year, month, day)


def _build_period(
    facts: dict[str, object],
    period: ReportingPeriod,
    quarters: tuple[ReportingPeriod, ...] = (),
) -> FinancialStatementPeriod:
    # Flow concepts cover a span of dates and may need deriving from year-to-date figures.
    revenue = _flow_value(facts, REVENUE_TAGS, "USD", period, quarters)
    operating_income = _flow_value(facts, OPERATING_INCOME_TAGS, "USD", period, quarters)
    net_income = _flow_value(facts, NET_INCOME_TAGS, "USD", period, quarters)
    diluted_eps = _flow_value(facts, DILUTED_EPS_TAGS, "USD/shares", period, quarters)
    operating_cash_flow = _flow_value(facts, OPERATING_CASH_FLOW_TAGS, "USD", period, quarters)
    capex = _flow_value(facts, CAPEX_TAGS, "USD", period, quarters)

    # Many filers never tag GrossProfit; they tag revenue and a cost line and leave gross profit
    # to be derived. Without this, gross margin is missing for most of the market.
    gross_profit = _flow_value(facts, GROSS_PROFIT_TAGS, "USD", period, quarters)
    if gross_profit is None:
        cost_of_revenue = _flow_value(facts, COST_OF_REVENUE_TAGS, "USD", period, quarters)
        if revenue is not None and cost_of_revenue is not None:
            gross_profit = revenue - cost_of_revenue

    # Balance-sheet concepts are instantaneous and never derived.
    cash = _instant_value(facts, CASH_TAGS, "USD", period.end)
    shareholders_equity = _instant_value(facts, EQUITY_TAGS, "USD", period.end)
    # Share counts are tagged with the filing's cover date rather than the period end, so the
    # nearest observation is the right choice instead of an exact date match.
    shares = _nearest_instant_value(
        facts, SHARES_TAGS, "shares", period.end, taxonomy="dei", max_offset_days=150
    )

    total_debt = _total_debt(facts, period.end)
    free_cash_flow = None
    if operating_cash_flow is not None and capex is not None:
        free_cash_flow = operating_cash_flow - abs(capex)

    return FinancialStatementPeriod(
        period=period.label,
        fiscal_year=period.fiscal_year,
        start_date=period.start,
        end_date=period.end,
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


def _flow_value(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    period: ReportingPeriod,
    quarters: tuple[ReportingPeriod, ...] = (),
    taxonomy: str = "us-gaap",
) -> float | None:
    """Value for a flow concept covering exactly `period`.

    Income-statement concepts are filed as discrete period facts and are returned directly.
    Cash-flow concepts are only ever filed cumulatively in a 10-Q — US GAAP requires a
    year-to-date cash-flow statement, not a discrete quarterly one — so there is no 3-month
    fact to select. Recover the quarter by differencing consecutive year-to-date figures.
    """
    discrete = _span_value(facts, tags, unit, period.start, period.end, taxonomy)
    if discrete is not None:
        return discrete
    if period.fp == "FY":
        return None

    fiscal_start = _fiscal_year_start(period, quarters)
    prior_end = _prior_quarter_end(period, quarters)
    if fiscal_start is None or prior_end is None:
        return None
    current_ytd = _span_value(facts, tags, unit, fiscal_start, period.end, taxonomy)
    prior_ytd = _span_value(facts, tags, unit, fiscal_start, prior_end, taxonomy)
    if current_ytd is None or prior_ytd is None:
        return None
    return current_ytd - prior_ytd


def _fiscal_year_start(
    period: ReportingPeriod, quarters: tuple[ReportingPeriod, ...]
) -> str | None:
    """Start date of the fiscal year containing `period`, taken from its first quarter."""
    if period.fp == "Q1":
        return period.start
    first = [
        candidate
        for candidate in quarters
        if candidate.fiscal_year == period.fiscal_year and candidate.fp == "Q1"
    ]
    return first[0].start if first else None


def _prior_quarter_end(
    period: ReportingPeriod, quarters: tuple[ReportingPeriod, ...]
) -> str | None:
    index = int(period.fp[1:])
    prior = [
        candidate
        for candidate in quarters
        if candidate.fiscal_year == period.fiscal_year and candidate.fp == f"Q{index - 1}"
    ]
    return prior[0].end if prior else None


def _span_value(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    start: str,
    end: str,
    taxonomy: str = "us-gaap",
) -> float | None:
    """Select a duration fact covering exactly [start, end], preferring the newest filing.

    Tags are tried in priority order. Period ends must match exactly; starts are allowed a few
    days of slack because 52/53-week fiscal calendars shift period boundaries slightly.
    """
    for tag in tags:
        best: tuple[str, float] | None = None
        for fact in _facts_for_tag(facts, taxonomy, tag, unit):
            if str(fact.get("end") or "") != end:
                continue
            fact_start = str(fact.get("start") or "")
            if not fact_start:
                continue
            offset = _days_between(fact_start, start)
            if offset is None or abs(offset) > PERIOD_START_TOLERANCE_DAYS:
                continue
            value = _as_float(fact.get("val"))
            if value is None:
                continue
            filed = str(fact.get("filed") or "")
            if best is None or filed > best[0]:
                best = (filed, value)
        if best is not None:
            return best[1]
    return None


def _instant_value(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    end: str,
    taxonomy: str = "us-gaap",
) -> float | None:
    """Select a point-in-time fact dated exactly `end`, preferring the newest filing."""
    for tag in tags:
        best: tuple[str, float] | None = None
        for fact in _facts_for_tag(facts, taxonomy, tag, unit):
            if fact.get("start") or str(fact.get("end") or "") != end:
                continue
            value = _as_float(fact.get("val"))
            if value is None:
                continue
            filed = str(fact.get("filed") or "")
            if best is None or filed > best[0]:
                best = (filed, value)
        if best is not None:
            return best[1]
    return None


def _nearest_instant_value(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    end: str,
    taxonomy: str = "us-gaap",
    max_offset_days: int = 150,
) -> float | None:
    """Select the point-in-time fact closest to `end`, for concepts dated off the period end."""
    for tag in tags:
        best: tuple[int, str, float] | None = None
        for fact in _facts_for_tag(facts, taxonomy, tag, unit):
            fact_end = str(fact.get("end") or "")
            if not fact_end:
                continue
            offset = _days_between(fact_end, end)
            if offset is None or abs(offset) > max_offset_days:
                continue
            value = _as_float(fact.get("val"))
            if value is None:
                continue
            candidate = (abs(offset), str(fact.get("filed") or ""), value)
            if best is None or candidate[0] < best[0] or (
                candidate[0] == best[0] and candidate[1] > best[1]
            ):
                best = candidate
        if best is not None:
            return best[2]
    return None


def _days_between(start: str, end: str) -> int | None:
    try:
        return (date.fromisoformat(str(end)) - date.fromisoformat(str(start))).days
    except ValueError:
        return None


def _within(days: int, window: tuple[int, int]) -> bool:
    return window[0] <= days <= window[1]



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


def _total_debt(facts: dict[str, object], end: str) -> float | None:
    current = _sum_instant_values(facts, CURRENT_DEBT_TAGS, "USD", end)
    noncurrent = _instant_value(facts, NONCURRENT_DEBT_TAGS, "USD", end)
    if current is not None or noncurrent is not None:
        return (current or 0.0) + (noncurrent or 0.0)
    return _instant_value(facts, TOTAL_DEBT_TAGS, "USD", end)


def _sum_instant_values(
    facts: dict[str, object],
    tags: tuple[str, ...],
    unit: str,
    end: str,
    taxonomy: str = "us-gaap",
) -> float | None:
    """Sum sibling balance-sheet components, returning None when none were reported.

    None rather than 0.0 matters: a company that reports no debt component at all is unknown,
    while one that reports zero is genuinely debt-free, and the caller must tell them apart.
    """
    total: float | None = None
    for tag in tags:
        value = _instant_value(facts, (tag,), unit, end, taxonomy=taxonomy)
        if value is not None:
            total = value if total is None else total + value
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
# Fiscal calendars drift by a few days between 52- and 53-week years, so a period start is
# matched with slack while the end must match exactly.
PERIOD_START_TOLERANCE_DAYS = 10

REVENUE_TAGS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
)
GROSS_PROFIT_TAGS = ("GrossProfit",)
# Used to derive gross profit when a filer does not tag it directly, which is the common case:
# retailers and pharmaceutical companies typically tag revenue and a cost line instead.
COST_OF_REVENUE_TAGS = (
    "CostOfRevenue",
    "CostOfGoodsAndServicesSold",
    "CostOfGoodsSold",
    "CostOfServices",
)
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
