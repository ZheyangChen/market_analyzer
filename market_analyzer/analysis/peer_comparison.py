from __future__ import annotations

from statistics import median

from market_analyzer.models.analysis import AnalysisFinding
from market_analyzer.models.company import PeerGroup


class PeerComparisonModule:
    name = "peer_comparison"

    def analyze(self, peer_group: PeerGroup) -> tuple[AnalysisFinding, ...]:
        company = peer_group.base_company()
        peers = peer_group.peers()
        if company is None or not peers:
            return (
                AnalysisFinding(
                    category=self.name,
                    title="Peer comparison unavailable",
                    summary="Add peer symbols to compare valuation and operating quality against similar companies.",
                ),
            )

        peer_pes = [peer.trailing_pe for peer in peers if peer.trailing_pe is not None]
        if company.trailing_pe is None or not peer_pes:
            return (
                AnalysisFinding(
                    category=self.name,
                    title="Peer valuation data incomplete",
                    summary="Trailing P/E data is missing for the company or its peers.",
                ),
            )

        peer_median_pe = median(peer_pes)
        premium_to_peers = company.trailing_pe / peer_median_pe - 1 if peer_median_pe else None
        return (
            AnalysisFinding(
                category=self.name,
                title="Peer valuation comparison",
                summary="Current trailing P/E is compared with the peer median to identify relative premium or discount.",
                score=premium_to_peers,
                evidence={
                    "company_trailing_pe": company.trailing_pe,
                    "peer_median_trailing_pe": peer_median_pe,
                    "premium_to_peer_median": premium_to_peers,
                },
            ),
        )
