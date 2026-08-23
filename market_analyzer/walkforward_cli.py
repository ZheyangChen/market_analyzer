from __future__ import annotations

import argparse
import sys
from pathlib import Path

from market_analyzer.backtest.walkforward import run_walk_forward_panel
from market_analyzer.data.sec import SecCompanyFactsProvider
from market_analyzer.data.yahoo import YahooFinanceProvider
from market_analyzer.model_specs import BASELINE_MODEL_VERSION, MODEL_SPECS
from market_analyzer.reference_sets import DEFAULT_DIAGNOSTIC_COHORT
from market_analyzer.reports.walkforward_json import walk_forward_panel_to_json
from market_analyzer.storage import write_text_report

DEFAULT_ANNUAL_DATES = tuple(f"{year}-01-01" for year in range(2018, 2023))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run frozen, non-overlapping historical analyzer diagnostics."
    )
    parser.add_argument(
        "--dates",
        nargs="+",
        default=DEFAULT_ANNUAL_DATES,
        help="Sorted non-overlapping as-of dates",
    )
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
    panel = run_walk_forward_panel(
        symbols=symbols,
        as_of_dates=tuple(args.dates),
        horizon_days=args.horizon_days,
        analysis_provider=SecCompanyFactsProvider(),
        price_provider=YahooFinanceProvider(),
        benchmark_symbol=args.benchmark,
        model_version=args.model,
    )
    write_text_report(args.output, walk_forward_panel_to_json(panel))
    print(args.output)

    expected = len(panel.as_of_dates) * len(symbols)
    evaluated = panel.summary["evaluated_observation_count"]
    if evaluated != expected:
        print(
            f"warning: evaluated {evaluated} of {expected} observations",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
