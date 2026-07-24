from __future__ import annotations

import argparse
import sys
from pathlib import Path

from market_analyzer.data.nasdaq import NasdaqFinancialsError, NasdaqFinancialsProvider
from market_analyzer.data.sec import SecCompanyFactsProvider, SecEdgarError
from market_analyzer.storage import write_text_report
from market_analyzer.validation import cross_validate_snapshots, validation_report_to_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cross-validate provider fundamentals.")
    parser.add_argument("symbols", nargs="+", help="Symbols to validate, e.g. AAPL NVDA")
    parser.add_argument("--output-dir", type=Path, help="Optional directory for Markdown reports")
    parser.add_argument("--tolerance", type=float, default=0.01, help="Relative warning threshold")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    primary = SecCompanyFactsProvider()
    secondary = NasdaqFinancialsProvider()

    try:
        for symbol in args.symbols:
            report = cross_validate_snapshots(
                symbol,
                primary.get_company_snapshot(symbol),
                secondary.get_company_snapshot(symbol),
                tolerance=args.tolerance,
            )
            content = validation_report_to_markdown(report)
            if args.output_dir:
                write_text_report(args.output_dir / f"{symbol.upper()}_sec_vs_nasdaq.md", content)
            else:
                print(content)
    except (SecEdgarError, NasdaqFinancialsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
