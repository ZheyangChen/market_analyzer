import json
import unittest
from dataclasses import replace

from market_analyzer.analysis.scoring import classify_valuation
from market_analyzer.analysis.valuation_multiples import simple_peer_pe_valuation
from market_analyzer.config import AnalyzerConfig
from market_analyzer.data.nasdaq import parse_nasdaq_financials
from market_analyzer.data.providers import ProviderError, StaticDataProvider
from market_analyzer.data.sec import PriceOverlayProvider, parse_sec_company_facts
from market_analyzer.data.yahoo import (
    YahooFinanceError,
    parse_yahoo_chart_payload,
    parse_yahoo_quote_payload,
)
from market_analyzer.examples import demo_snapshots
from market_analyzer.models.analysis import ValuationLabel
from market_analyzer.models.company import CompanyProfile, CompanySnapshot, PeerGroup
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod
from market_analyzer.models.valuation import ValuationRange
from market_analyzer.pipeline import AnalysisPipeline
from market_analyzer.reports import report_to_json, report_to_markdown
from market_analyzer.validation import cross_validate_snapshots


class MarketAnalyzerTests(unittest.TestCase):
    def test_pipeline_runs_with_static_provider_and_peers(self):
        pipeline = AnalysisPipeline(provider=StaticDataProvider(demo_snapshots()))
        report = pipeline.run(AnalyzerConfig(base_symbol="AAPL", peers=("MSFT", "GOOGL")))

        self.assertEqual(report.symbol, "AAPL")
        self.assertEqual(report.label, ValuationLabel.FAIRLY_VALUED)
        self.assertGreaterEqual(len(report.findings), 3)
        self.assertIsNotNone(report.valuation_range)
        self.assertEqual(report.valuation_range.base, 188.5)

    def test_markdown_report_contains_findings_and_valuation(self):
        pipeline = AnalysisPipeline(provider=StaticDataProvider(demo_snapshots()))
        report = pipeline.run(AnalyzerConfig(base_symbol="AAPL", peers=("MSFT", "GOOGL")))

        markdown = report_to_markdown(report)

        self.assertIn("# AAPL Market Analyzer Report", markdown)
        self.assertIn("## Company Snapshot", markdown)
        self.assertIn("## Key Findings", markdown)
        self.assertIn("## Valuation Range", markdown)

    def test_json_report_is_machine_readable(self):
        pipeline = AnalysisPipeline(provider=StaticDataProvider(demo_snapshots()))
        report = pipeline.run(AnalyzerConfig(base_symbol="AAPL", peers=("MSFT", "GOOGL")))

        payload = json.loads(report_to_json(report))

        self.assertEqual(payload["symbol"], "AAPL")
        self.assertEqual(payload["label"], "fairly valued")

    def test_parse_yahoo_quote_payload(self):
        payload = json.dumps(
            {
                "quoteResponse": {
                    "result": [
                        {
                            "symbol": "AAPL",
                            "longName": "Apple Inc.",
                            "currency": "USD",
                            "fullExchangeName": "NasdaqGS",
                            "regularMarketPrice": 195.5,
                            "marketCap": 3_000_000_000_000,
                            "trailingPE": 29.2,
                            "forwardPE": 25.4,
                            "priceToSalesTrailing12Months": 7.3,
                            "priceToBook": 45.0,
                            "enterpriseToEbitda": 22.0,
                            "trailingPegRatio": 2.1,
                            "dividendYield": 0.005,
                            "epsTrailingTwelveMonths": 6.7,
                        }
                    ]
                }
            }
        )

        snapshot = parse_yahoo_quote_payload(payload)

        self.assertEqual(snapshot.symbol, "AAPL")
        self.assertEqual(snapshot.profile.name, "Apple Inc.")
        self.assertEqual(snapshot.market_price, 195.5)
        self.assertEqual(snapshot.financials.latest_annual().diluted_eps, 6.7)

    def test_parse_yahoo_quote_payload_rejects_empty_result(self):
        with self.assertRaises(YahooFinanceError):
            parse_yahoo_quote_payload('{"quoteResponse":{"result":[]}}', "BAD")

    def test_parse_yahoo_chart_payload(self):
        payload = json.dumps(
            {
                "chart": {
                    "result": [
                        {
                            "meta": {
                                "symbol": "AAPL",
                                "currency": "USD",
                                "exchangeName": "NMS",
                                "regularMarketPrice": 195.5,
                            }
                        }
                    ],
                    "error": None,
                }
            }
        )

        snapshot = parse_yahoo_chart_payload(payload, "AAPL")

        self.assertEqual(snapshot.symbol, "AAPL")
        self.assertEqual(snapshot.market_price, 195.5)
        self.assertEqual(snapshot.profile.exchange, "NMS")

    def test_parse_sec_company_facts(self):
        payload = {
            "entityName": "Example Inc.",
            "facts": {
                "us-gaap": {
                    "RevenueFromContractWithCustomerExcludingAssessedTax": {
                        "units": {
                            "USD": [
                                {
                                    "fy": 2025,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2026-01-31",
                                    "start": "2025-01-01",
                                    "end": "2025-12-31",
                                    "val": 1000,
                                }
                            ]
                        }
                    },
                    "GrossProfit": {
                        "units": {
                            "USD": [
                                {
                                    "fy": 2025,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2026-01-31",
                                    "start": "2025-01-01",
                                    "end": "2025-12-31",
                                    "val": 600,
                                }
                            ]
                        }
                    },
                    "NetIncomeLoss": {
                        "units": {
                            "USD": [
                                {
                                    "fy": 2025,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2026-01-31",
                                    "start": "2025-01-01",
                                    "end": "2025-12-31",
                                    "val": 250,
                                }
                            ]
                        }
                    },
                    "NetCashProvidedByUsedInOperatingActivities": {
                        "units": {
                            "USD": [
                                {
                                    "fy": 2025,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2026-01-31",
                                    "start": "2025-01-01",
                                    "end": "2025-12-31",
                                    "val": 300,
                                }
                            ]
                        }
                    },
                    "PaymentsToAcquirePropertyPlantAndEquipment": {
                        "units": {
                            "USD": [
                                {
                                    "fy": 2025,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2026-01-31",
                                    "start": "2025-01-01",
                                    "end": "2025-12-31",
                                    "val": 50,
                                }
                            ]
                        }
                    },
                },
                "dei": {
                    "EntityCommonStockSharesOutstanding": {
                        "units": {
                            "shares": [
                                {
                                    "fy": 2025,
                                    "fp": "FY",
                                    "form": "10-K",
                                    "filed": "2026-01-31",
                                    "end": "2025-12-31",
                                    "val": 100,
                                }
                            ]
                        }
                    }
                },
            },
        }

        snapshot = parse_sec_company_facts(payload, symbol="EXM")
        latest = snapshot.financials.latest_annual()

        self.assertEqual(snapshot.profile.name, "Example Inc.")
        self.assertEqual(latest.revenue, 1000)
        self.assertEqual(latest.gross_profit, 600)
        self.assertEqual(latest.free_cash_flow, 250)
        self.assertEqual(latest.shares_outstanding, 100)
        self.assertEqual(latest.start_date, "2025-01-01")
        self.assertEqual(latest.end_date, "2025-12-31")

    def test_parse_nasdaq_financials(self):
        payload = {
            "data": {
                "incomeStatementTable": {
                    "headers": {"value1": "Period Ending:", "value2": "9/27/2025"},
                    "rows": [
                        {"value1": "Total Revenue", "value2": "$416,161,000"},
                        {"value1": "Gross Profit", "value2": "$195,201,000"},
                        {"value1": "Operating Income", "value2": "$133,050,000"},
                        {"value1": "Net Income", "value2": "$112,010,000"},
                    ],
                },
                "balanceSheetTable": {
                    "headers": {"value1": "Period Ending:", "value2": "9/27/2025"},
                    "rows": [
                        {"value1": "Cash and Cash Equivalents", "value2": "$35,934,000"},
                        {
                            "value1": "Short-Term Debt / Current Portion of Long-Term Debt",
                            "value2": "$20,329,000",
                        },
                        {"value1": "Long-Term Debt", "value2": "$78,328,000"},
                        {"value1": "Total Equity", "value2": "$73,733,000"},
                    ],
                },
                "cashFlowTable": {
                    "headers": {"value1": "Period Ending:", "value2": "9/27/2025"},
                    "rows": [
                        {"value1": "Net Cash Flow-Operating", "value2": "$111,482,000"},
                        {"value1": "Capital Expenditures", "value2": "-$12,715,000"},
                    ],
                },
            }
        }

        snapshot = parse_nasdaq_financials(payload, "AAPL")
        latest = snapshot.financials.latest_annual()

        self.assertEqual(latest.revenue, 416_161_000_000)
        self.assertEqual(latest.free_cash_flow, 98_767_000_000)
        self.assertEqual(latest.total_debt, 98_657_000_000)

    def test_cross_validate_snapshots_marks_large_difference(self):
        primary = StaticDataProvider(demo_snapshots()).get_company_snapshot("AAPL")
        secondary = StaticDataProvider(demo_snapshots()).get_company_snapshot("MSFT")

        report = cross_validate_snapshots("AAPL", primary, secondary)

        self.assertGreater(report.warning_count(), 0)


def _revenue_facts(entries: list[dict[str, object]]) -> dict[str, object]:
    return {
        "facts": {
            "us-gaap": {
                "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": entries}}
            }
        }
    }


class SecPeriodSelectionTests(unittest.TestCase):
    """A 10-Q reports the discrete quarter and the cumulative year-to-date figure with
    identical fy/fp/end/filed. Only period length distinguishes them."""

    def test_quarterly_prefers_discrete_quarter_over_cumulative_ytd(self):
        payload = _revenue_facts(
            [
                # Cumulative six-month figure — must be rejected despite being larger.
                {
                    "fy": 2026, "fp": "Q2", "form": "10-Q", "filed": "2026-05-01",
                    "start": "2025-09-28", "end": "2026-03-28", "val": 254_940,
                },
                # Discrete three-month figure — the correct answer.
                {
                    "fy": 2026, "fp": "Q2", "form": "10-Q", "filed": "2026-05-01",
                    "start": "2025-12-28", "end": "2026-03-28", "val": 111_184,
                },
            ]
        )

        snapshot = parse_sec_company_facts(payload, symbol="EXM")
        quarters = snapshot.financials.quarterly

        self.assertEqual(len(quarters), 1)
        self.assertEqual(quarters[0].period, "2026 Q2")
        self.assertEqual(quarters[0].revenue, 111_184)

    def test_annual_prefers_latest_year_end_among_comparatives(self):
        # A 10-K restates two prior years under the same fy/fp/form.
        payload = _revenue_facts(
            [
                {
                    "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2025-10-31",
                    "start": "2023-10-01", "end": "2024-09-28", "val": 391_035,
                },
                {
                    "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2025-10-31",
                    "start": "2024-09-29", "end": "2025-09-27", "val": 416_161,
                },
            ]
        )

        snapshot = parse_sec_company_facts(payload, symbol="EXM")

        self.assertEqual(snapshot.financials.latest_annual().revenue, 416_161)

    def test_annual_rejects_a_cumulative_quarter_masquerading_as_full_year(self):
        payload = _revenue_facts(
            [
                {
                    "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2025-10-31",
                    "start": "2025-06-29", "end": "2025-09-27", "val": 99_999,
                }
            ]
        )

        snapshot = parse_sec_company_facts(payload, symbol="EXM")

        # Periods are discovered from the dates facts actually cover, so a 90-day span never
        # becomes an annual period in the first place.
        self.assertEqual(snapshot.financials.annual, ())
        self.assertIsNone(snapshot.financials.latest_annual())

    def test_quarterly_cash_flow_is_derived_by_differencing_year_to_date_filings(self):
        # SEC 10-Q cash-flow statements are cumulative, so no discrete 3-month fact exists.
        payload = {
            "facts": {
                "us-gaap": {
                    # Revenue supplies the quarter keys and is filed discretely.
                    "RevenueFromContractWithCustomerExcludingAssessedTax": {
                        "units": {"USD": [
                            {"fy": 2026, "fp": "Q1", "form": "10-Q", "filed": "2026-01-30",
                             "start": "2025-09-28", "end": "2025-12-27", "val": 143_756},
                            {"fy": 2026, "fp": "Q2", "form": "10-Q", "filed": "2026-05-01",
                             "start": "2025-12-28", "end": "2026-03-28", "val": 111_184},
                        ]}
                    },
                    "NetCashProvidedByUsedInOperatingActivities": {
                        "units": {"USD": [
                            # Q1 year-to-date == the discrete quarter.
                            {"fy": 2026, "fp": "Q1", "form": "10-Q", "filed": "2026-01-30",
                             "start": "2025-09-28", "end": "2025-12-27", "val": 60_000},
                            # Q2 is a cumulative six-month figure.
                            {"fy": 2026, "fp": "Q2", "form": "10-Q", "filed": "2026-05-01",
                             "start": "2025-09-28", "end": "2026-03-28", "val": 95_000},
                        ]}
                    },
                    "PaymentsToAcquirePropertyPlantAndEquipment": {
                        "units": {"USD": [
                            {"fy": 2026, "fp": "Q1", "form": "10-Q", "filed": "2026-01-30",
                             "start": "2025-09-28", "end": "2025-12-27", "val": 5_000},
                            {"fy": 2026, "fp": "Q2", "form": "10-Q", "filed": "2026-05-01",
                             "start": "2025-09-28", "end": "2026-03-28", "val": 9_000},
                        ]}
                    },
                }
            }
        }

        quarters = {p.period: p for p in parse_sec_company_facts(payload, "EXM").financials.quarterly}

        # Q1: 60_000 - 5_000. Q2 derived: (95_000 - 9_000) - 55_000.
        self.assertEqual(quarters["2026 Q1"].free_cash_flow, 55_000)
        self.assertEqual(quarters["2026 Q2"].free_cash_flow, 31_000)
        # Derived quarters must reconcile to the reported year-to-date total.
        self.assertEqual(
            quarters["2026 Q1"].free_cash_flow + quarters["2026 Q2"].free_cash_flow,
            95_000 - 9_000,
        )

    def test_derived_quarterly_cash_flow_is_disclosed(self):
        payload = _revenue_facts(
            [{"fy": 2026, "fp": "Q1", "form": "10-Q", "filed": "2026-01-30",
              "start": "2025-09-28", "end": "2025-12-27", "val": 100}]
        )

        notes = " ".join(parse_sec_company_facts(payload, "EXM").source_notes)

        self.assertIn("derived by differencing consecutive year-to-date", notes)

    def test_quarter_without_a_prior_year_to_date_figure_stays_missing(self):
        # Only the cumulative Q2 figure exists, so the discrete quarter is unrecoverable.
        payload = {
            "facts": {
                "us-gaap": {
                    "RevenueFromContractWithCustomerExcludingAssessedTax": {
                        "units": {"USD": [
                            {"fy": 2026, "fp": "Q2", "form": "10-Q", "filed": "2026-05-01",
                             "start": "2025-09-28", "end": "2026-03-28", "val": 254_940},
                        ]}
                    }
                }
            }
        }

        quarters = parse_sec_company_facts(payload, "EXM").financials.quarterly

        # A 181-day cumulative span is neither a quarter nor a year, so no quarterly period is
        # reported. Inventing one and leaving every field null would imply the quarter was
        # observed and empty, rather than never observed at all.
        self.assertEqual(quarters, ())

    def test_instantaneous_balance_sheet_facts_are_not_filtered_by_duration(self):
        payload = {
            "facts": {
                "us-gaap": {
                    "RevenueFromContractWithCustomerExcludingAssessedTax": {
                        "units": {"USD": [{
                            "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-01-31",
                            "start": "2025-01-01", "end": "2025-12-31", "val": 1000,
                        }]}
                    },
                    # No `start`: a point-in-time value that must still be picked up.
                    "StockholdersEquity": {
                        "units": {"USD": [{
                            "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-01-31",
                            "end": "2025-12-31", "val": 500,
                        }]}
                    },
                }
            }
        }

        snapshot = parse_sec_company_facts(payload, symbol="EXM")

        self.assertEqual(snapshot.financials.latest_annual().shareholders_equity, 500)


class ValuationGuardTests(unittest.TestCase):
    @staticmethod
    def _group(eps: float | None, peer_pes: tuple[float, ...], price: float = 50.0) -> PeerGroup:
        def snapshot(symbol: str, **kwargs: object) -> CompanySnapshot:
            return CompanySnapshot(profile=CompanyProfile(symbol=symbol), **kwargs)

        base = snapshot(
            "BASE",
            market_price=price,
            financials=FinancialStatement(
                annual=(FinancialStatementPeriod(period="FY", diluted_eps=eps),)
            ),
        )
        peers = tuple(snapshot(f"P{i}", trailing_pe=pe) for i, pe in enumerate(peer_pes))
        return PeerGroup(base_symbol="BASE", companies=(base, *peers))

    def test_no_valuation_for_negative_earnings(self):
        self.assertIsNone(simple_peer_pe_valuation(self._group(-2.0, (20.0, 30.0))))

    def test_no_valuation_for_near_zero_earnings(self):
        self.assertIsNone(simple_peer_pe_valuation(self._group(0.001, (20.0, 30.0))))

    def test_loss_making_company_is_not_labelled_undervalued(self):
        group = self._group(-2.0, (20.0, 30.0))
        valuation = simple_peer_pe_valuation(group)

        label, _, _ = classify_valuation(group.base_company(), valuation, ())

        self.assertEqual(label, ValuationLabel.INSUFFICIENT_DATA)

    def test_negative_peer_multiples_are_excluded_from_the_range(self):
        valuation = simple_peer_pe_valuation(self._group(5.0, (-15.0, 20.0, 30.0)))

        self.assertEqual(valuation.low, 100.0)
        self.assertEqual(valuation.high, 150.0)

    def test_valuation_range_is_ordered_low_to_high(self):
        valuation = simple_peer_pe_valuation(self._group(5.0, (20.0, 25.0, 30.0)))

        self.assertLessEqual(valuation.low, valuation.base)
        self.assertLessEqual(valuation.base, valuation.high)

    def test_non_positive_fair_value_cannot_produce_a_label(self):
        company = CompanySnapshot(profile=CompanyProfile(symbol="X"), market_price=50.0)

        for base in (0.0, -50.0):
            with self.subTest(base=base):
                label, confidence, _ = classify_valuation(
                    company, ValuationRange(low=None, base=base, high=None), ()
                )

                self.assertEqual(label, ValuationLabel.INSUFFICIENT_DATA)
                self.assertEqual(confidence, "low")


class PriceOverlayTests(unittest.TestCase):
    FUNDAMENTALS = CompanySnapshot(
        profile=CompanyProfile(symbol="EXM", name="Example"),
        financials=FinancialStatement(
            annual=(
                FinancialStatementPeriod(
                    period="2025 FY",
                    fiscal_year=2025,
                    revenue=1000.0,
                    diluted_eps=10.0,
                    shareholders_equity=500.0,
                    shares_outstanding=100.0,
                ),
            )
        ),
        source_notes=("SEC.",),
    )

    def _overlay(
        self,
        price: CompanySnapshot | None,
        error: Exception | None = None,
        as_of: str | None = None,
    ):
        fundamentals = (
            replace(self.FUNDAMENTALS, point_in_time_as_of=as_of)
            if as_of is not None
            else self.FUNDAMENTALS
        )

        class Fundamentals:
            def get_company_snapshot(
                self, symbol: str, as_of: str | None = None
            ) -> CompanySnapshot:
                return fundamentals

        class Price:
            def get_company_snapshot(
                self, symbol: str, as_of: str | None = None
            ) -> CompanySnapshot:
                if error is not None:
                    raise error
                return price

        return PriceOverlayProvider(Fundamentals(), Price()).get_company_snapshot(
            "EXM", as_of=as_of
        )

    def test_market_multiples_from_the_price_provider_are_preserved(self):
        price = CompanySnapshot(
            profile=CompanyProfile(symbol="EXM"),
            market_price=200.0,
            market_cap=20_000.0,
            enterprise_value=21_000.0,
            trailing_pe=18.0,
            forward_pe=15.0,
            ev_to_ebitda=12.0,
            peg_ratio=1.4,
            dividend_yield=0.0,
        )

        merged = self._overlay(price)

        self.assertEqual(merged.enterprise_value, 21_000.0)
        self.assertEqual(merged.forward_pe, 15.0)
        self.assertEqual(merged.ev_to_ebitda, 12.0)
        self.assertEqual(merged.peg_ratio, 1.4)
        # A real trailing P/E must win over one derived from last-year earnings.
        self.assertEqual(merged.trailing_pe, 18.0)
        self.assertEqual(merged.market_cap, 20_000.0)
        # 0.0 is a real dividend yield, not a missing value.
        self.assertEqual(merged.dividend_yield, 0.0)

    def test_missing_multiples_are_derived_and_disclosed(self):
        price = CompanySnapshot(profile=CompanyProfile(symbol="EXM"), market_price=200.0)

        merged = self._overlay(price)
        notes = " ".join(merged.source_notes)

        self.assertEqual(merged.trailing_pe, 20.0)
        self.assertEqual(merged.market_cap, 20_000.0)
        self.assertIn("not trailing twelve months", notes)
        self.assertIn("Market cap derived", notes)

    def test_provider_failure_keeps_fundamentals_and_notes_the_gap(self):
        merged = self._overlay(None, error=ProviderError("HTTP 401"))

        self.assertIsNone(merged.market_price)
        self.assertIsNotNone(merged.financials)
        self.assertIn("Price overlay unavailable", merged.source_notes[-1])

    def test_programming_errors_are_not_swallowed_as_missing_prices(self):
        with self.assertRaises(AttributeError):
            self._overlay(None, error=AttributeError("bug in provider"))

    def test_historical_adjusted_price_is_not_mixed_with_unadjusted_sec_per_share_data(self):
        price = CompanySnapshot(
            profile=CompanyProfile(symbol="EXM"),
            market_price=20.0,
            market_price_basis="historical split-and-dividend-adjusted close",
            point_in_time_as_of="2023-01-01",
        )

        merged = self._overlay(price, as_of="2023-01-01")

        self.assertIsNone(merged.market_cap)
        self.assertIsNone(merged.trailing_pe)
        self.assertIsNone(merged.price_to_sales)
        self.assertIn("pre-split basis", " ".join(merged.source_notes))


if __name__ == "__main__":
    unittest.main()
