from __future__ import annotations

import json
from dataclasses import asdict

from stock_tools.models import Quote


def quotes_to_json(quotes: list[Quote]) -> str:
    return json.dumps([asdict(quote) for quote in quotes], indent=2)


def quotes_to_table(quotes: list[Quote]) -> str:
    rows = [
        [
            "Symbol",
            "Date",
            "Time",
            "Open",
            "High",
            "Low",
            "Close",
            "Volume",
            "Alerts",
        ]
    ]
    for quote in quotes:
        rows.append(
            [
                quote.symbol,
                quote.date,
                quote.time,
                _format_number(quote.open),
                _format_number(quote.high),
                _format_number(quote.low),
                _format_number(quote.close),
                _format_int(quote.volume),
                ", ".join(quote.alerts),
            ]
        )

    widths = [max(len(row[index]) for row in rows) for index in range(len(rows[0]))]
    lines = []
    for row_index, row in enumerate(rows):
        line = "  ".join(value.ljust(widths[index]) for index, value in enumerate(row))
        lines.append(line)
        if row_index == 0:
            lines.append("  ".join("-" * width for width in widths))
    return "\n".join(lines)


def _format_number(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.2f}"


def _format_int(value: int | None) -> str:
    if value is None:
        return "-"
    return f"{value:,}"

