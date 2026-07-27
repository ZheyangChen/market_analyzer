from __future__ import annotations

from dataclasses import dataclass

from market_analyzer.analysis import (
    PeerComparisonModule,
    ProfitabilityModule,
    ValuationMultiplesModule,
    classify_valuation,
    run_modules,
)
from market_analyzer.analysis.engine import AnalyzerModule
from market_analyzer.analysis.params import DEFAULT_SCORING_PARAMS, ScoringParams
from market_analyzer.analysis.valuation_multiples import simple_peer_pe_valuation
from market_analyzer.config import AnalyzerConfig
from market_analyzer.data.providers import CompanyDataProvider
from market_analyzer.models.analysis import AnalysisReport
from market_analyzer.models.company import PeerGroup


@dataclass
class AnalysisPipeline:
    provider: CompanyDataProvider
    modules: tuple[AnalyzerModule, ...] = (
        ProfitabilityModule(),
        PeerComparisonModule(),
        ValuationMultiplesModule(),
    )
    params: ScoringParams = DEFAULT_SCORING_PARAMS

    def run(self, config: AnalyzerConfig) -> AnalysisReport:
        companies = tuple(
            self.provider.get_company_snapshot(symbol, as_of=config.report_date)
            for symbol in config.symbols
        )
        peer_group = PeerGroup(base_symbol=config.base_symbol.upper(), companies=companies)
        company = peer_group.base_company()
        if company is None:
            raise ValueError(f"provider returned no data for {config.base_symbol}")

        findings = run_modules(peer_group, self.modules)
        valuation_range = simple_peer_pe_valuation(peer_group, self.params)
        label, confidence, short_summary = classify_valuation(
            company, valuation_range, findings, self.params
        )
        source_notes = tuple(note for snapshot in companies for note in snapshot.source_notes)

        return AnalysisReport(
            symbol=company.symbol,
            company=company,
            peer_group=peer_group,
            findings=findings,
            valuation_range=valuation_range,
            label=label,
            confidence=confidence,
            short_summary=short_summary,
            source_notes=source_notes,
        )
