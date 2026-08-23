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
- [Market Analyzer Methodology](docs/tools/market-analyzer-methodology.md)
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
python -m market_analyzer.layered_cli NVDA --as-of 2023-01-01 --evaluate \
  --output reports/generated/NVDA_2023-01-01_layered.json
python -m market_analyzer.diagnostic_cli --as-of 2023-01-01 --horizon-days 365 \
  --benchmark SPY \
  --output reports/generated/diagnostic_2023-01-01_quality_v2.json
python -m market_analyzer.walkforward_cli \
  --output reports/generated/walkforward_2018_2022_quality_v2.json
python -m unittest
```

The layered command performs point-in-time analysis first, then optionally fetches realized
forward returns into a separate evaluation section. The current result is a quality-only
prototype and is not a validated trading strategy. The diagnostic command runs a disclosed
multi-company cohort without allowing forward outcomes into the analysis phase.
