# Market Analyzer Tool

## Location

[`market_analyzer/`](../../market_analyzer/)

See also:

- [Market Analyzer Architecture](market-analyzer-architecture.md)

## Current Role

Decision-support tool for fundamental and valuation analysis.

Given one or more stocks, it should collect relevant data, compare each stock to peers and its own history, estimate valuation ranges, and explain whether the current market price looks potentially undervalued, fairly valued, or overvalued.

This tool should help a non-finance expert understand valuation numbers such as P/E, forward P/E, PEG, price/sales, margins, growth, debt, free cash flow, and market expectations.

Current status: active early scaffold. It is useful for architecture, tests, and demo reports, but not yet reliable enough for real investment decisions.

## Long-Term Decision Motivation

This tool should encourage careful analysis of the market, company, industry, and
long-term thesis before selling a high-quality company based only on short-term
valuation or price movement.

Design implication: the analyzer should not only ask whether a stock is expensive today. It should also force checks on business quality, industry momentum, earnings growth, competitive position, valuation relative to future growth, and the opportunity cost of selling too early.

## Non-Goals

- It should not make guaranteed price predictions.
- It should not place trades.
- It should not produce a single unexplained buy/sell answer.
- It should not hide uncertainty.

## Main Inputs

- symbols
- optional peer group
- optional time horizon
- optional analysis style:
  - conservative
  - balanced
  - growth-oriented
- optional user assumptions:
  - revenue growth
  - margin
  - discount rate
  - terminal multiple

## Data Categories

- price history
- market cap
- earnings
- revenue
- free cash flow
- margins
- debt and cash
- valuation multiples
- analyst estimates if available
- sector/industry peers
- historical valuation ranges
- recent filings and earnings releases
- macro/rate context where relevant

## Candidate Methods

- historical multiple comparison
- peer multiple comparison
- growth-adjusted valuation, such as PEG
- discounted cash flow
- reverse DCF: what growth is implied by today's price
- margin and balance-sheet quality checks
- scenario analysis: bear/base/bull

## Outputs

- executive summary
- valuation label with confidence level
- key numbers explained in plain language
- charts:
  - price history
  - P/E or price/sales history
  - revenue and earnings growth
  - peer comparison
  - valuation range
- assumptions table
- risks and caveats
- source list

## Integration Role

The future general stock assistant should use this tool through its JSON report output first, not by importing internal modules directly.

Initial integration pattern:

```bash
python -m market_analyzer.cli AAPL --peers MSFT GOOGL --provider demo --format json
```

Future stable contract:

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

The future general stock assistant can use this tool to add valuation context to alerts and trading signals.

Example:

```text
Market Alerts says NVDA moved -4%.
Trading System says no trade signal.
Market Analyzer says NVDA still trades above its peer valuation range unless high growth assumptions hold.
General Assistant summarizes all three views.
```

## Initial Implementation

The first scaffold includes:

- provider interface for normalized company snapshots
- static demo provider for tests and local smoke runs
- Yahoo Finance provider for live public data. It attempts quote data first and falls back to chart data when Yahoo blocks the richer endpoint.
- SEC EDGAR companyfacts provider for official U.S. company fundamentals
- SEC plus Yahoo overlay provider for fundamentals plus market price
- Nasdaq public financials provider for secondary validation of annual fundamentals
- cross-validation command that compares SEC fundamentals against Nasdaq financials
- dataclass models for companies, financials, prices, findings, reports, and valuations
- modular analysis engine
- starter modules for profitability, peer comparison, and valuation multiples
- JSON and Markdown report rendering
- chart spec placeholder for future plotting
- CLI entry point:

```bash
python -m market_analyzer.cli AAPL --peers MSFT GOOGL
python -m market_analyzer.cli AAPL --provider sec
python -m market_analyzer.cli AAPL --peers MSFT GOOGL --provider demo
python -m market_analyzer.cli AAPL --peers MSFT GOOGL --format json
python -m market_analyzer.cross_validate AAPL NVDA --output-dir reports/generated
```

## Current Limitations

- SEC XBRL data is official but raw; tag normalization needs continuous hardening.
- Nasdaq validation is useful as a secondary check, but it is not the official source of record.
- Yahoo public data may be incomplete or blocked.
- Yahoo chart fallback only provides price-like data, not full fundamentals.
- Peer P/E valuation is a rough first-pass method.
- No historical multiple analysis yet.
- No DCF or reverse DCF module yet.
- No rendered chart output yet.
- Confidence labels need stronger data-quality rules.

## Recommended Next Steps

1. Add a README for the analyzer package.
2. Add a real fundamentals provider or provider abstraction for APIs such as Financial Modeling Prep, Alpha Vantage fundamentals, Polygon, or SEC filings.
3. Add data-quality scoring so reports clearly show missing or weak inputs.
4. Add historical valuation and growth modules.
5. Add DCF and reverse DCF modules.
6. Add chart rendering and saved report exports.
7. Keep JSON output stable for future assistant integration.
