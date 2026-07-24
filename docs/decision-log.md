# Decision Log

## 2026-06-12: Stock Project Is The Planning Hub

Decision: This repository should be the general documentation and planning hub for stock tools.

Reasoning:

- The existing market-alert and trading-system projects already have distinct roles.
- Merging them immediately would create unnecessary risk and coupling.
- A hub repo can track the ecosystem without disturbing working tools.

## 2026-06-12: Keep Existing Projects Separate For Now

Decision: Do not copy `market_alerts` or `trading_system` into `Stock_project` yet.

Reasoning:

- `market_alerts` is already operational.
- `trading_system` has its own architecture and Git history.
- Future integration should happen through explicit interfaces first.

## 2026-06-12: Combine Outputs Before Combining Code

Decision: The future general stock assistant should first consume outputs from individual tools rather than directly merging their internals.

Reasoning:

- Reduces integration risk.
- Preserves independence of individual tools.
- Allows the assistant to evolve as a reporting/orchestration layer.

## 2026-06-12: Keep Execution Isolated

Decision: Alerting/reporting and trading execution should remain separate until execution controls are mature.

Reasoning:

- Informational summaries are lower risk.
- Trading actions require risk controls, audit logs, explicit modes, and likely manual approval.

## 2026-06-12: Market Analyzer Becomes An Active Scaffold

Decision: Treat [`market_analyzer/`](../market_analyzer/) as the active early Market Analyzer tool.

Reasoning:

- The tool now has a package structure, CLI, data provider boundary, analysis modules, report exports, and tests.
- It fits the decision-support layer between Market Alerts and Trading System.
- The future general assistant should consume its JSON reports before any deeper code-level integration.

Constraint:

- Current analyzer output is experimental and should not be treated as reliable investment advice. It needs better fundamental data, stronger valuation methods, and clearer confidence rules.
