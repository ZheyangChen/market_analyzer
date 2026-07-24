from __future__ import annotations

from typing import Protocol

from market_analyzer.models.analysis import AnalysisFinding
from market_analyzer.models.company import PeerGroup


class AnalyzerModule(Protocol):
    name: str

    def analyze(self, peer_group: PeerGroup) -> tuple[AnalysisFinding, ...]:
        """Return focused findings for one analysis dimension."""


def run_modules(
    peer_group: PeerGroup, modules: tuple[AnalyzerModule, ...]
) -> tuple[AnalysisFinding, ...]:
    findings: list[AnalysisFinding] = []
    for module in modules:
        findings.extend(module.analyze(peer_group))
    return tuple(findings)
