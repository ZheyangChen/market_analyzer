# Roadmap

## Phase 1: Documentation Hub

Goal: make `Stock_project` the brain of the stock-tool ecosystem.

Tasks:

- document existing tools
- document integration strategy
- maintain decision log
- define tool boundaries
- keep a roadmap

Status: in progress.

## Phase 2: Stabilize Market Alerts

Goal: preserve current behavior while making the project easier to maintain.

Tasks:

- split the large CLI into modules
- add tests around existing behavior
- keep GitHub Actions behavior unchanged
- improve quote-provider failure reporting
- make AI close digest easier to test

Suggested first separate dialogue:

`Refactor market_alerts without changing behavior.`

## Phase 3: Strengthen Trading System

Goal: make research, backtesting, and paper trading more trustworthy.

Tasks:

- add tests for portfolio sizing
- add tests for risk filtering
- add tests for moving-average strategy behavior
- validate backtest metrics
- improve paper-trading reports
- make execution mode explicit

Suggested separate dialogue:

`Add tests and reporting to trading_system paper trading.`

## Phase 4: Define Integration Interfaces

Goal: combine outputs without merging repos.

Tasks:

- define common data shapes for snapshots, alerts, signals, and portfolio summaries
- add export commands or library APIs to each project
- decide whether the general assistant reads files, calls CLIs, imports packages, or uses services

## Active Individual Tool: Market Analyzer

Goal: help a non-expert compare stocks using fundamental, valuation, market, and historical data.

Current scaffold:

- package path: [`market_analyzer/`](../market_analyzer/)
- CLI: `python -m market_analyzer.cli`
- providers: static demo provider and Yahoo Finance provider
- analysis: profitability, peer comparison, valuation multiples, simple peer P/E valuation
- outputs: Markdown and JSON
- tests: pipeline, reports, and Yahoo payload parsing

Core questions:

- Is this stock expensive or cheap compared with its own history?
- Is this stock expensive or cheap compared with similar companies?
- Is the market pricing in strong growth or weak growth?
- Which assumptions would make the current price reasonable?
- Which stocks look potentially undervalued or overvalued, with clear uncertainty?

Target outputs:

- valuation summary
- peer comparison table
- historical valuation chart
- price vs fundamentals chart
- discounted cash flow or reverse DCF estimate
- risk and caveat section
- final label such as `possibly undervalued`, `fairly valued`, `possibly overvalued`, or `insufficient data`

Recommended next work:

- add analyzer README
- add stronger fundamentals provider
- add data-quality scoring
- add historical valuation and growth modules
- add DCF and reverse DCF modules
- add chart rendering
- preserve stable JSON output for future assistant integration

Suggested separate dialogue:

`Improve the Market Analyzer data and valuation methods.`

## Phase 5: Build Read-Only General Assistant

Goal: create one daily briefing that integrates the active tools.

Possible commands:

```bash
stock-assistant morning-brief
stock-assistant market-close
stock-assistant strategy-summary
stock-assistant portfolio-summary
```

Inputs:

- market snapshot
- emergency alerts
- calendar events
- valuation labels and analyzer summaries
- strategy signals
- paper-trading portfolio state
- backtest/paper performance

Outputs:

- markdown report
- phone-sized notification
- optional AI summary

## Phase 6: Shared Core

Goal: extract stable shared code only after duplication is proven.

Candidate package:

```text
stock_core/
  symbols.py
  watchlists.py
  market_data.py
  reports.py
  notifications.py
```

## Phase 7: Controlled Execution

Goal: only after paper trading and risk checks are mature.

Tasks:

- broker sandbox integration
- manual approval workflow
- complete audit trail
- kill switch
- live-trading risk policy
- limited capital test mode
