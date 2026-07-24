from __future__ import annotations

from dataclasses import dataclass

from market_analyzer.models.company import PeerGroup


@dataclass(frozen=True)
class ChartSpec:
    title: str
    chart_type: str
    x: tuple[str, ...]
    y: tuple[float | None, ...]
    y_label: str


def peer_multiple_chart_spec(peer_group: PeerGroup, metric: str = "trailing_pe") -> ChartSpec:
    labels: list[str] = []
    values: list[float | None] = []
    for company in peer_group.companies:
        labels.append(company.symbol)
        values.append(getattr(company, metric))
    return ChartSpec(
        title=f"Peer {metric} comparison",
        chart_type="bar",
        x=tuple(labels),
        y=tuple(values),
        y_label=metric,
    )
