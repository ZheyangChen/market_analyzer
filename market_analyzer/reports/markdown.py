from __future__ import annotations

from market_analyzer.models.analysis import AnalysisReport


def report_to_markdown(report: AnalysisReport) -> str:
    company = report.company
    lines = [
        f"# {company.symbol} Market Analyzer Report",
        "",
        f"**Label:** {report.label.value}",
        f"**Confidence:** {report.confidence}",
        "",
        "## Summary",
        "",
        report.short_summary,
        "",
        "## Company Snapshot",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Price | {_format_value(company.market_price)} |",
        f"| Market cap | {_format_value(company.market_cap)} |",
        f"| Enterprise value | {_format_value(company.enterprise_value)} |",
        f"| Currency | {company.profile.currency} |",
        f"| Exchange | {company.profile.exchange or '-'} |",
        "",
        "## Latest Annual Fundamentals",
        "",
        "| Metric | Value |",
        "|---|---:|",
        *(_fundamental_rows(company)),
        "",
        "## Key Findings",
        "",
    ]

    for finding in report.findings:
        lines.extend(
            [
                f"### {finding.title}",
                "",
                finding.summary,
                "",
            ]
        )
        if finding.evidence:
            lines.append("| Metric | Value |")
            lines.append("|---|---:|")
            for metric, value in finding.evidence.items():
                lines.append(f"| {metric} | {_format_value(value)} |")
            lines.append("")

    if report.valuation_range:
        lines.extend(
            [
                "## Valuation Range",
                "",
                "| Case | Value |",
                "|---|---:|",
                f"| Low | {_format_value(report.valuation_range.low)} |",
                f"| Base | {_format_value(report.valuation_range.base)} |",
                f"| High | {_format_value(report.valuation_range.high)} |",
                "",
            ]
        )

    if report.source_notes:
        lines.extend(["## Sources", ""])
        lines.extend(f"- {note}" for note in sorted(set(report.source_notes)))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _format_value(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:,.4g}"
    return str(value)


def _fundamental_rows(company: object) -> list[str]:
    financials = getattr(company, "financials", None)
    period = financials.latest_annual() if financials else None
    if period is None:
        return ["| Period | - |"]
    return [
        f"| Period | {period.period} |",
        f"| Revenue | {_format_value(period.revenue)} |",
        f"| Gross profit | {_format_value(period.gross_profit)} |",
        f"| Operating income | {_format_value(period.operating_income)} |",
        f"| Net income | {_format_value(period.net_income)} |",
        f"| Diluted EPS | {_format_value(period.diluted_eps)} |",
        f"| Free cash flow | {_format_value(period.free_cash_flow)} |",
        f"| Cash | {_format_value(period.cash)} |",
        f"| Total debt | {_format_value(period.total_debt)} |",
        f"| Shareholders equity | {_format_value(period.shareholders_equity)} |",
        f"| Shares outstanding | {_format_value(period.shares_outstanding)} |",
    ]
