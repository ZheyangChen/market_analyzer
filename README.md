# Stock Project

This repository is the planning and documentation hub for my stock-tool ecosystem.

The goal is to build individual stock tools in separate focused projects or dialogues, then combine mature tools into a general stock assistant later.

This project is for research and automation support only. It is not financial advice.

## Current Role

Use this repo as the "brain" of the ecosystem:

- track existing stock-related projects
- document each individual tool
- record architecture decisions
- maintain the integration roadmap
- define shared concepts such as symbols, watchlists, market data, notifications, reports, and execution boundaries

## Known Projects

- Market Alerts: separate companion project
- Trading System: separate companion project
- Market Analyzer scaffold: [`market_analyzer/`](market_analyzer/)

Start with:

- [Project Overview](docs/project-overview.md)
- [Market Alerts Tool](docs/tools/market-alerts.md)
- [Trading System Tool](docs/tools/trading-system.md)
- [Market Analyzer Tool](docs/tools/market-analyzer.md)
- [Integration Strategy](docs/integration-strategy.md)
- [Roadmap](docs/roadmap.md)
- [Decision Log](docs/decision-log.md)

AI-agent memory and cross-agent handoff files are intentionally local and excluded
from the public repository.

## Note On Current Code

The small Python quote-monitor scaffold currently in this repo was created before the project structure was clarified. Treat it as experimental scratch code, not the agreed architecture.

## Market Analyzer Smoke Run

The new analyzer scaffold uses demo data so the pipeline can be tested before live data providers are added:

```bash
python -m market_analyzer.cli AAPL --peers MSFT GOOGL
python -m market_analyzer.cli AAPL --peers MSFT GOOGL --provider demo
python -m unittest
```
