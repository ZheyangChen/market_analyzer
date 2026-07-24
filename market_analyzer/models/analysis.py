from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from market_analyzer.models.company import CompanySnapshot, PeerGroup
from market_analyzer.models.valuation import ValuationRange


class ValuationLabel(str, Enum):
    POSSIBLY_UNDERVALUED = "possibly undervalued"
    FAIRLY_VALUED = "fairly valued"
    POSSIBLY_OVERVALUED = "possibly overvalued"
    INSUFFICIENT_DATA = "insufficient data"


@dataclass(frozen=True)
class AnalysisFinding:
    category: str
    title: str
    summary: str
    score: float | None = None
    evidence: dict[str, float | str | None] = field(default_factory=dict)


@dataclass(frozen=True)
class AnalysisReport:
    symbol: str
    company: CompanySnapshot
    peer_group: PeerGroup
    findings: tuple[AnalysisFinding, ...]
    valuation_range: ValuationRange | None
    label: ValuationLabel
    confidence: str
    short_summary: str
    source_notes: tuple[str, ...] = ()
