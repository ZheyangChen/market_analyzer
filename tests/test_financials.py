import unittest

from market_analyzer.models.financials import (
    FinancialStatement,
    FinancialStatementPeriod,
)


def period(label: str, fiscal_year: int, revenue: float | None, **values):
    return FinancialStatementPeriod(
        period=label,
        fiscal_year=fiscal_year,
        revenue=revenue,
        **values,
    )


class TrailingTwelveMonthsTests(unittest.TestCase):
    def test_builds_ttm_flows_and_uses_latest_quarter_balance_sheet(self):
        statement = FinancialStatement(
            annual=(
                period(
                    "2023 FY",
                    2023,
                    1000.0,
                    operating_income=200.0,
                    free_cash_flow=150.0,
                    cash=80.0,
                    total_debt=120.0,
                ),
            ),
            quarterly=(
                period(
                    "2024 Q2",
                    2024,
                    320.0,
                    operating_income=80.0,
                    free_cash_flow=55.0,
                    cash=110.0,
                    total_debt=90.0,
                ),
                period(
                    "2024 Q1",
                    2024,
                    280.0,
                    operating_income=65.0,
                    free_cash_flow=45.0,
                    cash=100.0,
                    total_debt=100.0,
                ),
                period(
                    "2023 Q2",
                    2023,
                    240.0,
                    operating_income=45.0,
                    free_cash_flow=30.0,
                ),
                period(
                    "2023 Q1",
                    2023,
                    220.0,
                    operating_income=40.0,
                    free_cash_flow=25.0,
                ),
            ),
        )

        result = statement.trailing_twelve_months()

        self.assertEqual(result.period, "TTM through 2024 Q2")
        self.assertEqual(result.revenue, 1140.0)
        self.assertEqual(result.operating_income, 260.0)
        self.assertEqual(result.free_cash_flow, 195.0)
        self.assertEqual(result.cash, 110.0)
        self.assertEqual(result.total_debt, 90.0)

    def test_missing_comparable_quarter_refuses_to_construct_ttm(self):
        statement = FinancialStatement(
            annual=(period("2023 FY", 2023, 1000.0),),
            quarterly=(
                period("2024 Q2", 2024, 320.0),
                period("2024 Q1", 2024, 280.0),
                period("2023 Q1", 2023, 220.0),
            ),
        )

        self.assertIsNone(statement.trailing_twelve_months())

    def test_missing_one_flow_does_not_invalidate_other_ttm_flows(self):
        statement = FinancialStatement(
            annual=(
                period("2023 FY", 2023, 1000.0, operating_income=200.0),
            ),
            quarterly=(
                period("2024 Q1", 2024, 280.0, operating_income=None),
                period("2023 Q1", 2023, 220.0, operating_income=40.0),
            ),
        )

        result = statement.trailing_twelve_months()

        self.assertEqual(result.revenue, 1060.0)
        self.assertIsNone(result.operating_income)

    def test_latest_annual_is_used_when_no_newer_quarter_exists(self):
        annual = period("2023 FY", 2023, 1000.0)
        statement = FinancialStatement(annual=(annual,))

        self.assertIs(statement.trailing_twelve_months(), annual)

    def test_fiscal_year_gap_refuses_to_mix_noncomparable_periods(self):
        statement = FinancialStatement(
            annual=(period("2022 FY", 2022, 1000.0),),
            quarterly=(
                period("2024 Q1", 2024, 300.0),
                period("2022 Q1", 2022, 200.0),
            ),
        )

        self.assertIsNone(statement.trailing_twelve_months())

    def test_economic_dates_override_inconsistent_fiscal_labels(self):
        statement = FinancialStatement(
            annual=(
                period(
                    "2021 FY",
                    2021,
                    1000.0,
                    start_date="2021-01-31",
                    end_date="2022-01-29",
                ),
            ),
            quarterly=(
                period(
                    "2023 Q3",
                    2023,
                    300.0,
                    start_date="2022-07-31",
                    end_date="2022-10-29",
                ),
                period(
                    "2022 Q2",
                    2022,
                    280.0,
                    start_date="2022-05-01",
                    end_date="2022-07-30",
                ),
                period(
                    "2022 Q1",
                    2022,
                    260.0,
                    start_date="2022-01-30",
                    end_date="2022-04-30",
                ),
                period(
                    "2021 Q3",
                    2021,
                    250.0,
                    start_date="2021-08-01",
                    end_date="2021-10-30",
                ),
                period(
                    "2021 Q4",
                    2021,
                    280.0,
                    start_date="2021-10-31",
                    end_date="2022-01-29",
                ),
                period(
                    "2021 Q2",
                    2021,
                    240.0,
                    start_date="2021-05-02",
                    end_date="2021-07-31",
                ),
                period(
                    "2021 Q1",
                    2021,
                    230.0,
                    start_date="2021-01-31",
                    end_date="2021-05-01",
                ),
            ),
        )

        result = statement.trailing_twelve_months()

        self.assertEqual(result.period, "TTM through 2022-10-29")
        self.assertEqual(result.revenue, 1120.0)

    def test_invalid_economic_dates_do_not_fall_back_to_fiscal_labels(self):
        statement = FinancialStatement(
            annual=(
                period(
                    "2023 FY",
                    2023,
                    1000.0,
                    end_date="2023-12-31",
                ),
            ),
            quarterly=(
                period(
                    "2024 Q1",
                    2024,
                    300.0,
                    start_date="2024-02-15",
                    end_date="2024-05-15",
                ),
                period(
                    "2023 Q1",
                    2023,
                    250.0,
                    start_date="2023-01-01",
                    end_date="2023-03-31",
                ),
            ),
        )

        self.assertIsNone(statement.trailing_twelve_months())


if __name__ == "__main__":
    unittest.main()
