from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError, URLError

from market_analyzer.data.cache import JsonCache
from market_analyzer.data.providers import ProviderError
from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod


class NasdaqFinancialsError(ProviderError):
    pass


class NasdaqFinancialsProvider:
    """Fetch annual financial statements from Nasdaq's public financials endpoint."""

    BASE_URL = "https://api.nasdaq.com/api/company/{symbol}/financials"

    def __init__(self, cache: JsonCache | None = None, timeout_seconds: int = 20) -> None:
        self.cache = cache or JsonCache(Path(".cache/market_analyzer/nasdaq"))
        self.timeout_seconds = timeout_seconds

    def get_company_snapshot(self, symbol: str, as_of: str | None = None) -> CompanySnapshot:
        normalized = _normalize_symbol(symbol)
        payload = self._financials(normalized)
        snapshot = parse_nasdaq_financials(payload, normalized)
        if as_of is None:
            return snapshot
        # Nasdaq's endpoint carries no filing dates, so an as-of view cannot be reconstructed.
        # Say so rather than passing current data off as historical.
        return replace(
            snapshot,
            source_notes=(
                *snapshot.source_notes,
                f"Nasdaq financials are not point-in-time; the {as_of} request could not be "
                "honoured and these figures may include later restatements.",
            ),
        )

    def _financials(self, symbol: str) -> dict[str, object]:
        cache_key = f"financials_{symbol}"
        cached = self.cache.read(cache_key)
        if cached is not None:
            return cached

        query = urllib.parse.urlencode({"frequency": "1"})
        payload = _open_json(
            self.BASE_URL.format(symbol=urllib.parse.quote(symbol)) + f"?{query}",
            self.timeout_seconds,
        )
        self.cache.write(cache_key, payload)
        return payload


def parse_nasdaq_financials(payload: dict[str, object], symbol: str) -> CompanySnapshot:
    data = payload.get("data", {})
    if not isinstance(data, dict):
        raise NasdaqFinancialsError("Nasdaq payload has no data object")

    income = _table(data, "incomeStatementTable")
    balance = _table(data, "balanceSheetTable")
    cash_flow = _table(data, "cashFlowTable")
    periods = _period_headers(income)
    if not periods:
        raise NasdaqFinancialsError("Nasdaq payload has no annual periods")

    annual = []
    for index, period in enumerate(periods, start=2):
        annual.append(
            FinancialStatementPeriod(
                period=period,
                fiscal_year=_fiscal_year(period),
                revenue=_row_value(income, "Total Revenue", index),
                gross_profit=_row_value(income, "Gross Profit", index),
                operating_income=_row_value(income, "Operating Income", index),
                net_income=_row_value(income, "Net Income", index),
                free_cash_flow=_free_cash_flow(cash_flow, index),
                cash=_row_value(balance, "Cash and Cash Equivalents", index),
                total_debt=_total_debt(balance, index),
                shareholders_equity=_row_value(balance, "Total Equity", index),
            )
        )

    return CompanySnapshot(
        profile=CompanyProfile(symbol=symbol.upper(), currency="USD"),
        financials=FinancialStatement(annual=tuple(annual)),
        source_notes=("Nasdaq public financials endpoint.",),
    )


def _table(data: dict[str, object], key: str) -> dict[str, object]:
    table = data.get(key, {})
    if not isinstance(table, dict):
        return {}
    return table


def _period_headers(table: dict[str, object]) -> list[str]:
    headers = table.get("headers", {})
    if not isinstance(headers, dict):
        return []
    periods = []
    for index in range(2, 12):
        value = headers.get(f"value{index}")
        if value:
            periods.append(str(value))
    return periods


def _row_value(table: dict[str, object], label: str, column_index: int) -> float | None:
    rows = table.get("rows", [])
    if not isinstance(rows, list):
        return None
    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("value1", "")).strip().lower() == label.lower():
            return _parse_money(row.get(f"value{column_index}"))
    return None


def _free_cash_flow(cash_flow: dict[str, object], column_index: int) -> float | None:
    operating = _row_value(cash_flow, "Net Cash Flow-Operating", column_index)
    capex = _row_value(cash_flow, "Capital Expenditures", column_index)
    if operating is None or capex is None:
        return None
    return operating + capex


def _total_debt(balance: dict[str, object], column_index: int) -> float | None:
    current = _row_value(balance, "Short-Term Debt / Current Portion of Long-Term Debt", column_index)
    long_term = _row_value(balance, "Long-Term Debt", column_index)
    if current is None and long_term is None:
        return None
    return (current or 0) + (long_term or 0)


def _parse_money(value: object) -> float | None:
    if value in (None, "", "--"):
        return None
    text = str(value).strip()
    negative = text.startswith("-")
    cleaned = text.replace("$", "").replace(",", "").replace("%", "").replace("-", "")
    try:
        parsed = float(cleaned)
    except ValueError:
        return None
    if negative:
        parsed *= -1
    return parsed * 1000


def _fiscal_year(period: str) -> int | None:
    try:
        return int(period.split("/")[-1])
    except (ValueError, IndexError):
        return None


def _open_json(url: str, timeout_seconds: int) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://www.nasdaq.com",
            "Referer": "https://www.nasdaq.com/",
            "User-Agent": "Mozilla/5.0 market-analyzer/0.1",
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
        raise NasdaqFinancialsError(f"could not fetch Nasdaq financials: {detail}") from exc
    except URLError as exc:
        raise NasdaqFinancialsError(f"could not fetch Nasdaq financials: {exc.reason}") from exc
    except OSError as exc:
        raise NasdaqFinancialsError(f"could not fetch Nasdaq financials: {exc}") from exc


def _normalize_symbol(symbol: str) -> str:
    normalized = symbol.strip().upper()
    if not normalized:
        raise NasdaqFinancialsError("empty symbol provided")
    return normalized
