import unittest

from market_analyzer.analysis.params import DEFAULT_SCORING_PARAMS, ScoringParams
from market_analyzer.backtest import (
    DEFAULT_UNIVERSE,
    EvaluationParams,
    LabelOutcome,
    all_symbols,
    build_forward_return,
    rescore,
    summarize,
    total_return,
)
from market_analyzer.models.analysis import ValuationLabel
from market_analyzer.models.market import PricePoint, PriceSeries


def series(symbol: str, points: list[tuple[str, float]]) -> PriceSeries:
    return PriceSeries(
        symbol=symbol, points=tuple(PricePoint(date=d, close=c) for d, c in points)
    )


FLAT_BENCHMARK = series("SPY", [("2024-01-01", 100.0), ("2024-12-31", 100.0)])


class TotalReturnTests(unittest.TestCase):
    def test_uses_last_session_on_or_before_each_endpoint(self):
        prices = series("X", [("2024-01-02", 100.0), ("2024-06-28", 110.0)])

        # A weekend/holiday request resolves backwards to the prior session.
        self.assertAlmostEqual(total_return(prices, "2024-01-06", "2024-06-30"), 0.10)

    def test_stale_end_observation_returns_none(self):
        prices = series("X", [("2024-01-01", 100.0), ("2025-06-01", 200.0)])

        # Neither a future observation nor an eleven-month-old price may stand in for year end.
        self.assertIsNone(total_return(prices, "2024-01-01", "2024-12-31"))

    def test_staleness_limit_can_be_configured(self):
        prices = series("X", [("2024-01-01", 100.0), ("2024-12-20", 150.0)])

        self.assertIsNone(total_return(prices, "2024-01-01", "2024-12-31"))
        self.assertAlmostEqual(
            total_return(prices, "2024-01-01", "2024-12-31", max_staleness_days=14),
            0.5,
        )

    def test_missing_start_observation_returns_none(self):
        prices = series("X", [("2024-06-01", 100.0)])

        self.assertIsNone(total_return(prices, "2024-01-01", "2024-12-31"))


class LabelScoringTests(unittest.TestCase):
    def _call(self, label, end_close, params=None):
        forward = build_forward_return(
            "X", "2024-01-01", 365,
            series("X", [("2024-01-01", 100.0), ("2024-12-31", end_close)]),
            FLAT_BENCHMARK,
        )
        kwargs = {"params": params} if params else {}
        return LabelOutcome("X", "2024-01-01", label, "medium", forward, **kwargs)

    def test_undervalued_is_correct_when_it_beats_the_benchmark(self):
        self.assertTrue(self._call(ValuationLabel.POSSIBLY_UNDERVALUED, 150.0).correct)
        self.assertFalse(self._call(ValuationLabel.POSSIBLY_UNDERVALUED, 50.0).correct)

    def test_overvalued_is_correct_when_it_lags_the_benchmark(self):
        self.assertTrue(self._call(ValuationLabel.POSSIBLY_OVERVALUED, 50.0).correct)
        self.assertFalse(self._call(ValuationLabel.POSSIBLY_OVERVALUED, 150.0).correct)

    def test_fairly_valued_is_correct_only_inside_the_band(self):
        self.assertTrue(self._call(ValuationLabel.FAIRLY_VALUED, 103.0).correct)
        self.assertFalse(self._call(ValuationLabel.FAIRLY_VALUED, 130.0).correct)

    def test_insufficient_data_is_not_scored_and_carries_no_loss(self):
        outcome = self._call(ValuationLabel.INSUFFICIENT_DATA, 150.0)

        self.assertFalse(outcome.scored)
        self.assertIsNone(outcome.correct)
        self.assertEqual(outcome.loss, 0.0)

    def test_correct_labels_carry_no_loss(self):
        self.assertEqual(self._call(ValuationLabel.POSSIBLY_UNDERVALUED, 150.0).loss, 0.0)

    def test_false_overvalued_costs_three_times_false_undervalued(self):
        """The whole point of the asymmetry: selling a compounder is the expensive mistake."""
        sold_a_winner = self._call(ValuationLabel.POSSIBLY_OVERVALUED, 150.0)
        bought_a_laggard = self._call(ValuationLabel.POSSIBLY_UNDERVALUED, 50.0)

        self.assertAlmostEqual(sold_a_winner.loss, 1.5)
        self.assertAlmostEqual(bought_a_laggard.loss, 0.5)
        self.assertAlmostEqual(sold_a_winner.loss / bought_a_laggard.loss, 3.0)

    def test_loss_scales_with_how_wrong_the_call_was(self):
        small = self._call(ValuationLabel.POSSIBLY_OVERVALUED, 110.0).loss
        large = self._call(ValuationLabel.POSSIBLY_OVERVALUED, 200.0).loss

        self.assertLess(small, large)

    def test_weights_can_be_swept_without_refetching_data(self):
        outcome = self._call(ValuationLabel.POSSIBLY_OVERVALUED, 150.0)

        harsher = rescore((outcome,), EvaluationParams(false_overvalued_weight=10.0))[0]

        self.assertAlmostEqual(harsher.loss, 5.0)


class SummaryTests(unittest.TestCase):
    def _call(self, label, end_close):
        forward = build_forward_return(
            "X", "2024-01-01", 365,
            series("X", [("2024-01-01", 100.0), ("2024-12-31", end_close)]),
            FLAT_BENCHMARK,
        )
        return LabelOutcome("X", "2024-01-01", label, "medium", forward)

    def test_coverage_excludes_abstentions_from_accuracy(self):
        summary = summarize(
            (
                self._call(ValuationLabel.INSUFFICIENT_DATA, 150.0),
                self._call(ValuationLabel.POSSIBLY_UNDERVALUED, 150.0),
            ),
            365,
        )

        self.assertEqual(summary.coverage, 0.5)
        self.assertEqual(summary.accuracy, 1.0)

    def test_a_model_that_always_abstains_has_no_accuracy_to_report(self):
        """Guards against 'improving' the loss by refusing to make any call."""
        summary = summarize((self._call(ValuationLabel.INSUFFICIENT_DATA, 150.0),), 365)

        self.assertEqual(summary.coverage, 0.0)
        self.assertIsNone(summary.accuracy)
        self.assertIsNone(summary.mean_loss)

    def test_errors_are_grouped_by_kind(self):
        summary = summarize(
            (
                self._call(ValuationLabel.POSSIBLY_OVERVALUED, 150.0),
                self._call(ValuationLabel.POSSIBLY_OVERVALUED, 160.0),
                self._call(ValuationLabel.POSSIBLY_UNDERVALUED, 50.0),
            ),
            365,
        )

        counts = summary.errors_by_kind()

        self.assertEqual(counts["said overvalued, then outperformed"], 2)
        self.assertEqual(counts["said undervalued, then underperformed"], 1)

    def test_worst_misses_are_ranked_by_loss(self):
        summary = summarize(
            (
                self._call(ValuationLabel.POSSIBLY_OVERVALUED, 110.0),
                self._call(ValuationLabel.POSSIBLY_OVERVALUED, 300.0),
            ),
            365,
        )

        worst = summary.worst_misses(limit=1)

        self.assertAlmostEqual(worst[0].forward.symbol_return, 2.0)

    def test_summary_only_includes_the_requested_horizon(self):
        prices = series(
            "X",
            [("2024-01-01", 100.0), ("2024-12-31", 150.0), ("2026-12-31", 200.0)],
        )
        benchmark = series(
            "SPY",
            [("2024-01-01", 100.0), ("2024-12-31", 100.0), ("2026-12-31", 100.0)],
        )
        outcomes = tuple(
            LabelOutcome(
                "X", "2024-01-01", ValuationLabel.POSSIBLY_UNDERVALUED, "medium",
                build_forward_return("X", "2024-01-01", horizon, prices, benchmark),
            )
            for horizon in (365, 1095)
        )

        self.assertEqual(len(summarize(outcomes, 365).outcomes), 1)
        self.assertEqual(len(summarize(outcomes, 1095).outcomes), 1)


class ScoringParamsTests(unittest.TestCase):
    def test_thresholds_are_overridable_for_tuning(self):
        tuned = DEFAULT_SCORING_PARAMS.with_overrides(overvalued_gap=0.40)

        self.assertEqual(tuned.overvalued_gap, 0.40)
        # Must not mutate the shared default.
        self.assertEqual(DEFAULT_SCORING_PARAMS.overvalued_gap, 0.15)

    def test_unknown_parameter_names_are_rejected(self):
        with self.assertRaises(ValueError):
            ScoringParams().with_overrides(nonexistent_threshold=1.0)


class UniverseTests(unittest.TestCase):
    def test_universe_includes_names_that_rerated_after_derating(self):
        """These are the cases where a premium multiple was not a sell signal."""
        symbols = all_symbols()

        for symbol in ("TSM", "ARM", "AMD", "GOOGL", "AMZN", "TSLA"):
            self.assertIn(symbol, symbols)

    def test_universe_contains_decliners_not_only_survivors(self):
        """A survivors-only universe makes any strategy look good."""
        symbols = all_symbols()

        for symbol in ("INTC", "WBA", "PARA", "PYPL"):
            self.assertIn(symbol, symbols)

    def test_every_entry_has_peers_since_valuation_needs_them(self):
        for entry in DEFAULT_UNIVERSE:
            with self.subTest(symbol=entry.symbol):
                self.assertGreaterEqual(len(entry.peers), 2)
                self.assertNotIn(entry.symbol, entry.peers)

    def test_symbols_are_deduplicated_across_overlapping_peer_groups(self):
        symbols = all_symbols()

        self.assertEqual(len(symbols), len(set(symbols)))


if __name__ == "__main__":
    unittest.main()
