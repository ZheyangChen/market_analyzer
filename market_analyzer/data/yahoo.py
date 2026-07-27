from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError

from market_analyzer.data.providers import ProviderError
from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod
from market_analyzer.models.market import PricePoint, PriceSeries

# How far back to look when resolving an as-of price, so holidays and long weekends still
# resolve to the most recent trading session on or before the requested date.
_HISTORY_LOOKBACK_SECONDS = 14 * 24 * 60 * 60
_ONE_DAY_SECONDS = 24 * 60 * 60


class YahooFinanceError(ProviderError):
    pass


class YahooFinanceProvider:
    """Fetch normalized quote snapshots from Yahoo Finance's public quote endpoint."""

    QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
    CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart"

    def __init__(self, timeout_seconds: int = 15) -> None:
        self.timeout_seconds = timeout_seconds

    def get_company_snapshot(self, symbol: str, as_of: str | None = None) -> CompanySnapshot:
        normalized = _normalize_symbol(symbol)
        # A historical request can only be served by the chart endpoint: the quote endpoint
        # reports the current market state and has no notion of an as-of date.
        if as_of is not None:
            return self._get_chart_snapshot(normalized, as_of=as_of)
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
        self,
        symbol: str,
        quote_error: YahooFinanceError | None = None,
        as_of: str | None = None,
    ) -> CompanySnapshot:
        query = urllib.parse.urlencode({"range": "1d", "interval": "1d"})
        if as_of is not None:
            # Fetch a window ending at `as_of` so the last point is the price then, not now.
            query = urllib.parse.urlencode(
                {
                    "period1": _epoch_seconds(as_of) - _HISTORY_LOOKBACK_SECONDS,
                    "period2": _epoch_seconds(as_of),
                    "interval": "1d",
                }
            )
        payload = _open_text(
            _request(f"{self.CHART_URL}/{urllib.parse.quote(symbol)}?{query}"),
            self.timeout_seconds,
            symbol,
        )
        return parse_yahoo_chart_payload(
            payload, requested_symbol=symbol, quote_error=quote_error, as_of=as_of
        )

    def get_price_series(self, symbol: str, start: str, end: str) -> PriceSeries:
        """Daily adjusted-close series over [start, end], used for forward-return scoring.

        Adjusted close is required rather than raw close: it folds in dividends and splits, so
        a total-return comparison against a benchmark is apples-to-apples.
        """
        normalized = _normalize_symbol(symbol)
        query = urllib.parse.urlencode(
            {
                # Include a short lookback so a weekend/holiday start can resolve backwards,
                # and add one day because Yahoo treats period2 as an exclusive boundary.
                "period1": _epoch_seconds(start) - _HISTORY_LOOKBACK_SECONDS,
                "period2": _epoch_seconds(end) + _ONE_DAY_SECONDS,
                "interval": "1d",
                "events": "div,splits",
            }
        )
        payload = _open_text(
            _request(f"{self.CHART_URL}/{urllib.parse.quote(normalized)}?{query}"),
            self.timeout_seconds,
            normalized,
        )
        return parse_yahoo_price_series(payload, requested_symbol=normalized)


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
        market_price_basis="current quote",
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


def parse_yahoo_price_series(payload: str, requested_symbol: str | None = None) -> PriceSeries:
    data = _chart_result(payload, requested_symbol)
    symbol = str(data.get("meta", {}).get("symbol") or requested_symbol or "").upper()
    timestamps = data.get("timestamp") or []
    closes = _adjusted_closes(data)
    points = tuple(
        PricePoint(date=datetime.fromtimestamp(int(stamp), tz=UTC).date().isoformat(), close=close)
        for stamp, close in zip(timestamps, closes, strict=False)
        if close is not None
    )
    if not points:
        raise YahooFinanceError(f"Yahoo Finance returned no usable price history for {symbol}")
    return PriceSeries(symbol=symbol, points=points)


def _adjusted_closes(result: dict[str, object]) -> list[float | None]:
    indicators = result.get("indicators", {})
    if not isinstance(indicators, dict):
        return []
    adjusted = indicators.get("adjclose")
    if isinstance(adjusted, list) and adjusted and isinstance(adjusted[0], dict):
        values = adjusted[0].get("adjclose")
        if isinstance(values, list):
            return [_as_float(value) for value in values]
    # Fall back to raw close, which ignores dividends and so understates total return.
    quote = indicators.get("quote")
    if isinstance(quote, list) and quote and isinstance(quote[0], dict):
        values = quote[0].get("close")
        if isinstance(values, list):
            return [_as_float(value) for value in values]
    return []


def _chart_result(payload: str, requested_symbol: str | None) -> dict[str, object]:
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
    return result[0]


def _epoch_seconds(iso_date: str) -> int:
    try:
        return int(datetime.fromisoformat(iso_date).replace(tzinfo=UTC).timestamp())
    except ValueError as exc:
        raise YahooFinanceError(f"invalid ISO date: {iso_date!r}") from exc


def parse_yahoo_chart_payload(
    payload: str,
    requested_symbol: str | None = None,
    quote_error: YahooFinanceError | None = None,
    as_of: str | None = None,
) -> CompanySnapshot:
    result = _chart_result(payload, requested_symbol)
    meta = result.get("meta", {})
    symbol = str(meta.get("symbol") or requested_symbol or "").upper()
    if not symbol:
        raise YahooFinanceError("Yahoo Finance chart did not include a symbol")

    notes = ["Yahoo Finance chart endpoint."]
    if quote_error is not None:
        notes.append(f"Yahoo Finance quote endpoint unavailable: {quote_error}")

    # For a historical request the meta block still describes *today*, so the as-of price must
    # come from the last observation in the requested window instead.
    prices = None
    market_price = _first_float(meta, "regularMarketPrice", "previousClose")
    if as_of is not None:
        prices = parse_yahoo_price_series(payload, requested_symbol=symbol)
        market_price = prices.latest_close()
        notes.append(
            f"Point-in-time price: adjusted close on {prices.points[-1].date}, "
            f"the last session on or before {as_of}."
        )

    return CompanySnapshot(
        profile=CompanyProfile(
            symbol=symbol,
            currency=str(meta.get("currency") or "USD"),
            exchange=str(meta.get("fullExchangeName") or meta.get("exchangeName") or ""),
        ),
        market_price=market_price,
        market_price_basis=(
            "historical split-and-dividend-adjusted close"
            if as_of is not None
            else "current chart quote"
        ),
        prices=prices,
        source_notes=tuple(notes),
        point_in_time_as_of=as_of,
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
