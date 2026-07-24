from __future__ import annotations

import argparse
import sys
from pathlib import Path

from market_analyzer.config import AnalyzerConfig
from market_analyzer.data.providers import StaticDataProvider
from market_analyzer.data.sec import PriceOverlayProvider, SecCompanyFactsProvider, SecEdgarError
from market_analyzer.data.yahoo import YahooFinanceError, YahooFinanceProvider
from market_analyzer.examples import demo_snapshots
from market_analyzer.pipeline import AnalysisPipeline
from market_analyzer.reports import report_to_json, report_to_markdown
from market_analyzer.storage import write_text_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run fundamental market analysis.")
    parser.add_argument("symbol", help="Base stock symbol, e.g. AAPL")
    parser.add_argument("--peers", nargs="*", default=(), help="Peer symbols")
    parser.add_argument(
        "--provider",
        choices=("sec-yahoo", "sec", "yahoo", "demo"),
        default="sec-yahoo",
        help=(
            "Data provider to use. sec-yahoo combines SEC fundamentals with Yahoo chart price; "
            "demo is deterministic."
        ),
    )
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--output", type=Path, help="Optional output file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = AnalyzerConfig(base_symbol=args.symbol, peers=tuple(args.peers))
    provider = _build_provider(args.provider)
    pipeline = AnalysisPipeline(provider=provider)
    try:
        report = pipeline.run(config)
    except (YahooFinanceError, SecEdgarError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    content = report_to_json(report) if args.format == "json" else report_to_markdown(report)

    if args.output:
        write_text_report(args.output, content)
    else:
        print(content)
    return 0


def _build_provider(provider_name: str) -> object:
    if provider_name == "demo":
        return StaticDataProvider(demo_snapshots())
    if provider_name == "yahoo":
        return YahooFinanceProvider()
    if provider_name == "sec":
        return SecCompanyFactsProvider()
    return PriceOverlayProvider(SecCompanyFactsProvider(), YahooFinanceProvider())


if __name__ == "__main__":
    raise SystemExit(main())
