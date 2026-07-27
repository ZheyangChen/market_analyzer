import json
import unittest
from dataclasses import replace

from market_analyzer.backtest.diagnostic import run_diagnostic_batch
from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod
from market_analyzer.models.market import PricePoint, PriceSeries
from market_analyzer.reference_sets import references_for
from market_analyzer.reports.diagnostic_json import (
    SCHEMA_VERSION,
    diagnostic_batch_to_json,
)


def company(symbol: str, net_income: float) -> CompanySnapshot:
    return CompanySnapshot(
        profile=CompanyProfile(symbol=symbol),
        financials=FinancialStatement(
            annual=(
                FinancialStatementPeriod(
                    period="FY",
                    revenue=1000.0,
                    # Every quality component scales together, so the fixture clears the
                    # component-coverage floor while keeping a single knob for ordering.
                    gross_profit=net_income * 2.0,
                    operating_income=net_income * 1.25,
                    net_income=net_income,
                    free_cash_flow=net_income * 1.1,
                ),
            )
        ),
    )


class DiagnosticBatchTests(unittest.TestCase):
    def test_analysis_is_frozen_before_outcomes_and_summary_is_computed(self):
        log: list[str] = []
        values = {
            "NVDA": 500.0,
            "AMD": 100.0,
            "INTC": 200.0,
            "AVGO": 300.0,
            "QCOM": 400.0,
            "MSFT": 220.0,
            "GOOGL": 150.0,
            "ORCL": 100.0,
            "CRM": 200.0,
            "ADBE": 250.0,
            "META": 50.0,
            "SNAP": 100.0,
            "PINS": 125.0,
        }

        class Fundamentals:
            def get_company_snapshot(self, symbol, as_of=None):
                log.append(f"analysis:{symbol}")
                return replace(company(symbol, values[symbol]), point_in_time_as_of=as_of)

        returns = {"SPY": 0.10, "NVDA": 1.20, "MSFT": 0.50, "META": -0.10}

        class Prices:
            def get_price_series(self, symbol, start, end):
                log.append(f"price:{symbol}")
                return PriceSeries(
                    symbol=symbol,
                    points=(
                        PricePoint(date="2022-12-30", close=100.0),
                        PricePoint(date="2023-12-29", close=100.0 * (1 + returns[symbol])),
                    ),
                )

        batch = run_diagnostic_batch(
            symbols=("NVDA", "MSFT", "META"),
            as_of="2023-01-01",
            horizon_days=365,
            analysis_provider=Fundamentals(),
            price_provider=Prices(),
        )

        first_price = next(index for index, entry in enumerate(log) if entry.startswith("price:"))
        self.assertTrue(all(entry.startswith("analysis:") for entry in log[:first_price]))
        self.assertEqual(batch.summary["evaluated_count"], 3)
        self.assertAlmostEqual(batch.summary["score_excess_return_spearman"], 1.0)
        self.assertGreater(batch.summary["high_minus_low_mean_excess_return"], 0)
        self.assertTrue(all(case.analysis is batch.analysis for case in batch.cases))
        self.assertTrue(
            all(
                case.analysis.recommendation_for(case.symbol).candidate_count == 3
                for case in batch.cases
            )
        )

        payload = json.loads(diagnostic_batch_to_json(batch))
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(len(payload["rows"]), 3)
        self.assertIn("no tuning", payload["experiment"]["model_policy"].lower())
        self.assertIn("shared", payload["experiment"]["normalization_policy"].lower())
        self.assertEqual(payload["experiment"]["analysis_provider"], "Fundamentals")
        self.assertEqual(payload["experiment"]["outcome_provider"], "Prices")
        self.assertEqual(len(payload["shared_analysis"]["candidates"]), 3)
        self.assertNotIn("detailed_cases", payload)

    def test_candidates_are_ranked_in_one_shared_population(self):
        values = {
            "QCOM": 250.0,
            "AVGO": 500.0,
            "TXN": 400.0,
            "ADI": 300.0,
            "TGT": 60.0,
            "WMT": 50.0,
            "COST": 40.0,
            "KR": 30.0,
        }

        class Fundamentals:
            def get_company_snapshot(self, symbol, as_of=None):
                return replace(company(symbol, values[symbol]), point_in_time_as_of=as_of)

        class Prices:
            def get_price_series(self, symbol, start, end):
                outcome = {"SPY": 0.0, "QCOM": 0.2, "TGT": -0.2}[symbol]
                return PriceSeries(
                    symbol=symbol,
                    points=(
                        PricePoint(date="2022-12-30", close=100.0),
                        PricePoint(date="2023-12-29", close=100.0 * (1 + outcome)),
                    ),
                )

        batch = run_diagnostic_batch(
            symbols=("QCOM", "TGT"),
            as_of="2023-01-01",
            horizon_days=365,
            analysis_provider=Fundamentals(),
            price_provider=Prices(),
        )

        qcom = batch.analysis.recommendation_for("QCOM")
        target = batch.analysis.recommendation_for("TGT")
        self.assertGreater(qcom.expectation.expected_score, target.expectation.expected_score)
        self.assertEqual(qcom.candidate_count, 2)
        self.assertEqual(target.candidate_count, 2)
        self.assertEqual(
            qcom.expectation.dimension_scores[0].peer_count,
            target.expectation.dimension_scores[0].peer_count,
        )

    def test_every_default_test_symbol_has_a_reference_set(self):
        for symbol in (
            "NVDA",
            "MSFT",
            "META",
            "AVGO",
            "PFE",
            "CVS",
            "PYPL",
            "TGT",
            "WMT",
            "COST",
            "QCOM",
            "TXN",
        ):
            with self.subTest(symbol=symbol):
                self.assertGreaterEqual(len(references_for((symbol,))), 3)

    def test_reference_union_preserves_declared_candidate_order(self):
        self.assertEqual(
            references_for(("TGT", "QCOM")),
            ("WMT", "COST", "KR", "AVGO", "TXN", "ADI"),
        )


if __name__ == "__main__":
    unittest.main()
