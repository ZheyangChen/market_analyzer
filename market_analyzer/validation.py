from __future__ import annotations

from dataclasses import dataclass

from market_analyzer.models.company import CompanySnapshot


@dataclass(frozen=True)
class MetricValidation:
    metric: str
    primary_value: float | None
    secondary_value: float | None
    absolute_difference: float | None
    relative_difference: float | None
    status: str


@dataclass(frozen=True)
class CrossValidationReport:
    symbol: str
    primary_source: str
    secondary_source: str
    checks: tuple[MetricValidation, ...]

    def passed_count(self) -> int:
        return sum(1 for check in self.checks if check.status == "pass")

    def warning_count(self) -> int:
        return sum(1 for check in self.checks if check.status == "warning")


def cross_validate_snapshots(
    symbol: str,
    primary: CompanySnapshot,
    secondary: CompanySnapshot,
    tolerance: float = 0.01,
) -> CrossValidationReport:
    primary_period = primary.financials.latest_annual() if primary.financials else None
    secondary_period = secondary.financials.latest_annual() if secondary.financials else None
    checks = []
    for metric in METRICS:
        primary_value = getattr(primary_period, metric) if primary_period else None
        secondary_value = getattr(secondary_period, metric) if secondary_period else None
        checks.append(_compare(metric, primary_value, secondary_value, tolerance))
    return CrossValidationReport(
        symbol=symbol.upper(),
        primary_source=", ".join(primary.source_notes) or "primary",
        secondary_source=", ".join(secondary.source_notes) or "secondary",
        checks=tuple(checks),
    )


def validation_report_to_markdown(report: CrossValidationReport) -> str:
    lines = [
        f"# {report.symbol} Data Cross-Validation",
        "",
        f"Primary source: {report.primary_source}",
        "",
        f"Secondary source: {report.secondary_source}",
        "",
        f"Passed checks: {report.passed_count()}",
        f"Warnings: {report.warning_count()}",
        "",
        "| Metric | Primary | Secondary | Difference | Relative Difference | Status |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for check in report.checks:
        lines.append(
            "| "
            + " | ".join(
                [
                    check.metric,
                    _format_value(check.primary_value),
                    _format_value(check.secondary_value),
                    _format_value(check.absolute_difference),
                    _format_percent(check.relative_difference),
                    check.status,
                ]
            )
            + " |"
        )
    lines.append("")
    return "\n".join(lines)


def _compare(
    metric: str, primary_value: float | None, secondary_value: float | None, tolerance: float
) -> MetricValidation:
    if primary_value is None or secondary_value is None:
        return MetricValidation(metric, primary_value, secondary_value, None, None, "missing")
    difference = primary_value - secondary_value
    denominator = max(abs(primary_value), abs(secondary_value), 1)
    relative = abs(difference) / denominator
    status = "pass" if relative <= tolerance else "warning"
    return MetricValidation(metric, primary_value, secondary_value, difference, relative, status)


def _format_value(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:,.0f}"


def _format_percent(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.3%}"


METRICS = (
    "revenue",
    "gross_profit",
    "operating_income",
    "net_income",
    "free_cash_flow",
    "cash",
    "total_debt",
    "shareholders_equity",
)
