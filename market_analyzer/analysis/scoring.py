from __future__ import annotations

from market_analyzer.analysis.params import DEFAULT_SCORING_PARAMS, ScoringParams
from market_analyzer.models.analysis import AnalysisFinding, ValuationLabel
from market_analyzer.models.company import CompanySnapshot
from market_analyzer.models.valuation import ValuationRange


def classify_valuation(
    company: CompanySnapshot,
    valuation_range: ValuationRange | None,
    findings: tuple[AnalysisFinding, ...],
    params: ScoringParams = DEFAULT_SCORING_PARAMS,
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

    if gap <= params.undervalued_gap:
        label = ValuationLabel.POSSIBLY_UNDERVALUED
    elif gap >= params.overvalued_gap:
        label = ValuationLabel.POSSIBLY_OVERVALUED
    else:
        label = ValuationLabel.FAIRLY_VALUED

    # Confidence must reflect whether the inputs were real, not how many findings were emitted:
    # every module returns a finding even when it had no data, so counting them proves nothing.
    confidence = "low"
    if valuation_range.methods and _has_substantive_evidence(findings):
        confidence = "medium"

    summary = (
        f"Current price is {gap:.1%} away from the base fair-value estimate "
        f"produced by the available valuation methods."
    )
    return label, confidence, summary


def _has_substantive_evidence(findings: tuple[AnalysisFinding, ...]) -> bool:
    """True when at least one finding carried real numbers rather than a placeholder."""
    return any(
        finding.score is not None or any(value is not None for value in finding.evidence.values())
        for finding in findings
    )
