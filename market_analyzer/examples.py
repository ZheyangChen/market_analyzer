from __future__ import annotations

from market_analyzer.models.company import CompanyProfile, CompanySnapshot
from market_analyzer.models.financials import FinancialStatement, FinancialStatementPeriod


def demo_snapshots() -> dict[str, CompanySnapshot]:
    """Return small fake-but-plausible snapshots for local smoke tests."""

    return {
        "AAPL": CompanySnapshot(
            profile=CompanyProfile(
                symbol="AAPL",
                name="Apple Inc.",
                sector="Technology",
                industry="Consumer Electronics",
            ),
            market_price=195.0,
            trailing_pe=29.0,
            forward_pe=25.0,
            price_to_sales=7.1,
            financials=FinancialStatement(
                annual=(
                    FinancialStatementPeriod(
                        period="FY2025",
                        fiscal_year=2025,
                        revenue=400_000_000_000,
                        gross_profit=180_000_000_000,
                        operating_income=120_000_000_000,
                        net_income=100_000_000_000,
                        diluted_eps=6.5,
                        free_cash_flow=95_000_000_000,
                    ),
                )
            ),
            source_notes=("Demo static data; replace with live provider before investment use.",),
        ),
        "MSFT": CompanySnapshot(
            profile=CompanyProfile(symbol="MSFT", name="Microsoft Corporation", sector="Technology"),
            market_price=440.0,
            trailing_pe=34.0,
            forward_pe=29.0,
            price_to_sales=12.0,
            financials=FinancialStatement(
                annual=(
                    FinancialStatementPeriod(
                        period="FY2025",
                        fiscal_year=2025,
                        revenue=270_000_000_000,
                        net_income=95_000_000_000,
                        diluted_eps=12.5,
                    ),
                )
            ),
            source_notes=("Demo static data; replace with live provider before investment use.",),
        ),
        "GOOGL": CompanySnapshot(
            profile=CompanyProfile(symbol="GOOGL", name="Alphabet Inc.", sector="Communication Services"),
            market_price=175.0,
            trailing_pe=24.0,
            forward_pe=21.0,
            price_to_sales=6.0,
            financials=FinancialStatement(
                annual=(
                    FinancialStatementPeriod(
                        period="FY2025",
                        fiscal_year=2025,
                        revenue=350_000_000_000,
                        net_income=95_000_000_000,
                        diluted_eps=7.3,
                    ),
                )
            ),
            source_notes=("Demo static data; replace with live provider before investment use.",),
        ),
    }
