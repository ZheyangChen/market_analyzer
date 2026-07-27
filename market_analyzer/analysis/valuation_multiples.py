from __future__ import annotations

from statistics import median

from market_analyzer.models.analysis import AnalysisFinding
from market_analyzer.models.company import PeerGroup
from market_analyzer.analysis.params import DEFAULT_SCORING_PARAMS, ScoringParams
from market_analyzer.models.valuation import ValuationEstimate, ValuationRange


class ValuationMultiplesModule:
    name = "valuation_multiples"

    def analyze(self, peer_group: PeerGroup) -> tuple[AnalysisFinding, ...]:
        company = peer_group.base_company()
        if company is None:
            return ()
        return (
            AnalysisFinding(
                category=self.name,
                title="Current valuation multiples",
                summary="Core market multiples provide a first-pass view of how much investors are paying for earnings, sales, and book value.",
                evidence={
                    "trailing_pe": company.trailing_pe,
                    "forward_pe": company.forward_pe,
                    "price_to_sales": company.price_to_sales,
                    "price_to_book": company.price_to_book,
                    "ev_to_ebitda": company.ev_to_ebitda,
                    "peg_ratio": company.peg_ratio,
                },
            ),
        )


def simple_peer_pe_valuation(
    peer_group: PeerGroup, params: ScoringParams = DEFAULT_SCORING_PARAMS
) -> ValuationRange | None:
    company = peer_group.base_company()
    peers = peer_group.peers()
    if company is None or company.financials is None or not peers:
        return None

    latest = company.financials.latest_annual()
    if latest is None or latest.diluted_eps is None:
        return None

    # A P/E multiple is meaningless without positive earnings: negative EPS would invert the
    # range and read as "undervalued", and near-zero EPS explodes the fair value. Report no
    # valuation instead, so the pipeline falls through to `insufficient data`.
    if latest.diluted_eps < params.min_valuation_eps:
        return None

    # Peer multiples outside the usable band (negative, or absurdly high) would distort the
    # range rather than inform it.
    peer_pes = sorted(
        peer.trailing_pe
        for peer in peers
        if peer.trailing_pe is not None
        and params.min_usable_peer_pe < peer.trailing_pe <= params.max_usable_peer_pe
    )
    if not peer_pes:
        return None

    low_multiple = peer_pes[0]
    base_multiple = median(peer_pes)
    high_multiple = peer_pes[-1]
    estimate = ValuationEstimate(
        method="peer_trailing_pe",
        fair_value=latest.diluted_eps * base_multiple,
        low_value=latest.diluted_eps * low_multiple,
        high_value=latest.diluted_eps * high_multiple,
        confidence="low",
        assumptions={
            "latest_diluted_eps": latest.diluted_eps,
            "low_peer_pe": low_multiple,
            "base_peer_pe": base_multiple,
            "high_peer_pe": high_multiple,
        },
        notes=("Early-stage valuation method; expand with historical multiples and DCF.",),
    )
    return ValuationRange(
        low=estimate.low_value,
        base=estimate.fair_value,
        high=estimate.high_value,
        methods=(estimate,),
    )
