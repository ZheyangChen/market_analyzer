from __future__ import annotations


# Small, explicit starting sets for the first vertical-slice examples. These are not a general
# peer-classification system; every report discloses the symbols, and a future reference policy
# will replace them with point-in-time industry membership plus maintained business overrides.
DEFAULT_REFERENCE_SETS: dict[str, tuple[str, ...]] = {
    "NVDA": ("AMD", "INTC", "AVGO", "QCOM"),
    "MSFT": ("GOOGL", "ORCL", "CRM", "ADBE"),
    "META": ("GOOGL", "SNAP", "PINS"),
    "AVGO": ("QCOM", "TXN", "ADI"),
    "PFE": ("MRK", "LLY", "BMY"),
    "WBA": ("CVS", "KR", "TGT"),
    "CVS": ("WBA", "CI", "HUM", "CNC"),
    "PYPL": ("V", "MA", "AXP"),
    "TGT": ("WMT", "COST", "KR"),
    "WMT": ("COST", "TGT", "KR"),
    "COST": ("WMT", "TGT", "KR"),
    "QCOM": ("AVGO", "TXN", "ADI"),
    "TXN": ("ADI", "MCHP", "NXPI"),
}

DEFAULT_DIAGNOSTIC_COHORT: tuple[str, ...] = (
    "NVDA",
    "MSFT",
    "META",
    "AVGO",
    "PFE",
    "CVS",
    "PYPL",
    "TGT",
    "WMT",
    "COST",
    "QCOM",
    "TXN",
)


def references_for(candidate_symbols: tuple[str, ...]) -> tuple[str, ...]:
    references: list[str] = []
    ordered_candidates = tuple(
        dict.fromkeys(
            symbol.strip().upper()
            for symbol in candidate_symbols
            if symbol.strip()
        )
    )
    candidates = set(ordered_candidates)
    for symbol in ordered_candidates:
        for reference in DEFAULT_REFERENCE_SETS.get(symbol, ()):
            if reference not in candidates and reference not in references:
                references.append(reference)
    return tuple(references)
