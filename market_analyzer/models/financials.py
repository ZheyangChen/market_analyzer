from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class FinancialStatementPeriod:
    period: str
    fiscal_year: int | None = None
    start_date: str | None = None
    end_date: str | None = None
    revenue: float | None = None
    gross_profit: float | None = None
    operating_income: float | None = None
    net_income: float | None = None
    diluted_eps: float | None = None
    free_cash_flow: float | None = None
    cash: float | None = None
    total_debt: float | None = None
    shareholders_equity: float | None = None
    shares_outstanding: float | None = None


@dataclass(frozen=True)
class FinancialStatement:
    annual: tuple[FinancialStatementPeriod, ...] = ()
    quarterly: tuple[FinancialStatementPeriod, ...] = ()

    def latest_annual(self) -> FinancialStatementPeriod | None:
        return self.annual[0] if self.annual else None

    def trailing_twelve_months(self) -> FinancialStatementPeriod | None:
        """Return a conservative TTM period from the latest point-in-time statement.

        SEC 10-Q cash-flow statements are year-to-date, but the provider normalizes them into
        discrete quarters before they reach this model. A current TTM flow is therefore:

            latest fiscal year + current fiscal-year quarters - prior-year matching quarters

        Every quarter in the comparable sequence must exist for a flow to be returned. Missing
        data stays missing rather than silently mixing periods. Balance-sheet values are
        point-in-time observations and come from the latest current quarter.
        """
        annual = self.latest_annual()
        if annual is None:
            return None
        has_economic_dates = _as_date(annual.end_date) is not None and any(
            _as_date(period.start_date) is not None
            and _as_date(period.end_date) is not None
            for period in self.quarterly
        )
        if has_economic_dates:
            date_aligned = _date_aligned_quarters(annual, self.quarterly)
            if date_aligned is None:
                return None
            current, comparable = date_aligned
            if not current:
                return annual
            return _build_ttm_period(annual, current, comparable)
        if annual.fiscal_year is None:
            return annual

        quarters = {
            key: period
            for period in self.quarterly
            for key in (_quarter_key(period),)
            if key is not None
        }
        current_years = sorted(
            {year for year, _ in quarters if year > annual.fiscal_year},
            reverse=True,
        )
        if not current_years:
            return annual

        current_year = current_years[0]
        if current_year != annual.fiscal_year + 1:
            return None
        current_indices = sorted(
            index for year, index in quarters if year == current_year
        )
        if not current_indices:
            return annual
        latest_index = current_indices[-1]
        expected_indices = tuple(range(1, latest_index + 1))
        if tuple(current_indices) != expected_indices or any(
            (annual.fiscal_year, index) not in quarters for index in expected_indices
        ):
            return None

        current_periods = tuple(quarters[(current_year, index)] for index in expected_indices)
        comparable_periods = tuple(
            quarters[(annual.fiscal_year, index)] for index in expected_indices
        )
        return _build_ttm_period(annual, current_periods, comparable_periods)


def _date_aligned_quarters(
    annual: FinancialStatementPeriod,
    quarters: tuple[FinancialStatementPeriod, ...],
) -> tuple[
    tuple[FinancialStatementPeriod, ...],
    tuple[FinancialStatementPeriod, ...],
] | None:
    """Align quarters by economic dates, ignoring unreliable SEC fiscal labels."""
    annual_end = _as_date(annual.end_date)
    dated = tuple(
        period
        for period in quarters
        if _as_date(period.start_date) is not None and _as_date(period.end_date) is not None
    )
    if annual_end is None or not dated:
        return None

    current = tuple(
        sorted(
            (period for period in dated if _as_date(period.end_date) > annual_end),
            key=lambda period: period.end_date,
        )
    )
    if not current:
        return (), ()
    # A 10-K should replace four post-annual quarters with a new annual period. More than three
    # means the statement set is internally inconsistent or the annual anchor is stale.
    if len(current) > 3 or not _contiguous(current, anchor=annual_end):
        return None

    prior = tuple(period for period in dated if _as_date(period.end_date) <= annual_end)
    matches: list[FinancialStatementPeriod] = []
    for current_period in current:
        current_end = _as_date(current_period.end_date)
        candidates = [
            period
            for period in prior
            if period not in matches
            and 330
            <= (current_end - _as_date(period.end_date)).days
            <= 400
        ]
        if not candidates:
            return None
        matches.append(
            min(
                candidates,
                key=lambda period: abs(
                    (current_end - _as_date(period.end_date)).days - 365
                ),
            )
        )
    comparable = tuple(matches)
    if not _contiguous(comparable):
        return None
    return current, comparable


def _contiguous(
    periods: tuple[FinancialStatementPeriod, ...],
    anchor: date | None = None,
) -> bool:
    previous_end = anchor
    for period in periods:
        start = _as_date(period.start_date)
        end = _as_date(period.end_date)
        if start is None or end is None or start > end:
            return False
        if previous_end is not None and not 0 <= (start - previous_end).days <= 10:
            return False
        previous_end = end
    return True


def _as_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _build_ttm_period(
    annual: FinancialStatementPeriod,
    current: tuple[FinancialStatementPeriod, ...],
    comparable: tuple[FinancialStatementPeriod, ...],
) -> FinancialStatementPeriod:
    latest_quarter = current[-1]
    basis = latest_quarter.end_date or latest_quarter.period
    return FinancialStatementPeriod(
        period=f"TTM through {basis}",
        fiscal_year=latest_quarter.fiscal_year,
        start_date=None,
        end_date=latest_quarter.end_date,
        revenue=_ttm_flow(annual.revenue, current, comparable, "revenue"),
        gross_profit=_ttm_flow(
            annual.gross_profit, current, comparable, "gross_profit"
        ),
        operating_income=_ttm_flow(
            annual.operating_income, current, comparable, "operating_income"
        ),
        net_income=_ttm_flow(annual.net_income, current, comparable, "net_income"),
        diluted_eps=_ttm_flow(annual.diluted_eps, current, comparable, "diluted_eps"),
        free_cash_flow=_ttm_flow(
            annual.free_cash_flow, current, comparable, "free_cash_flow"
        ),
        cash=latest_quarter.cash,
        total_debt=latest_quarter.total_debt,
        shareholders_equity=latest_quarter.shareholders_equity,
        shares_outstanding=latest_quarter.shares_outstanding,
    )


def _quarter_key(period: FinancialStatementPeriod) -> tuple[int, int] | None:
    if period.fiscal_year is None:
        return None
    suffix = period.period.rsplit(" ", 1)[-1]
    if len(suffix) != 2 or suffix[0] != "Q" or suffix[1] not in "1234":
        return None
    return period.fiscal_year, int(suffix[1])


def _ttm_flow(
    annual_value: float | None,
    current: tuple[FinancialStatementPeriod, ...],
    comparable: tuple[FinancialStatementPeriod, ...],
    field_name: str,
) -> float | None:
    current_values = tuple(getattr(period, field_name) for period in current)
    comparable_values = tuple(getattr(period, field_name) for period in comparable)
    if (
        annual_value is None
        or any(value is None for value in current_values)
        or any(value is None for value in comparable_values)
    ):
        return None
    return annual_value + sum(current_values) - sum(comparable_values)
