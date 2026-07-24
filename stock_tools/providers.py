from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

from stock_tools.models import Quote


class QuoteProviderError(RuntimeError):
    pass


class AlphaVantageQuoteProvider:
    """Fetch quote snapshots from Alpha Vantage's Global Quote endpoint."""

    BASE_URL = "https://www.alphavantage.co/query"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.getenv("ALPHA_VANTAGE_API_KEY")
        if not self.api_key:
            raise QuoteProviderError(
                "missing Alpha Vantage API key; set ALPHA_VANTAGE_API_KEY or pass --api-key"
            )

    def get_quotes(self, symbols: list[str]) -> list[Quote]:
        return [self.get_quote(symbol) for symbol in symbols]

    def get_quote(self, symbol: str) -> Quote:
        normalized = self._normalize_symbol(symbol)
        query = urllib.parse.urlencode(
            {
                "function": "GLOBAL_QUOTE",
                "symbol": normalized,
                "apikey": self.api_key,
            }
        )
        url = f"{self.BASE_URL}?{query}"
        try:
            with urllib.request.urlopen(url, timeout=15) as response:
                payload = response.read().decode("utf-8")
        except OSError as exc:
            raise QuoteProviderError(f"could not fetch quotes: {exc}") from exc

        return parse_alpha_vantage_global_quote(payload)

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        cleaned = symbol.strip().upper()
        if not cleaned:
            raise QuoteProviderError("empty symbol provided")
        return cleaned


def parse_alpha_vantage_global_quote(payload: str) -> Quote:
    data = json.loads(payload)
    if "Error Message" in data:
        raise QuoteProviderError(data["Error Message"])
    if "Note" in data:
        raise QuoteProviderError(data["Note"])
    quote = data.get("Global Quote") or {}
    symbol = quote.get("01. symbol")
    if not symbol:
        raise QuoteProviderError("provider returned no quote")

    return Quote(
        symbol=symbol,
        date=quote.get("07. latest trading day") or "",
        time="",
        open=_parse_float(quote.get("02. open")),
        high=_parse_float(quote.get("03. high")),
        low=_parse_float(quote.get("04. low")),
        close=_parse_float(quote.get("05. price")),
        volume=_parse_int(quote.get("06. volume")),
    )


def parse_alpha_vantage_global_quotes(payloads: list[str]) -> list[Quote]:
    return [parse_alpha_vantage_global_quote(payload) for payload in payloads]


def _parse_float(value: str | None) -> float | None:
    if value in (None, "", "N/D"):
        return None
    return float(value)


def _parse_int(value: str | None) -> int | None:
    if value in (None, "", "N/D"):
        return None
    return int(float(value))
