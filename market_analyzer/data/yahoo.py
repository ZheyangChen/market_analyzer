from __future__ import annotations

import json
import urllib.parse
import urllib.request
from urllib.error import HTTPError, URLError

from market_analyzer.data.providers import ProviderError
from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod


class YahooFinanceError(ProviderError):
    pass


class YahooFinanceProvider:
    """Fetch normalized quote snapshots from Yahoo Finance's public quote endpoint."""

    QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
    CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart"

    def __init__(self, timeout_seconds: int = 15) -> None:
        self.timeout_seconds = timeout_seconds

    def get_company_snapshot(self, symbol: str) -> CompanySnapshot:
        normalized = _normalize_symbol(symbol)
        try:
            payload = _open_text(
                _request(f"{self.QUOTE_URL}?{urllib.parse.urlencode({'symbols': normalized})}"),
                self.timeout_seconds,
                normalized,
            )
        except YahooFinanceError as exc:
            return self._get_chart_snapshot(normalized, quote_error=exc)

        return parse_yahoo_quote_payload(payload, requested_symbol=normalized)

    def _get_chart_snapshot(
        self, symbol: str, quote_error: YahooFinanceError | None = None
    ) -> CompanySnapshot:
        query = urllib.parse.urlencode({"range": "1d", "interval": "1d"})
        payload = _open_text(
            _request(f"{self.CHART_URL}/{urllib.parse.quote(symbol)}?{query}"),
            self.timeout_seconds,
            symbol,
        )
        return parse_yahoo_chart_payload(payload, requested_symbol=symbol, quote_error=quote_error)


def parse_yahoo_quote_payload(payload: str, requested_symbol: str | None = None) -> CompanySnapshot:
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise YahooFinanceError("Yahoo Finance returned invalid JSON") from exc

    result = data.get("quoteResponse", {}).get("result", [])
    if not result:
        symbol_text = f" for {requested_symbol}" if requested_symbol else ""
        raise YahooFinanceError(f"Yahoo Finance returned no quote{symbol_text}")

    quote = result[0]
    symbol = str(quote.get("symbol") or requested_symbol or "").upper()
    if not symbol:
        raise YahooFinanceError("Yahoo Finance quote did not include a symbol")

    eps = _as_float(quote.get("epsTrailingTwelveMonths"))
    financials = None
    if eps is not None:
        financials = FinancialStatement(
            annual=(
                FinancialStatementPeriod(
                    period="TTM",
                    diluted_eps=eps,
                ),
            )
        )

    return CompanySnapshot(
        profile=CompanyProfile(
            symbol=symbol,
            name=str(quote.get("longName") or quote.get("shortName") or ""),
            currency=str(quote.get("currency") or "USD"),
            exchange=str(quote.get("fullExchangeName") or quote.get("exchange") or ""),
        ),
        market_price=_first_float(
            quote,
            "regularMarketPrice",
            "postMarketPrice",
            "preMarketPrice",
            "bid",
            "ask",
        ),
        market_cap=_as_float(quote.get("marketCap")),
        enterprise_value=_as_float(quote.get("enterpriseValue")),
        trailing_pe=_as_float(quote.get("trailingPE")),
        forward_pe=_as_float(quote.get("forwardPE")),
        price_to_sales=_as_float(quote.get("priceToSalesTrailing12Months")),
        price_to_book=_as_float(quote.get("priceToBook")),
        ev_to_ebitda=_as_float(quote.get("enterpriseToEbitda")),
        peg_ratio=_first_float(quote, "trailingPegRatio", "pegRatio"),
        dividend_yield=_as_float(quote.get("dividendYield")),
        financials=financials,
        source_notes=("Yahoo Finance quote endpoint.",),
    )


def parse_yahoo_chart_payload(
    payload: str,
    requested_symbol: str | None = None,
    quote_error: YahooFinanceError | None = None,
) -> CompanySnapshot:
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise YahooFinanceError("Yahoo Finance returned invalid chart JSON") from exc

    chart = data.get("chart", {})
    error = chart.get("error")
    if error:
        description = error.get("description") or error.get("code") or "unknown chart error"
        raise YahooFinanceError(f"Yahoo Finance chart returned an error: {description}")

    result = chart.get("result") or []
    if not result:
        symbol_text = f" for {requested_symbol}" if requested_symbol else ""
        raise YahooFinanceError(f"Yahoo Finance returned no chart data{symbol_text}")

    meta = result[0].get("meta", {})
    symbol = str(meta.get("symbol") or requested_symbol or "").upper()
    if not symbol:
        raise YahooFinanceError("Yahoo Finance chart did not include a symbol")

    notes = ["Yahoo Finance chart endpoint."]
    if quote_error is not None:
        notes.append(f"Yahoo Finance quote endpoint unavailable: {quote_error}")

    return CompanySnapshot(
        profile=CompanyProfile(
            symbol=symbol,
            currency=str(meta.get("currency") or "USD"),
            exchange=str(meta.get("fullExchangeName") or meta.get("exchangeName") or ""),
        ),
        market_price=_first_float(meta, "regularMarketPrice", "previousClose"),
        source_notes=tuple(notes),
    )


def _normalize_symbol(symbol: str) -> str:
    normalized = symbol.strip().upper()
    if not normalized:
        raise YahooFinanceError("empty symbol provided")
    return normalized


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 market-analyzer/0.1",
        },
    )


def _open_text(request: urllib.request.Request, timeout_seconds: int, symbol: str) -> str:
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return response.read().decode("utf-8")
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace").strip()
        detail = f"HTTP {exc.code}"
        if body:
            detail = f"{detail}: {body[:200]}"
        raise YahooFinanceError(
            f"could not fetch Yahoo Finance quote for {symbol}: {detail}"
        ) from exc
    except URLError as exc:
        raise YahooFinanceError(
            f"could not fetch Yahoo Finance quote for {symbol}: {exc.reason}"
        ) from exc
    except OSError as exc:
        raise YahooFinanceError(f"could not fetch Yahoo Finance quote for {symbol}: {exc}") from exc


def _as_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_float(payload: dict[str, object], *keys: str) -> float | None:
    for key in keys:
        value = _as_float(payload.get(key))
        if value is not None:
            return value
    return None
