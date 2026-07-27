# Project Overview

This file is the quick onboarding document for the stock-tool ecosystem.

When starting a new stock-related dialogue or tool, read this file first. Local AI
agents should also read their gitignored memory and handoff files when available.

## Overall Goal

Build a collection of focused stock-related tools that can work independently first and later combine into a general stock assistant.

The general assistant should help answer:

- What happened in the market today?
- Which stocks or indexes need attention?
- Are any watchlist stocks unusually cheap, expensive, risky, or interesting?
- Are there upcoming events that could move the market?
- Did any research or trading strategies produce useful signals?
- What should be included in a morning or market-close briefing?

This ecosystem is for research, monitoring, education, and decision support. It is not financial advice.

## Current Projects

| Project | Path | Purpose | Status |
|---|---|---|---|
| Stock Project | This repository | Overall planning hub, roadmap, and future orchestration design | Active hub |
| Market Alerts | Separate companion repository | Scheduled market snapshots, emergency alerts, calendar digests, phone notifications | Existing operational tool |
| Trading System | Separate companion repository | Strategy research, backtesting, paper trading, portfolio/risk/execution framework | Existing prototype/framework |
| Market Analyzer | [`market_analyzer/`](../market_analyzer/) | Fundamental and valuation analysis to judge whether stocks look undervalued, fairly valued, or overvalued | Active early scaffold |

## Current Architecture Idea

Keep individual tools separate until they are mature.

The future ecosystem should combine outputs first, not merge all code immediately.

```text
Market Alerts
  -> market snapshots
  -> emergency alerts
  -> calendar events
  -> close digest

Market Analyzer
  -> valuation estimates
  -> peer comparisons
  -> historical valuation charts
  -> overvalued / fairly valued / undervalued labels
  -> JSON and Markdown analysis reports

Trading System
  -> strategy signals
  -> backtests
  -> paper-trading results
  -> risk checks
  -> portfolio snapshots

General Stock Assistant
  -> reads outputs from mature tools
  -> creates combined briefings and reports
  -> does not execute trades unless a controlled execution workflow exists
```

## Tool Boundaries

### Market Alerts

Owns:

- regular market status notifications
- emergency move alerts
- watchlist/index snapshots
- market calendar reminders
- phone notifications
- market-close digest

Does not own:

- valuation modeling
- strategy backtesting
- broker execution

### Market Analyzer

Owns:

- valuation explanation
- peer comparison
- historical multiple comparison
- DCF or reverse-DCF style estimates
- plain-English explanation of finance metrics
- charts and valuation reports
- machine-readable valuation reports for the future assistant
- market-wide candidate discovery when no stock list is supplied
- per-candidate opportunity, buying-attractiveness, and selling-pressure scores
- historically evaluated research signals for the separate Trading System

Does not own:

- phone alert scheduling
- strategy execution
- broker integration
- order sizing and portfolio execution

Current state:

- implemented as an early Python package inside `Stock_project`
- has a CLI at `python -m market_analyzer.cli`
- supports deterministic demo data
- has a Yahoo Finance provider with quote endpoint and chart fallback
- runs basic profitability, peer comparison, and valuation multiple modules
- exports Markdown and JSON
- current valuation confidence should be treated as low/experimental until real financial data sources and stronger methods are added

### Trading System

Owns:

- strategies
- backtesting
- paper trading
- portfolio simulation
- risk management
- execution abstraction
- trade and portfolio storage

Does not own:

- general market news/alert digest
- valuation education reports
- casual phone notifications

## Safety Boundary

Keep these layers separate:

| Layer | Meaning | Risk Level |
|---|---|---|
| Information | Summaries, alerts, market data, calendar events | Low |
| Decision Support | Valuation opinions, strategy signals, backtest results | Medium |
| Execution | Paper or real orders | High |

The general assistant should initially be read-only and reporting-focused.

Real trading should require:

- explicit execution mode
- risk controls
- audit logs
- manual approval or a clearly defined automation policy
- broker credential isolation
- kill switch

## Development Rule

Use this dialogue/repo as the brain of the ecosystem.

Use separate dialogues for individual tool implementation unless the user explicitly asks to edit the planning hub.

Before modifying any tool project:

1. Read this overview.
2. Read the local agent memory and handoff files when available.
3. Confirm which project is being changed.
4. Avoid changing unrelated projects.
5. Preserve existing working behavior unless the task explicitly asks for a behavior change.
