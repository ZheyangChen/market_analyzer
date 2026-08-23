from __future__ import annotations

import argparse
import sys
from pathlib import Path

from market_analyzer.backtest.diagnostic import run_diagnostic_batch
from market_analyzer.data.sec import SecCompanyFactsProvider
from market_analyzer.data.yahoo import YahooFinanceProvider
from market_analyzer.model_specs import BASELINE_MODEL_VERSION, MODEL_SPECS
from market_analyzer.reference_sets import DEFAULT_DIAGNOSTIC_COHORT
from market_analyzer.reports.diagnostic_json import diagnostic_batch_to_json
from market_analyzer.storage import write_text_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run a frozen historical diagnostic cohort through the layered analyzer."
    )
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--horizon-days", type=int, default=365)
    parser.add_argument("--benchmark", default="SPY")
    parser.add_argument(
        "--model",
        choices=tuple(MODEL_SPECS),
        default=BASELINE_MODEL_VERSION,
    )
    parser.add_argument(
        "--symbols",
        nargs="*",
        default=None,
        help="Override the default disclosed diagnostic cohort",
    )
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    symbols = (
        tuple(args.symbols)
        if args.symbols is not None
        else DEFAULT_DIAGNOSTIC_COHORT
    )
    batch = run_diagnostic_batch(
        symbols=symbols,
        as_of=args.as_of,
        horizon_days=args.horizon_days,
        analysis_provider=SecCompanyFactsProvider(),
        price_provider=YahooFinanceProvider(),
        benchmark_symbol=args.benchmark,
        model_version=args.model,
    )
    write_text_report(args.output, diagnostic_batch_to_json(batch))
    print(args.output)
    if batch.summary["evaluated_count"] != len(symbols):
        print(
            f"warning: evaluated {batch.summary['evaluated_count']} of {len(symbols)} cases",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
