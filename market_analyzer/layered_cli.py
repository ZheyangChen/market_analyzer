from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from market_analyzer.backtest import ForwardReturn, build_forward_return
from market_analyzer.data.providers import ProviderError
from market_analyzer.data.sec import PriceOverlayProvider, SecCompanyFactsProvider
from market_analyzer.data.yahoo import YahooFinanceProvider
from market_analyzer.layered_pipeline import LayeredPipeline, LayeredRequest
from market_analyzer.model_specs import BASELINE_MODEL_VERSION, MODEL_SPECS, model_spec
from market_analyzer.reference_sets import references_for
from market_analyzer.reports.layered_json import layered_result_to_json
from market_analyzer.storage import write_text_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the four-layer analyzer for supplied stock candidates."
    )
    parser.add_argument("symbols", nargs="+", help="Candidate stock symbols")
    parser.add_argument("--as-of", required=True, help="Point-in-time date in YYYY-MM-DD format")
    parser.add_argument(
        "--references",
        nargs="*",
        default=None,
        help="Reference symbols; omit to use the disclosed starter mapping",
    )
    parser.add_argument("--held", nargs="*", default=(), help="Candidates already held")
    parser.add_argument("--horizon-days", type=int, default=365)
    parser.add_argument(
        "--model",
        choices=tuple(MODEL_SPECS),
        default=BASELINE_MODEL_VERSION,
    )
    parser.add_argument(
        "--evaluate",
        action="store_true",
        help="After analysis, fetch realized forward returns for historical evaluation",
    )
    parser.add_argument("--benchmark", default="SPY")
    parser.add_argument(
        "--provider",
        choices=("sec-yahoo", "sec"),
        default="sec-yahoo",
    )
    parser.add_argument("--output", type=Path, help="Optional JSON output path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    candidates = tuple(args.symbols)
    references = (
        tuple(args.references)
        if args.references is not None
        else references_for(candidates)
    )
    request = LayeredRequest(
        candidate_symbols=candidates,
        reference_symbols=references,
        as_of=args.as_of,
        horizon_days=args.horizon_days,
        held_symbols=frozenset(args.held),
    )
    result = model_spec(args.model).build_pipeline(_build_provider(args.provider)).run(request)
    forward_returns = ()
    evaluation_errors: dict[str, str] = {}
    if args.evaluate:
        forward_returns, evaluation_errors = _evaluate(
            result.candidate_symbols,
            args.as_of,
            args.horizon_days,
            args.benchmark,
        )
    content = layered_result_to_json(result, forward_returns, evaluation_errors)
    if args.output:
        write_text_report(args.output, content)
        print(args.output)
    else:
        print(content)

    if all(not expectation.available for expectation in result.expectations):
        print("warning: no candidate received a usable expectation", file=sys.stderr)
        return 2
    return 0


def _build_provider(provider_name: str) -> object:
    if provider_name == "sec":
        return SecCompanyFactsProvider()
    return PriceOverlayProvider(SecCompanyFactsProvider(), YahooFinanceProvider())


def _evaluate(
    symbols: tuple[str, ...],
    as_of: str,
    horizon_days: int,
    benchmark_symbol: str,
) -> tuple[tuple[ForwardReturn, ...], dict[str, str]]:
    yahoo = YahooFinanceProvider()
    end = (date.fromisoformat(as_of) + timedelta(days=horizon_days)).isoformat()
    errors: dict[str, str] = {}
    try:
        benchmark = yahoo.get_price_series(benchmark_symbol, as_of, end)
    except ProviderError as exc:
        return (), {benchmark_symbol.upper(): str(exc)}

    outcomes: list[ForwardReturn] = []
    for symbol in symbols:
        try:
            prices = yahoo.get_price_series(symbol, as_of, end)
        except ProviderError as exc:
            errors[symbol] = str(exc)
            continue
        outcome = build_forward_return(
            symbol,
            as_of,
            horizon_days,
            prices,
            benchmark,
        )
        if outcome is None:
            errors[symbol] = "forward return endpoints were unavailable or stale"
        else:
            outcomes.append(outcome)
    return tuple(outcomes), errors


if __name__ == "__main__":
    raise SystemExit(main())
