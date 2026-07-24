# Integration Strategy

## Recommended Approach

Do not combine the existing projects by copying all code into one folder.

Use a staged approach:

1. Keep the projects separate.
2. Document each project's role and interface.
3. Refactor each project internally when needed.
4. Combine outputs through a general assistant or orchestrator.
5. Extract shared libraries only after the interfaces stabilize.

## Why Not Merge Immediately

Immediate merging creates problems:

- unclear ownership of config and secrets
- duplicated or conflicting dependencies
- mixed alerting and execution responsibilities
- harder Git history
- higher risk of breaking the working alert system
- unclear deployment model

The alert project currently has operational value. It should not be destabilized just to create a larger repo.

## Multi-Project Options

### Option A: Separate Repositories + Planning Hub

Keep each project as its own Git repo:

```text
Stock_project/       # docs, roadmap, orchestration design
market_alerts/       # alerting and notifications
trading_system/      # research, backtest, paper/live trading framework
market_analyzer/      # valuation analysis; currently an early package inside Stock_project
```

Pros:

- simple mental model
- each project can evolve independently
- less risk to the working alert tool
- good for early-stage experimentation

Cons:

- shared code is harder until a package is extracted
- integration requires explicit paths, APIs, CLI calls, or package installs

This is the recommended near-term model.

### Option B: Monorepo

Move all projects under one repo:

```text
stock-ecosystem/
  apps/
    market-alerts/
    trading-system/
    stock-assistant/
  packages/
    stock-core/
```

Pros:

- easier shared code
- unified issues, docs, CI, and versioning
- simpler cross-project refactors

Cons:

- migration work
- easier to accidentally couple unrelated systems
- more complex repo structure
- riskier while the boundaries are still changing

This may be good later, but not first.

### Option C: Shared Package + Separate Apps

Create a shared package used by both existing projects:

```text
stock_core/
  symbols.py
  watchlists.py
  market_data.py
  notifications.py
  reports.py
```

Each app depends on `stock_core`.

Pros:

- preserves separate projects
- reduces duplication
- clean long-term architecture

Cons:

- premature extraction can freeze bad abstractions
- requires packaging/versioning discipline

This is likely the best medium-term architecture after refactors.

## Recommended Evolution

### Near Term

Use `Stock_project` as the planning hub. Keep `market_alerts` and `trading_system` separate.

The general assistant can initially call tools through CLIs or read their output files:

```text
stock-assistant
  -> calls market-monitor report / close-digest
  -> calls market_analyzer JSON export for valuation context
  -> reads trading_system SQLite snapshots
  -> reads paper-trading reports
  -> combines results into one markdown or phone summary
```

### Medium Term

Refactor each project to expose stable module-level APIs, not just CLI commands.

Example interfaces:

```python
market_monitor.build_snapshot(config) -> MarketSnapshot
market_monitor.build_calendar(config) -> list[MarketEvent]
market_analyzer.run_analysis(config) -> AnalysisReport
market_analyzer.export_json(report) -> dict
trading_system.build_signal_summary(config) -> SignalSummary
trading_system.fetch_portfolio_snapshot(db_path) -> PortfolioSnapshot
```

### Long Term

Extract shared code into `stock_core` only when needed.

Candidate shared concepts:

- `Symbol`
- `Watchlist`
- `Quote`
- `MarketSnapshot`
- `NotificationMessage`
- `Report`
- `ProviderResult`

## Execution Boundary

The general assistant should initially be read-only.

Allowed early actions:

- summarize market status
- summarize alerts
- summarize valuation context
- summarize strategy signals
- summarize paper-trading performance
- create reports
- send notifications

Restricted actions:

- placing real orders
- modifying live-trading configuration
- bypassing risk controls
- changing broker credentials

Live execution should require a separate controlled workflow with explicit approval and audit logging.
