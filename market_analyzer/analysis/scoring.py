from __future__ import annotations

from market_analyzer.models.analysis import AnalysisFinding, ValuationLabel
from market_analyzer.models.company import CompanySnapshot
from market_analyzer.models.valuation import ValuationRange


def classify_valuation(
    company: CompanySnapshot,
    valuation_range: ValuationRange | None,
    findings: tuple[AnalysisFinding, ...],
) -> tuple[ValuationLabel, str, str]:
    if company.market_price is None or valuation_range is None or valuation_range.base is None:
        return (
            ValuationLabel.INSUFFICIENT_DATA,
            "low",
            "There is not enough normalized market and valuation data to classify the stock yet.",
        )

    price = company.market_price
    fair_value = valuation_range.base
    # A non-positive fair value cannot be compared with a price: the ratio would flip the
    # label, and dividing by zero would silently read as "fairly valued".
    if fair_value <= 0 or price <= 0:
        return (
            ValuationLabel.INSUFFICIENT_DATA,
            "low",
            "The available valuation methods did not produce a usable positive fair value, "
            "so the stock cannot be classified.",
        )

    gap = price / fair_value - 1

    if gap <= -0.15:
        label = ValuationLabel.POSSIBLY_UNDERVALUED
    elif gap >= 0.15:
        label = ValuationLabel.POSSIBLY_OVERVALUED
    else:
        label = ValuationLabel.FAIRLY_VALUED

    confidence = "low"
    if len(findings) >= 3 and valuation_range.methods:
        confidence = "medium"

    summary = (
        f"Current price is {gap:.1%} away from the base fair-value estimate "
        f"produced by the available valuation methods."
    )
    return label, confidence, summary
