#!/usr/bin/env python3
"""Quote monitor CLI for individual stocks."""

from __future__ import annotations

import argparse
import sys

from stock_tools.providers import AlphaVantageQuoteProvider
from stock_tools.rendering import quotes_to_json, quotes_to_table


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch quote snapshots and check simple price thresholds."
    )
    parser.add_argument("symbols", nargs="+", help="Ticker symbols, e.g. AAPL MSFT NVDA")
    parser.add_argument("--api-key", help="Alpha Vantage API key")
    parser.add_argument("--above", type=float, help="Mark quotes at or above this price")
    parser.add_argument("--below", type=float, help="Mark quotes at or below this price")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        provider = AlphaVantageQuoteProvider(api_key=args.api_key)
        quotes = provider.get_quotes(args.symbols)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for quote in quotes:
        quote.evaluate_thresholds(above=args.above, below=args.below)

    if args.json:
        print(quotes_to_json(quotes))
    else:
        print(quotes_to_table(quotes))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
