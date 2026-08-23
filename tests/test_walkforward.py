import json
import unittest
from dataclasses import replace

from market_analyzer.backtest.walkforward import run_walk_forward_panel
from market_analyzer.data.providers import ProviderError
from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod
from market_analyzer.models.market import PricePoint, PriceSeries
from market_analyzer.reports.walkforward_json import (
    SCHEMA_VERSION,
    walk_forward_panel_to_json,
)


def company(symbol: str, quality: float) -> CompanySnapshot:
    return CompanySnapshot(
        profile=CompanyProfile(symbol=symbol),
        financials=FinancialStatement(
            annual=(
                FinancialStatementPeriod(
                    period="FY",
                    revenue=1000.0,
                    gross_profit=quality * 2.0,
                    operating_income=quality * 1.25,
                    net_income=quality,
                    free_cash_flow=quality * 1.1,
                ),
            )
        ),
    )


class WalkForwardTests(unittest.TestCase):
    def test_all_dates_are_frozen_before_any_outcome_and_failures_are_retained(self):
        log: list[str] = []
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
                log.append(f"analysis:{as_of}:{symbol}")
                return replace(company(symbol, values[symbol]), point_in_time_as_of=as_of)

        class Prices:
            def get_price_series(self, symbol, start, end):
                log.append(f"price:{start}:{symbol}")
                if symbol == "TGT" and start == "2021-01-01":
                    raise ProviderError("deliberate missing outcome")
                outcome = 0.0 if symbol == "SPY" else (0.2 if symbol == "QCOM" else -0.2)
                return PriceSeries(
                    symbol=symbol,
                    points=(
                        PricePoint(date=start, close=100.0),
                        PricePoint(date=end, close=100.0 * (1 + outcome)),
                    ),
                )

        panel = run_walk_forward_panel(
            symbols=("QCOM", "TGT"),
            as_of_dates=("2020-01-01", "2021-01-01"),
            horizon_days=365,
            analysis_provider=Fundamentals(),
            price_provider=Prices(),
        )

        first_price = next(index for index, entry in enumerate(log) if entry.startswith("price:"))
        self.assertTrue(all(entry.startswith("analysis:") for entry in log[:first_price]))
        self.assertTrue(any("analysis:2021-01-01" in entry for entry in log[:first_price]))
        self.assertEqual(panel.summary["observation_count"], 4)
        self.assertEqual(panel.summary["evaluated_observation_count"], 3)
        self.assertEqual(len(panel.batches[1].cases), 2)
        self.assertIsNotNone(panel.batches[1].cases[1].evaluation_error)

        payload = json.loads(walk_forward_panel_to_json(panel))
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(len(payload["periods"]), 2)
        self.assertIn("before any forward outcome", payload["experiment"]["leakage_boundary"])

    def test_overlapping_dates_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "overlapping"):
            run_walk_forward_panel(
                symbols=("QCOM",),
                as_of_dates=("2020-01-01", "2020-06-01"),
                horizon_days=365,
                analysis_provider=object(),
                price_provider=object(),
            )


if __name__ == "__main__":
    unittest.main()
