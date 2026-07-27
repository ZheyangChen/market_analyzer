from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UniverseEntry:
    symbol: str
    peers: tuple[str, ...]
    note: str = ""


# Peer groups are deliberately small and business-similar rather than index-based: the peer
# median multiple is the analyzer's only current valuation anchor, so a sloppy peer set produces
# a meaningless fair value.
#
# Composition matters more than size. The groups below are chosen so that a naive
# "cheap multiple = good" metric will visibly fail on at least one of them:
#   - names that de-rated sharply and then recovered, where a premium multiple was not a warning
#   - compounders that looked expensive on every multiple and kept winning
#   - genuine value traps that stayed statistically cheap while declining
# A universe of only survivors would make any strategy look brilliant; see the survivorship
# warning in agent_exchange.md.
RERATED_AFTER_DERATING = (
    UniverseEntry("TSM", ("INTC", "UMC", "ASML"), "cyclical de-rate followed by a large re-rate"),
    UniverseEntry("ARM", ("QCOM", "NVDA", "AVGO"), "high multiple throughout a large advance"),
    UniverseEntry("AMD", ("NVDA", "INTC", "AVGO"), "expensive on trailing earnings before re-rating"),
    UniverseEntry("GOOGL", ("MSFT", "META", "AMZN"), "moderate multiple, sustained advance"),
    UniverseEntry("AMZN", ("MSFT", "GOOGL", "WMT"), "optically expensive on earnings for years"),
    UniverseEntry("TSLA", ("GM", "F", "RIVN"), "extreme multiple, extreme volatility both ways"),
)

PERSISTENT_COMPOUNDERS = (
    UniverseEntry("NVDA", ("AMD", "INTC", "AVGO"), "expensive on every multiple, kept compounding"),
    UniverseEntry("MSFT", ("GOOGL", "ORCL", "CRM"), ""),
    UniverseEntry("AAPL", ("MSFT", "GOOGL", "SONY"), ""),
    UniverseEntry("AVGO", ("QCOM", "TXN", "ADI"), ""),
    UniverseEntry("COST", ("WMT", "TGT", "KR"), "perennially 'overvalued' on P/E"),
    UniverseEntry("LLY", ("PFE", "MRK", "ABBV"), ""),
    UniverseEntry("V", ("MA", "PYPL", "AXP"), ""),
    UniverseEntry("NFLX", ("DIS", "WBD", "PARA"), ""),
)

VALUE_TRAPS_AND_DECLINERS = (
    UniverseEntry("INTC", ("AMD", "NVDA", "TXN"), "looked cheap for years while declining"),
    UniverseEntry("PFE", ("MRK", "LLY", "BMY"), "low P/E, poor forward return"),
    UniverseEntry("WBA", ("CVS", "KR", "TGT"), "classic value trap"),
    UniverseEntry("PARA", ("WBD", "DIS", "NFLX"), "cheap and kept falling"),
    UniverseEntry("F", ("GM", "TSLA", "STLA"), "structurally low multiple"),
    UniverseEntry("VZ", ("T", "TMUS", "CMCSA"), "high yield, flat total return"),
    UniverseEntry("NKE", ("LULU", "ADDYY", "UAA"), "premium multiple that de-rated"),
    UniverseEntry("PYPL", ("V", "MA", "SQ"), "de-rated hard from growth premium"),
)

MIXED_LARGE_CAPS = (
    UniverseEntry("META", ("GOOGL", "SNAP", "PINS"), "cheap in 2022, compounded after"),
    UniverseEntry("WMT", ("COST", "TGT", "KR"), ""),
    UniverseEntry("JPM", ("BAC", "WFC", "C"), ""),
    UniverseEntry("UNH", ("CI", "ELV", "HUM"), "quality that later broke down"),
    UniverseEntry("ADBE", ("CRM", "MSFT", "ORCL"), "de-rated on AI fears"),
    UniverseEntry("CRM", ("ADBE", "MSFT", "ORCL"), ""),
    UniverseEntry("QCOM", ("AVGO", "ARM", "TXN"), ""),
    UniverseEntry("TXN", ("ADI", "AVGO", "QCOM"), ""),
)

DEFAULT_UNIVERSE = (
    *RERATED_AFTER_DERATING,
    *PERSISTENT_COMPOUNDERS,
    *VALUE_TRAPS_AND_DECLINERS,
    *MIXED_LARGE_CAPS,
)


def all_symbols(universe: tuple[UniverseEntry, ...] = DEFAULT_UNIVERSE) -> tuple[str, ...]:
    """Every symbol needing data, including peers. Drives the fetch plan and cache size."""
    seen: list[str] = []
    for entry in universe:
        for symbol in (entry.symbol, *entry.peers):
            if symbol not in seen:
                seen.append(symbol)
    return tuple(seen)
