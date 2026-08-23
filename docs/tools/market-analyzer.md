# Market Analyzer Tool

## Location

[`market_analyzer/`](../../market_analyzer/)

See also:

- [Market Analyzer Architecture](market-analyzer-architecture.md) — package structure and extension points
- [Market Analyzer Methodology](market-analyzer-methodology.md) — how the analyzer reasons: the four-layer analysis model

## Current Role

Decision-support tool for fundamental and valuation analysis.

It supports two entry modes: analyze a user-supplied candidate list, or screen an eligible market
universe and select potential candidates before detailed analysis. In either mode it should
compare each candidate to peers and its own history, estimate forward attractiveness and
valuation, and explain the result.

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
- It should not own portfolio simulation, broker integration, or trade execution.

## Main Inputs

- optional candidate symbols; omitting them activates market-discovery mode
- optional candidate-count range for market discovery
- optional market eligibility and screening constraints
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
- screening score and selection reason when market-discovery mode is used
- overall opportunity, buying-attractiveness, and selling-pressure scores for every candidate
- per-layer and per-dimension scores with raw evidence
- candidate ranking and optional buy/hold/trim/sell/no-action decision-support label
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
- versioned machine-readable evidence for an AI strategy consumer:
  - model and parameter versions
  - candidate and reference-universe definitions
  - raw values, normalized scores, uncertainty, and missing data
  - provider agreement, freshness, and provenance
  - scenarios, catalysts, risks, and thesis-invalidation conditions
  - historical calibration and backtest diagnostics

## Integration Role

The future general stock assistant and separate Trading System should use this tool through a
stable JSON output contract first, not by importing internal modules directly. The analyzer
produces research signals; the Trading System remains responsible for portfolio simulation, risk,
position sizing, orders, and execution.

The Trading System's future AI component should reason from the full evidence package rather than
turning a high analyzer score directly into an order. Analyzer scores are inputs to strategy
design, not execution commands.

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
- four-layer candidate pipeline with separate candidate and reference universes
- quality-dimension vertical slice with cross-sectional normalization
- historical point-in-time command with isolated forward-return evaluation
- versioned JSON evidence report for future Trading System consumption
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
python -m market_analyzer.layered_cli NVDA --as-of 2023-01-01 --evaluate \
  --output reports/generated/NVDA_2023-01-01_layered.json
python -m market_analyzer.diagnostic_cli --as-of 2023-01-01 --horizon-days 365 \
  --benchmark SPY \
  --output reports/generated/diagnostic_2023-01-01_quality_v2.json
```

## First Multi-Company Diagnostic

The frozen `quality-vertical-slice.v2` prototype was run as of 2023-01-01 for one year on
`NVDA`, `MSFT`, `META`, `AVGO`, `PFE`, `CVS`, `PYPL`, `TGT`, `WMT`, `COST`, `QCOM`, and `TXN`.
All candidates were normalized once against one shared population containing those 12 candidates
and the union of 22 disclosed references. All point-in-time analyses completed before the runner
fetched any candidate or benchmark outcome.

This first result is a model diagnostic, not evidence of a usable strategy:

- all 12 companies received scores and forward-return evaluations
- Spearman correlation between quality score and excess return was `+0.413`
- four companies received a `buy` label and three beat SPY
- median excess return was `-2.20` percentage points across all candidates, `+55.01` points for
  the four high-score candidates, and `-13.29` points for the three low-score candidates
- margin components were normalized separately; missing component weight shrinks the result toward
  neutral and observations below the coverage floor do not receive a score
- the experiment records SEC as the analysis provider, Yahoo as the outcome provider, the shared
  reference symbols, and the normalization policy

An earlier artifact normalized every candidate in a separate peer group. Its scores were not
cross-candidate comparable, so its correlation is invalid and provides no evidence about the
quality signal. It is retained only as a failure record.

The corrected cohort was still deliberately chosen with hindsight and all observations share one
market regime. A correlation of `+0.413` at `n=12` is not evidence of predictive skill. The next
defensible test is a frozen multi-date walk-forward panel. Model changes should be proposed from
this diagnostic, versioned, and tested as challengers rather than retrofitted to improve this one
period.

## First Walk-Forward Panel

The frozen `quality-vertical-slice.v2` model was subsequently run on five non-overlapping annual
windows starting on January 1 of 2018 through 2022. The runner freezes every date's point-in-time
analysis before fetching the first forward outcome.

```bash
python -m market_analyzer.walkforward_cli \
  --output reports/generated/walkforward_2018_2022_quality_v2.json
```

Engineering result:

- five periods and 60 candidate observations
- all 60 forward returns evaluated; 59 quality scores produced
- no provider collection errors
- AVGO abstained in 2018 because no annual revenue was available by that date
- one shared candidate-plus-reference population was used independently at each date

Model diagnostic:

- per-date Spearman correlations: `-0.155`, `-0.112`, `+0.378`, `+0.119`, `-0.175`
- mean per-date Spearman: `+0.011`
- median per-date Spearman: `-0.112`
- pooled descriptive Spearman: `+0.016`
- high-score median excess return: `+4.91` percentage points, `n=15`
- low-score median excess return: `+4.99` percentage points, `n=15`
- high-minus-low median spread: `-0.09` percentage points
- buy-label positive-excess rate: `62.5%`, compared with a scored-observation base rate of `59.3%`

This panel does not show useful rank-order information from the current annual-margin quality
signal. The harness is working, but the fixed cohort remains hindsight-selected and is not a
historically unbiased investable universe. The result should guide a separately versioned TTM and
trend-based challenger; v2 remains frozen.

## TTM Quality Challenger

`quality-ttm-challenger.v1` is implemented as a separate, inactive challenger. It uses the same
margin components and weights as the frozen annual baseline, changing only the accounting period.
This isolates whether fresher fundamentals improve the signal before adding trend or other
dimensions.

TTM flows use latest fiscal year plus current discrete quarters minus prior-year comparable
quarters. SEC economic start/end dates are preserved and used for alignment because filer fiscal
labels can be inconsistent, particularly for non-calendar fiscal years. Incomplete comparable
periods or component coverage below the existing floor produce an abstention.

The challenger and baseline were compared over three non-overlapping 1,095-day windows beginning
in 2015, 2018, and 2021:

| Metric | Annual baseline v2 | TTM challenger v1 |
| --- | ---: | ---: |
| Scored observations | 33 of 36 | 33 of 36 |
| Mean period Spearman | +0.165 | +0.202 |
| Median period Spearman | +0.112 | +0.196 |
| Pooled descriptive Spearman | +0.110 | +0.138 |
| High-minus-low median excess return | +30.22 pp | +17.73 pp |
| Buy-label positive-excess rate | 66.7% (n=3) | 75.0% (n=4) |

PYPL's 2015 outcome was unavailable because the requested window predates its public listing, so
35 of 36 forward outcomes were evaluated. The result is promising but mixed: TTM improves all
three reported rank correlations and the buy hit rate while matching baseline coverage, but its
high-low median spread is weaker. Three hindsight-selected periods and four buy labels are not
enough to promote a model. It therefore remains inactive. The next challenger should add
profitability direction and durability rather than treating static margin level as a sufficient
long-term signal.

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
- The four-layer pipeline currently has only one active dimension: quality/profitability.
- Starter reference sets are manually disclosed, not historical industry-membership datasets.
- Historical fundamentals do not yet have a second point-in-time provider for cross-validation.

## Recommended Next Steps

1. Add a separately versioned profitability-trend and durability challenger.
2. Improve TTM component coverage without weakening point-in-time or comparability gates.
3. Reconstruct a broader point-in-time eligible universe to reduce hindsight and survivorship bias.
4. Test financial strength, durable growth, and valuation as standalone dimensions.
5. Evaluate long-term models over both three-year and five-year forward excess returns.
6. Combine dimensions only after they show standalone out-of-sample value.
7. Add DCF/reverse-DCF scenarios and charts after the underlying long-term inputs are credible.
