# Market Analyzer Architecture

## Purpose

The Market Analyzer is a decision-support package for fundamental, peer, historical, and valuation analysis. It should produce explainable reports rather than unexplained buy/sell recommendations.

## Package Boundaries

```text
market_analyzer/
  data/       provider interfaces, raw provider adapters, cache
  models/     normalized dataclasses shared across the analyzer
  analysis/   focused analysis modules such as profitability or DCF
  charts/     chart specifications and later renderers
  reports/    Markdown, JSON, HTML, and later PDF report writers
  storage/    export helpers and report snapshot handling
  pipeline.py orchestration from config to final report
  cli.py      command-line entry point
```

## Extension Pattern

Add new functionality as a focused module instead of growing one large analyzer file.

Examples:

- `analysis/growth.py` for revenue, EPS, and free-cash-flow growth.
- `analysis/balance_sheet.py` for leverage and liquidity.
- `analysis/dcf.py` for discounted cash flow.
- `analysis/reverse_dcf.py` for market-implied expectations.
- `data/yfinance_provider.py` or `data/alpha_vantage_provider.py` for live data.
- `charts/valuation_charts.py` for price versus fair-value charts.

Each analysis module should implement:

```python
class SomeModule:
    name = "some_category"

    def analyze(self, peer_group: PeerGroup) -> tuple[AnalysisFinding, ...]:
        ...
```

## Integration Contract

The analyzer should always be able to export JSON. The future general stock assistant can consume this JSON without importing internal implementation details.

Suggested stable top-level output:

```json
{
  "symbol": "AAPL",
  "label": "fairly valued",
  "confidence": "medium",
  "short_summary": "...",
  "findings": [],
  "valuation_range": {},
  "source_notes": []
}
```

## Current State

The current implementation is a scaffold with:

- normalized data models
- static demo provider
- Yahoo Finance provider with quote parsing and chart fallback
- Nasdaq public financials provider for secondary validation
- analysis pipeline
- profitability analysis
- peer P/E comparison
- first-pass peer valuation range
- Markdown and JSON reports
- chart spec placeholder
- unit tests

The static demo data is not investment data. Replace it with real providers before using reports for research decisions.

The current Yahoo provider first attempts the richer public quote endpoint. If Yahoo rejects that endpoint, it falls back to the chart endpoint so live price data can still flow through the pipeline. In that fallback mode, fundamental valuation fields are missing and the analyzer should return `insufficient data`.

The Nasdaq provider is currently used as a cross-validation source for annual fundamentals. SEC EDGAR should remain the primary official fundamentals source; Nasdaq validation helps catch tag-mapping mistakes such as debt component definitions.
