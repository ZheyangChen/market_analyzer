from __future__ import annotations

from market_analyzer.models.analysis import AnalysisFinding
from market_analyzer.models.company import CompanySnapshot, PeerGroup


class ProfitabilityModule:
    name = "profitability"

    def analyze(self, peer_group: PeerGroup) -> tuple[AnalysisFinding, ...]:
        company = peer_group.base_company()
        if company is None:
            return ()

        period = company.financials.latest_annual() if company.financials else None
        if period is None or period.revenue in (None, 0):
            return (
                AnalysisFinding(
                    category=self.name,
                    title="Profitability data unavailable",
                    summary="No annual revenue data is available yet, so profitability cannot be scored.",
                ),
            )

        gross_margin = _ratio(period.gross_profit, period.revenue)
        operating_margin = _ratio(period.operating_income, period.revenue)
        net_margin = _ratio(period.net_income, period.revenue)
        fcf_margin = _ratio(period.free_cash_flow, period.revenue)

        score = _average(value for value in (gross_margin, operating_margin, net_margin, fcf_margin))
        return (
            AnalysisFinding(
                category=self.name,
                title="Profitability snapshot",
                summary="Latest annual margins summarize how efficiently the company turns revenue into profit and cash.",
                score=score,
                evidence={
                    "gross_margin": gross_margin,
                    "operating_margin": operating_margin,
                    "net_margin": net_margin,
                    "free_cash_flow_margin": fcf_margin,
                },
            ),
        )


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


def _average(values: object) -> float | None:
    numbers = [value for value in values if isinstance(value, int | float)]
    if not numbers:
        return None
    return sum(numbers) / len(numbers)
