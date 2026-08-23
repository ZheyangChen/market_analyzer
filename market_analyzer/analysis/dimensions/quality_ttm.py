from __future__ import annotations

from market_analyzer.analysis.dimensions.quality import QualityDimension, _ratio
from market_analyzer.models.company import CompanySnapshot, PeerGroup
from market_analyzer.models.dimensions import DimensionMeasurement


class TtmQualityDimension:
    """Margin quality measured on the freshest defensible trailing year.

    This is a challenger to the frozen annual-margin baseline, not a replacement for it. Using
    the same components isolates whether fresher, period-aligned fundamentals improve the signal
    before profitability trend or additional dimensions are introduced.
    """

    name = "quality_ttm"
    higher_is_better = True
    COMPONENTS = QualityDimension.COMPONENTS

    def measure(self, company: CompanySnapshot, peer_group: PeerGroup) -> DimensionMeasurement:
        statement = company.financials
        period = statement.trailing_twelve_months() if statement else None
        if period is None or not period.revenue:
            return DimensionMeasurement(
                dimension=self.name,
                raw_value=None,
                note="no complete comparable TTM revenue, so margins cannot be computed",
            )

        margins = {
            "gross_margin": _ratio(period.gross_profit, period.revenue),
            "operating_margin": _ratio(period.operating_income, period.revenue),
            "net_margin": _ratio(period.net_income, period.revenue),
            "free_cash_flow_margin": _ratio(period.free_cash_flow, period.revenue),
        }
        present = {name: value for name, value in margins.items() if value is not None}
        if not present:
            return DimensionMeasurement(
                dimension=self.name,
                raw_value=None,
                inputs={**margins, "period": period.period},
                note="TTM revenue present but no margin component available",
                components=dict(margins),
            )

        weights = {spec.name: spec.weight for spec in self.COMPONENTS}
        covered = sum(weights[name] for name in present)
        raw_value = sum(weights[name] * value for name, value in present.items()) / covered

        notes = []
        if not period.period.startswith("TTM through"):
            notes.append("no newer comparable quarter; latest fiscal year used")
        if len(present) < len(margins):
            missing = sorted(set(margins) - set(present))
            notes.append(f"missing {', '.join(missing)}")

        return DimensionMeasurement(
            dimension=self.name,
            raw_value=raw_value,
            inputs={**margins, "period": period.period},
            note="; ".join(notes),
            components=dict(margins),
        )
