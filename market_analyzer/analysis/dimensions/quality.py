from __future__ import annotations

from market_analyzer.models.company import CompanySnapshot, PeerGroup
from market_analyzer.models.dimensions import ComponentSpec, DimensionMeasurement


class QualityDimension:
    """How much profit and cash the business produces per unit of revenue.

    Deliberately the first dimension built: it is computable entirely from fundamentals already
    cached offline, and profitability/quality is among the better-supported effects in the
    empirical literature — unlike sentiment, which is attractive but weakly evidenced and hard to
    make point-in-time.

    This is a **composite** dimension. It reports each margin separately and lets the normaliser
    standardise them individually, because a company measured from two margins is not comparable
    with one measured from four if the margins are blended first.

    Free-cash-flow margin carries the most weight because cash is harder to manage than accounting
    earnings. Gross margin is included as a rough proxy for pricing power, at low weight because
    it is not comparable across business models — a distributor and a software firm have
    structurally different gross margins without either being higher quality.
    """

    name = "quality"
    higher_is_better = True

    COMPONENTS: tuple[ComponentSpec, ...] = (
        ComponentSpec("free_cash_flow_margin", weight=0.4),
        ComponentSpec("operating_margin", weight=0.3),
        ComponentSpec("net_margin", weight=0.2),
        ComponentSpec("gross_margin", weight=0.1),
    )

    def measure(self, company: CompanySnapshot, peer_group: PeerGroup) -> DimensionMeasurement:
        period = company.financials.latest_annual() if company.financials else None
        if period is None or not period.revenue:
            return DimensionMeasurement(
                dimension=self.name,
                raw_value=None,
                note="no annual revenue, so margins cannot be computed",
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
                note="revenue present but no margin component available",
                components=dict(margins),
            )

        # `raw_value` is a human-readable summary only. It is NOT what gets ranked — the
        # normaliser standardises each component separately — so its uneven basis across
        # companies is disclosed rather than silently compared.
        weights = {spec.name: spec.weight for spec in self.COMPONENTS}
        covered = sum(weights[name] for name in present)
        raw_value = sum(weights[name] * value for name, value in present.items()) / covered

        note = ""
        if len(present) < len(margins):
            missing = sorted(set(margins) - set(present))
            note = f"missing {', '.join(missing)}"

        return DimensionMeasurement(
            dimension=self.name,
            raw_value=raw_value,
            inputs={**margins, "period": period.period},
            note=note,
            components=dict(margins),
        )


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or not denominator:
        return None
    return numerator / denominator
