import unittest
from dataclasses import replace

from market_analyzer.analysis.comparison import DecisionParams, rank_candidates
from market_analyzer.analysis.dimensions import (
    MIN_CROSS_SECTION,
    QualityDimension,
    TtmQualityDimension,
    measure_universe,
    normalize_composite_cross_section,
    normalize_cross_section,
)
from market_analyzer.analysis.expectation import (
    ExpectationParams,
    MarketContext,
    combine_scores,
)
from market_analyzer.backtest import ForwardReturn
from market_analyzer.data.providers import ProviderError
from market_analyzer.layered_pipeline import LayeredPipeline, LayeredRequest
from market_analyzer.model_specs import TTM_QUALITY_MODEL_VERSION, model_spec
from market_analyzer.models.company import CompanyProfile, CompanySnapshot, PeerGroup
from market_analyzer.models.dimensions import Action, DimensionMeasurement, DimensionScore
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod
from market_analyzer.reports.layered_json import (
    SCHEMA_VERSION,
    layered_result_to_dict,
    layered_result_to_json,
)


def company(symbol, revenue=1000.0, **items):
    return CompanySnapshot(
        profile=CompanyProfile(symbol=symbol),
        financials=FinancialStatement(
            annual=(FinancialStatementPeriod(period="FY", revenue=revenue, **items),)
        ),
    )


def measurement(symbol, value):
    return DimensionMeasurement(dimension="d", raw_value=value)


def score(symbol, value, dimension="d"):
    return DimensionScore(dimension=dimension, symbol=symbol, score=value, raw_value=value)


def graded_company(symbol, level):
    """A company whose every quality component scales with `level`.

    Pipeline tests care about relative ordering, not about missing-data handling, so they need
    full component coverage — otherwise the coverage floor correctly refuses to score them.
    """
    return company(
        symbol,
        revenue=1000.0,
        gross_profit=level * 2.0,
        operating_income=level * 1.25,
        net_income=level,
        free_cash_flow=level * 1.1,
    )


class NormalizerTests(unittest.TestCase):
    """Layer 2b owns direction and scale so no module has to remember to negate."""

    def test_higher_is_better_maps_largest_raw_value_to_the_top(self):
        result = normalize_cross_section(
            {s: measurement(s, v) for s, v in [("A", 1.0), ("B", 2.0), ("C", 3.0)]},
            higher_is_better=True,
        )

        self.assertEqual(result["C"].score, 1.0)
        self.assertEqual(result["A"].score, 0.0)

    def test_lower_is_better_inverts_the_scale(self):
        result = normalize_cross_section(
            {s: measurement(s, v) for s, v in [("A", 1.0), ("B", 2.0), ("C", 3.0)]},
            higher_is_better=False,
        )

        self.assertEqual(result["A"].score, 1.0)
        self.assertEqual(result["C"].score, 0.0)

    def test_ties_receive_identical_scores(self):
        result = normalize_cross_section(
            {s: measurement(s, v) for s, v in [("A", 5.0), ("B", 5.0), ("C", 1.0)]},
            higher_is_better=True,
        )

        self.assertEqual(result["A"].score, result["B"].score)

    def test_missing_measurements_score_none_rather_than_neutral(self):
        """A missing input must not be silently turned into a mid-ranking opinion."""
        result = normalize_cross_section(
            {
                "A": measurement("A", 1.0),
                "B": measurement("B", 2.0),
                "C": measurement("C", 3.0),
                "D": DimensionMeasurement(dimension="d", raw_value=None, note="no data"),
            },
            higher_is_better=True,
        )

        self.assertIsNone(result["D"].score)
        self.assertNotEqual(result["D"].score, 0.5)

    def test_cross_section_below_minimum_refuses_to_rank(self):
        result = normalize_cross_section(
            {s: measurement(s, v) for s, v in [("A", 1.0), ("B", 2.0)]}, higher_is_better=True
        )

        self.assertTrue(all(s.score is None for s in result.values()))
        self.assertIn(str(MIN_CROSS_SECTION), result["A"].note)

    def test_non_finite_measurement_is_missing_not_ranked(self):
        result = normalize_cross_section(
            {
                "A": measurement("A", 1.0),
                "B": measurement("B", 2.0),
                "C": measurement("C", 3.0),
                "D": measurement("D", float("nan")),
            },
            higher_is_better=True,
        )

        self.assertIsNone(result["D"].score)
        self.assertIn("not finite", result["D"].note)


class QualityDimensionTests(unittest.TestCase):
    def test_measures_weighted_margins(self):
        result = QualityDimension().measure(
            company("A", revenue=1000.0, gross_profit=500.0, operating_income=300.0,
                    net_income=200.0, free_cash_flow=100.0),
            PeerGroup("A"),
        )

        # 0.4*0.1 + 0.3*0.3 + 0.2*0.2 + 0.1*0.5 = 0.22
        self.assertAlmostEqual(result.raw_value, 0.22)

    def test_missing_components_are_reweighted_not_treated_as_zero(self):
        """An untagged line item must not penalise a company as though the margin were zero."""
        result = QualityDimension().measure(
            company("A", revenue=1000.0, net_income=200.0), PeerGroup("A")
        )

        self.assertAlmostEqual(result.raw_value, 0.2)
        self.assertIn("missing", result.note)

    def test_no_revenue_yields_a_missing_measurement(self):
        result = QualityDimension().measure(company("A", revenue=None), PeerGroup("A"))

        self.assertFalse(result.available)

    def test_negative_margins_are_measurable_not_missing(self):
        result = QualityDimension().measure(
            company("A", revenue=1000.0, net_income=-500.0), PeerGroup("A")
        )

        self.assertTrue(result.available)
        self.assertLess(result.raw_value, 0)

    def test_measure_universe_marks_companies_with_no_data(self):
        results = measure_universe(
            QualityDimension(), {"A": PeerGroup("A"), "B": PeerGroup("B", (company("B"),))}
        )

        self.assertFalse(results["A"].available)


class TtmQualityDimensionTests(unittest.TestCase):
    def test_uses_ttm_instead_of_stale_annual_margins(self):
        snapshot = CompanySnapshot(
            profile=CompanyProfile(symbol="A"),
            financials=FinancialStatement(
                annual=(
                    FinancialStatementPeriod(
                        period="2023 FY",
                        fiscal_year=2023,
                        revenue=1000.0,
                        operating_income=100.0,
                    ),
                ),
                quarterly=(
                    FinancialStatementPeriod(
                        period="2024 Q1",
                        fiscal_year=2024,
                        revenue=400.0,
                        operating_income=100.0,
                    ),
                    FinancialStatementPeriod(
                        period="2023 Q1",
                        fiscal_year=2023,
                        revenue=200.0,
                        operating_income=20.0,
                    ),
                ),
            ),
        )

        result = TtmQualityDimension().measure(snapshot, PeerGroup("A"))

        self.assertEqual(result.inputs["period"], "TTM through 2024 Q1")
        self.assertAlmostEqual(result.components["operating_margin"], 180.0 / 1200.0)

    def test_incomplete_comparable_quarters_yield_no_measurement(self):
        snapshot = CompanySnapshot(
            profile=CompanyProfile(symbol="A"),
            financials=FinancialStatement(
                annual=(
                    FinancialStatementPeriod(
                        period="2023 FY",
                        fiscal_year=2023,
                        revenue=1000.0,
                    ),
                ),
                quarterly=(
                    FinancialStatementPeriod(
                        period="2024 Q2",
                        fiscal_year=2024,
                        revenue=300.0,
                    ),
                ),
            ),
        )

        result = TtmQualityDimension().measure(snapshot, PeerGroup("A"))

        self.assertFalse(result.available)
        self.assertIn("complete comparable", result.note)


class ExpectationTests(unittest.TestCase):
    def test_equal_weighting_is_the_default_baseline(self):
        result = combine_scores("A", 365, (score("A", 0.2), score("A", 0.8, "e")))

        self.assertAlmostEqual(result.expected_score, 0.5)

    def test_weights_can_be_overridden_per_dimension(self):
        result = combine_scores(
            "A", 365, (score("A", 0.0), score("A", 1.0, "e")),
            params=ExpectationParams(dimension_weights={"d": 3.0, "e": 1.0}),
        )

        self.assertAlmostEqual(result.expected_score, 0.25)

    def test_unavailable_dimensions_are_excluded_from_the_blend(self):
        result = combine_scores("A", 365, (score("A", 0.8), score("A", None, "e")))

        self.assertAlmostEqual(result.expected_score, 0.8)
        self.assertAlmostEqual(result.coverage, 0.5)

    def test_no_usable_dimensions_yields_no_view(self):
        result = combine_scores("A", 365, (score("A", None),))

        self.assertFalse(result.available)
        self.assertEqual(result.uncertainty, 1.0)

    def test_disagreeing_dimensions_raise_uncertainty(self):
        agree = combine_scores("A", 365, (score("A", 0.8), score("A", 0.8, "e")))
        disagree = combine_scores("A", 365, (score("A", 0.0), score("A", 1.0, "e")))

        self.assertLess(agree.uncertainty, disagree.uncertainty)

    def test_market_context_only_tilts_when_influence_is_configured(self):
        scores = (score("A", 1.0), score("A", 1.0, "e"))
        neutral = combine_scores("A", 365, scores, MarketContext(market_trend_score=0.0))
        tilted = combine_scores(
            "A", 365, scores, MarketContext(market_trend_score=0.0),
            params=ExpectationParams(market_trend_influence=0.5),
        )

        self.assertAlmostEqual(neutral.expected_score, 1.0)
        self.assertAlmostEqual(tilted.expected_score, 0.5)

    def test_negative_dimension_weight_is_rejected(self):
        with self.assertRaises(ValueError):
            ExpectationParams(dimension_weights={"quality": -1.0})

    def test_out_of_range_context_score_is_rejected(self):
        with self.assertRaises(ValueError):
            MarketContext(market_trend_score=1.1)


class ComparisonTests(unittest.TestCase):
    def _expectations(self, values):
        return tuple(
            combine_scores(sym, 365, (score(sym, val),)) for sym, val in values
        )

    def test_candidates_are_ranked_best_first(self):
        result = rank_candidates(self._expectations([("A", 0.1), ("B", 0.9), ("C", 0.5)]))

        self.assertEqual([r.symbol for r in result], ["B", "C", "A"])
        self.assertEqual(result[0].rank, 1)

    def test_top_candidate_is_bought_when_not_held(self):
        result = rank_candidates(self._expectations([("A", 0.9), ("B", 0.5), ("C", 0.1)]))

        self.assertEqual(result[0].action, Action.BUY)

    def test_bottom_holding_is_sold(self):
        result = rank_candidates(
            self._expectations([("A", 0.9), ("B", 0.5), ("C", 0.1)]),
            held_symbols=frozenset({"C"}),
        )

        self.assertEqual(result[-1].action, Action.SELL)

    def test_dead_band_holds_a_position_that_a_new_buy_would_not_clear(self):
        """The core hysteresis: a mid-ranked holding is kept, but would not be bought fresh."""
        values = [("A", 0.9), ("B", 0.6), ("C", 0.5), ("D", 0.4), ("E", 0.1)]

        held = rank_candidates(self._expectations(values), held_symbols=frozenset({"C"}))
        fresh = rank_candidates(self._expectations(values))

        self.assertEqual(next(r for r in held if r.symbol == "C").action, Action.HOLD)
        self.assertEqual(next(r for r in fresh if r.symbol == "C").action, Action.NO_ACTION)

    def test_an_uncertain_view_is_not_acted_on(self):
        uncertain = combine_scores("A", 365, (score("A", 0.0), score("A", 1.0, "e")))
        others = self._expectations([("B", 0.5), ("C", 0.4)])

        result = rank_candidates((uncertain, *others))

        self.assertIn("too uncertain", next(r for r in result if r.symbol == "A").rationale)

    def test_stocks_without_a_view_are_reported_not_dropped(self):
        blind = combine_scores("Z", 365, (score("Z", None),))

        result = rank_candidates((*self._expectations([("A", 0.9), ("B", 0.1)]), blind))

        entry = next(r for r in result if r.symbol == "Z")
        self.assertEqual(entry.action, Action.NO_ACTION)
        self.assertEqual(len(result), 3)

    def test_thresholds_must_form_a_valid_dead_band(self):
        with self.assertRaises(ValueError):
            DecisionParams(buy_percentile=0.2, trim_percentile=0.5, sell_percentile=0.7)

    def test_thresholds_must_stay_inside_percentile_range(self):
        with self.assertRaises(ValueError):
            DecisionParams(buy_percentile=1.1)

    def test_exact_ties_share_rank_and_action(self):
        result = rank_candidates(
            self._expectations([("B", 0.9), ("A", 0.9), ("C", 0.1)])
        )

        tied = [entry for entry in result if entry.symbol in {"A", "B"}]
        self.assertEqual([entry.rank for entry in tied], [1, 1])
        self.assertEqual([entry.action for entry in tied], [Action.BUY, Action.BUY])

    def test_holding_symbols_are_case_insensitive(self):
        result = rank_candidates(
            self._expectations([("A", 0.9), ("B", 0.5), ("C", 0.1)]),
            held_symbols=frozenset({"c"}),
        )

        self.assertEqual(next(entry for entry in result if entry.symbol == "C").action, Action.SELL)


class LayeredPipelineTests(unittest.TestCase):
    class Provider:
        def __init__(self, companies):
            self.companies = companies
            self.calls = []

        def get_company_snapshot(self, symbol, as_of=None):
            self.calls.append(symbol)
            if symbol not in self.companies:
                raise ProviderError(f"no data for {symbol}")
            snapshot = self.companies[symbol]
            return replace(snapshot, point_in_time_as_of=as_of) if as_of else snapshot

    def test_runs_all_four_layers_end_to_end(self):
        provider = self.Provider({
            "A": graded_company("A", 400.0),
            "B": graded_company("B", 200.0),
            "C": graded_company("C", 100.0),
            "D": graded_company("D", -50.0),
        })

        result = LayeredPipeline(provider=provider).run(
            LayeredRequest(candidate_symbols=("A", "B", "C", "D"), as_of="2024-06-30")
        )

        self.assertEqual(len(result.recommendations), 4)
        self.assertEqual(result.recommendation_for("A").rank, 1)
        self.assertEqual(result.recommendation_for("D").rank, 4)

    def test_one_unavailable_company_does_not_abort_the_cross_section(self):
        provider = self.Provider({
            "A": graded_company("A", 400.0),
            "B": graded_company("B", 200.0),
            "C": graded_company("C", 100.0),
        })

        result = LayeredPipeline(provider=provider).run(
            LayeredRequest(candidate_symbols=("A", "B", "C", "MISSING"))
        )

        self.assertEqual(len(result.recommendations), 4)
        self.assertEqual(result.recommendation_for("MISSING").action, Action.NO_ACTION)
        self.assertIn("MISSING", result.collection_errors)

    def test_unverified_historical_snapshot_is_excluded(self):
        class CurrentOnlyProvider:
            def get_company_snapshot(self, symbol, as_of=None):
                return company(symbol, net_income=100.0)

        result = LayeredPipeline(provider=CurrentOnlyProvider()).run(
            LayeredRequest(candidate_symbols=("A", "B", "C"), as_of="2024-06-30")
        )

        self.assertEqual(set(result.collection_errors), {"A", "B", "C"})
        self.assertTrue(all(not expectation.available for expectation in result.expectations))

    def test_unexpected_provider_bug_is_not_swallowed(self):
        class BrokenProvider:
            def get_company_snapshot(self, symbol, as_of=None):
                raise TypeError("parser bug")

        with self.assertRaises(TypeError):
            LayeredPipeline(provider=BrokenProvider()).run(
                LayeredRequest(candidate_symbols=("A",))
            )

    def test_historical_context_date_must_match_request(self):
        provider = self.Provider({
            "A": graded_company("A", 300.0),
            "B": company("B", net_income=200.0),
            "C": company("C", net_income=100.0),
        })

        with self.assertRaises(ValueError):
            LayeredPipeline(provider=provider).run(
                LayeredRequest(
                    candidate_symbols=("A", "B", "C"), as_of="2024-06-30"
                ),
                context=MarketContext(as_of="2025-06-30", market_trend_score=0.8),
            )

    def test_peer_mapping_keys_are_case_insensitive(self):
        provider = self.Provider({
            "A": graded_company("A", 300.0),
            "B": company("B", net_income=200.0),
            "C": company("C", net_income=100.0),
            "P": company("P", net_income=50.0),
        })

        result = LayeredPipeline(provider=provider).run(
            LayeredRequest(candidate_symbols=("a", "b", "c"), peers={"A": ("p",)})
        )

        self.assertIn("P", provider.calls)
        self.assertNotIn("P", result.collection_errors)

    def test_reference_companies_normalize_scores_without_receiving_recommendations(self):
        provider = self.Provider({
            "A": graded_company("A", 300.0),
            "R1": graded_company("R1", 200.0),
            "R2": graded_company("R2", 100.0),
        })

        result = LayeredPipeline(provider=provider).run(
            LayeredRequest(
                candidate_symbols=("A",),
                reference_symbols=("R1", "R2"),
            )
        )

        self.assertEqual(result.scores["A"][0].score, 1.0)
        self.assertEqual(set(result.reference_scores), {"R1", "R2"})
        self.assertEqual([entry.symbol for entry in result.recommendations], ["A"])
        self.assertEqual(result.recommendation_for("A").action, Action.BUY)

    def test_single_candidate_action_uses_reference_score_not_rank_of_one(self):
        provider = self.Provider({
            "A": graded_company("A", 100.0),
            "R1": graded_company("R1", 200.0),
            "R2": graded_company("R2", 300.0),
        })

        result = LayeredPipeline(provider=provider).run(
            LayeredRequest(
                candidate_symbols=("A",),
                reference_symbols=("R1", "R2"),
            )
        )

        recommendation = result.recommendation_for("A")
        self.assertEqual(recommendation.rank, 1)
        self.assertEqual(recommendation.expectation.expected_score, 0.0)
        self.assertEqual(recommendation.action, Action.NO_ACTION)

    def test_layered_json_contains_candidate_evidence_and_reference_scores(self):
        provider = self.Provider({
            "A": graded_company("A", 300.0),
            "R1": graded_company("R1", 200.0),
            "R2": graded_company("R2", 100.0),
        })
        result = LayeredPipeline(provider=provider).run(
            LayeredRequest(
                candidate_symbols=("A",),
                reference_symbols=("R1", "R2"),
                as_of="2024-06-30",
            )
        )

        payload = layered_result_to_dict(result)

        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(payload["analysis"]["candidate_symbols"], ["A"])
        self.assertEqual(payload["candidates"][0]["layer_2"]["scores"][0]["score_0_100"], 100.0)
        self.assertEqual(len(payload["reference_universe"]), 2)
        self.assertIn('"decision_support_label": "buy"', layered_result_to_json(result))

    def test_report_records_selected_model_and_dimension(self):
        provider = self.Provider({
            "A": graded_company("A", 300.0),
            "R1": graded_company("R1", 200.0),
            "R2": graded_company("R2", 100.0),
        })
        result = model_spec(TTM_QUALITY_MODEL_VERSION).build_pipeline(provider).run(
            LayeredRequest(
                candidate_symbols=("A",),
                reference_symbols=("R1", "R2"),
            )
        )

        payload = layered_result_to_dict(result)

        self.assertEqual(payload["model"]["version"], TTM_QUALITY_MODEL_VERSION)
        self.assertEqual(payload["model"]["active_dimensions"], ["quality_ttm"])

    def test_layered_json_keeps_realized_outcome_in_separate_evaluation_section(self):
        provider = self.Provider({
            "A": graded_company("A", 300.0),
            "R1": graded_company("R1", 200.0),
            "R2": graded_company("R2", 100.0),
        })
        result = LayeredPipeline(provider=provider).run(
            LayeredRequest(
                candidate_symbols=("A",),
                reference_symbols=("R1", "R2"),
            )
        )
        outcome = ForwardReturn(
            symbol="A",
            as_of="2024-01-01",
            horizon_days=365,
            start_date="2024-01-01",
            end_date="2024-12-31",
            symbol_return=0.20,
            benchmark_return=0.10,
        )

        payload = layered_result_to_dict(result, (outcome,))

        evaluation = payload["historical_evaluation"]
        self.assertIn("not available to the model", evaluation["separation"])
        self.assertAlmostEqual(evaluation["outcomes"][0]["excess_return"], 0.10)


if __name__ == "__main__":
    unittest.main()


class CompositeNormalizationTests(unittest.TestCase):
    """Components are standardised individually, then combined — never blended first."""

    COMPONENTS = QualityDimension.COMPONENTS

    def _measure(self, **components):
        return DimensionMeasurement(dimension="quality", raw_value=None, components=components)

    def test_each_component_is_ranked_separately(self):
        # B wins on the heavy FCF component; A wins on the light gross component.
        result = normalize_composite_cross_section(
            {
                "A": self._measure(free_cash_flow_margin=0.01, operating_margin=0.01,
                                   net_margin=0.01, gross_margin=0.9),
                "B": self._measure(free_cash_flow_margin=0.9, operating_margin=0.9,
                                   net_margin=0.9, gross_margin=0.01),
                "C": self._measure(free_cash_flow_margin=0.5, operating_margin=0.5,
                                   net_margin=0.5, gross_margin=0.5),
            },
            self.COMPONENTS,
        )

        self.assertGreater(result["B"].score, result["A"].score)
        self.assertEqual(result["A"].component_scores["gross_margin"], 1.0)
        self.assertEqual(result["A"].component_scores["free_cash_flow_margin"], 0.0)

    def test_partial_coverage_is_shrunk_toward_neutral(self):
        """A two-component reading must not outrank a fully measured one on confidence alone."""
        full = self._measure(free_cash_flow_margin=0.5, operating_margin=0.5,
                             net_margin=0.5, gross_margin=0.5)
        result = normalize_composite_cross_section(
            {
                # 60% of component weight: above the floor, so it scores, but shrunk.
                "TOP_PARTIAL": self._measure(free_cash_flow_margin=0.9, net_margin=0.9),
                "TOP_FULL": self._measure(free_cash_flow_margin=0.9, operating_margin=0.9,
                                          net_margin=0.8, gross_margin=0.8),
                "MID": full,
                "LOW": self._measure(free_cash_flow_margin=0.1, operating_margin=0.1,
                                     net_margin=0.1, gross_margin=0.1),
            },
            self.COMPONENTS,
        )

        partial, complete = result["TOP_PARTIAL"], result["TOP_FULL"]
        self.assertLess(partial.component_coverage, 1.0)
        self.assertEqual(complete.component_coverage, 1.0)
        # Both top the components they report, but the partial one claims less.
        self.assertLess(partial.score, complete.score)
        self.assertIn("shrunk toward neutral", partial.note)

    def test_coverage_below_the_floor_refuses_to_score(self):
        result = normalize_composite_cross_section(
            {
                "THIN": self._measure(net_margin=0.9),
                "A": self._measure(free_cash_flow_margin=0.5, operating_margin=0.5,
                                   net_margin=0.5, gross_margin=0.5),
                "B": self._measure(free_cash_flow_margin=0.1, operating_margin=0.1,
                                   net_margin=0.1, gross_margin=0.1),
                "C": self._measure(free_cash_flow_margin=0.3, operating_margin=0.3,
                                   net_margin=0.3, gross_margin=0.3),
            },
            self.COMPONENTS,
        )

        # net_margin alone is 20% of the weight, below the 50% floor.
        self.assertIsNone(result["THIN"].score)
        self.assertIn("below the", result["THIN"].note)
        self.assertIsNotNone(result["A"].score)

    def test_a_component_with_too_few_observations_is_skipped_not_guessed(self):
        result = normalize_composite_cross_section(
            {
                "A": self._measure(free_cash_flow_margin=0.5, operating_margin=0.5,
                                   net_margin=0.5, gross_margin=0.9),
                "B": self._measure(free_cash_flow_margin=0.1, operating_margin=0.1,
                                   net_margin=0.1),
                "C": self._measure(free_cash_flow_margin=0.9, operating_margin=0.9,
                                   net_margin=0.9),
            },
            self.COMPONENTS,
        )

        # Only one company reports gross_margin, so that component cannot be ranked at all.
        self.assertNotIn("gross_margin", result["A"].component_scores)
        self.assertEqual(result["A"].component_coverage, 0.9)

    def test_quality_dimension_reports_components_for_normalisation(self):
        measurement = QualityDimension().measure(
            company("A", revenue=1000.0, gross_profit=500.0, operating_income=300.0,
                    net_income=200.0, free_cash_flow=100.0),
            PeerGroup("A"),
        )

        self.assertEqual(set(measurement.components), {spec.name for spec in self.COMPONENTS})
        self.assertAlmostEqual(measurement.components["free_cash_flow_margin"], 0.1)
