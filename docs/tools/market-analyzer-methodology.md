# Market Analyzer Methodology

This document records *how the analyzer should reason* — the analysis model itself. It is the
counterpart to [Market Analyzer Architecture](market-analyzer-architecture.md), which covers
package structure and extension points, and to the [Decision Log](../decision-log.md), which
records why choices were made.

Status: **design in progress.** A first quality-only vertical slice runs through all four layers,
but candidate discovery and most analysis dimensions are not built. Nothing here is settled, and
the whole point of the design is that it should be revised by evidence rather than argument.

This is a research and decision-support tool. It is not financial advice.

## The Core Difficulty

A single buy/sell answer has to compress many unlike kinds of information — accounting results,
market expectations, competitive position, sentiment, macro conditions — into one decision. Doing
that in one step hides the reasoning and makes failure impossible to diagnose. Layering the
problem keeps each step inspectable, individually testable, and separately replaceable.

## Entry Modes And Step 0

The analyzer supports two starting modes. They converge on the same four-layer pipeline once the
candidate set is known.

### Mode 1 — User-supplied candidates

The user supplies a list of stocks. Only those stocks are candidates for full scoring, ranking,
and detailed reports.

The analyzer may still collect data for other companies as a **reference universe**. Reference
companies support peer comparisons, industry context, and cross-sectional normalization, but they
are not silently promoted into candidates and do not receive candidate recommendations.

This distinction must remain explicit:

- **Candidate set:** stocks receiving complete Layer 1–4 analysis and output.
- **Reference universe:** market, sector, and peer companies used internally to interpret
  candidates.

Some reference measurements may have to be calculated internally to normalize candidate scores.
That does not make the reference companies output candidates.

### Mode 2 — Market discovery

When the user provides no stock list, the analyzer starts with **Step 0: discover and screen**:

```text
Eligible market universe
  -> inexpensive, broad screening
  -> data-quality and liquidity gates
  -> potential-candidate ranking
  -> candidate shortlist
  -> Layers 1–4 detailed analysis
```

The user may supply a target candidate-count range, such as 5–10 or 20–30. If no range is
provided, the analyzer chooses a defensible count from score separation, data quality, and
diversification constraints, subject to documented minimum and maximum limits.

Step 0 should use cheap, broad signals rather than running expensive detailed analysis over the
whole market. Its output must preserve the screened universe, exclusion reasons, screening score,
and shortlist rule so candidate selection can be reproduced and historically evaluated. For
backtests, both the eligible universe and all screening inputs must be point-in-time.

#### Eligible securities

Here, a *security* means a type of market instrument: operating-company common stock, ETF, mutual
fund, REIT, preferred share, ADR, OTC stock, warrant, and so on. These cannot safely share one
fundamental model. For example, an ETF has no operating margin, banks have specialized balance
sheets, and REITs are commonly evaluated with FFO/AFFO rather than ordinary earnings.

The recommended first implementation universe is liquid U.S.-listed common shares of operating
companies for which the current SEC parser can reconstruct point-in-time statements. ETFs, funds,
preferred shares, warrants, OTC securities, ADRs using unsupported filing forms, REITs, and other
specialized structures should enter later through explicit universe and model adapters rather than
being mixed into the initial screen.

#### Adaptive candidate count

For a requested range `[minimum, maximum]`, Step 0 follows a reproducible adaptive rule:

1. Compute inexpensive raw screening measurements for every eligible stock.
2. Normalize each measurement against its declared reference universe and combine them into a
   screening-strength score.
3. Apply an initially strict excellence threshold intended to retain only clear outliers.
4. If more than `maximum` qualify, keep the highest-ranked `maximum`.
5. If between `minimum` and `maximum` qualify, keep all qualifying stocks.
6. If fewer than `minimum` qualify, relax the threshold through predeclared steps until the
   minimum is reached or no defensible eligible stocks remain.

The user's “3× average, then 2.5×” example expresses the right behavior, but literal multiples of
an average are not a stable universal scale: financial signals may be negative and outliers can
distort the mean. Percentiles, robust z-scores, or median/MAD distances should express the threshold
while preserving the same strict-then-relax policy. The report records every attempted threshold,
the number passing, and the final cutoff.

## The Four-Layer Model

```text
Step 0   Discover       optional; used only when no candidate list is supplied
                        market universe -> potential-candidate shortlist
                            |
Layer 1  Collect        per-stock raw data
                        P/E, price history, fundamentals, filings, estimates
                            |
Layer 2  Score          per-stock dimension scores
                        valuation, profitability & prospects, market expectation,
                        technology/industry trend, public opinion
                            |
Layer 3  Expect         expected forward performance, short and long horizon
                        + information beyond the individual stock:
                          market regime, peer/sector scores, macro & policy
                            |
Layer 4  Compare        cross-sectional ranking across candidate stocks
                        -> which to buy, hold, trim, sell
```

The essential property: **each layer consumes only the layer below it, plus explicitly declared
outside information.** A dimension score must never reach forward into the decision, and the
decision must never bypass the scores.

### Layer 1 — Collect

Per-stock inputs: price history, valuation multiples, income-statement and balance-sheet items,
cash flows, share count, filings, and where available analyst estimates and industry data.

**Hard requirement: everything is point-in-time.** Every input must be reconstructable as it was
known on a given date, or it cannot be used for evaluation. This is already enforced for SEC
fundamentals (facts filed after the as-of date are dropped) and for prices (as-of windows,
adjusted close, no reaching forward for a missing observation).

Collection is wider than the candidate set when peer or market context is needed. Candidate and
reference data must be labelled separately, and each important field should be cross-validated
between two providers where point-in-time coverage exists. Provider disagreement is a data-quality
result to report, not something to hide by silently averaging.

### Layer 2 — Dimension scores

Each dimension answers one question about one stock, on its own, from layer-1 data.

| Dimension | Question | Feasible now? |
|---|---|---|
| Valuation | Is the price high or low relative to fundamentals, history, and peers? | Yes — partially built |
| Profitability & prospects | How much profit and cash does the business generate, and is that improving? | Yes — data available |
| Financial strength | Can it survive a bad year? Leverage, liquidity, cash conversion. | Yes — data available |
| Momentum / market expectation | What is the market already pricing in, and which way is it moving? | Yes — needs price history |
| Technology / industry trend | Is the industry expanding or contracting, and is this company gaining share? | Partly — needs an industry source |
| Public opinion / sentiment | What is the prevailing narrative, and is it changing? | Not yet — needs timestamped text |

**Every dimension must satisfy all of the following before it is allowed into layer 3:**

1. A precise, written definition of its inputs and computation.
2. A point-in-time guarantee.
3. A **standard scale and direction** — see the interface contract below.
4. Evidence of *standalone* predictive power in backtest. A dimension that cannot beat chance on
   its own should not be combined with others; combining noise produces confident noise.
5. An explicit "insufficient data" state. Missing must never silently become zero or neutral.

#### Score interface contract

Dimension scores are meant to be combined, so they must be commensurable. Today they are not:
one existing module reports a mean margin (roughly 0 to 1, higher is better) while another
reports a valuation premium (−1 to unbounded, where **higher is worse**), and a third emits no
score at all. Averaging those as they stand would be meaningless.

The contract for any score entering layer 3:

- **Direction:** higher is always more favourable for future return. A dimension that naturally
  runs the other way must be negated at the source, not at the call site.
- **Scale:** comparable across dimensions and across time. Cross-sectional standardisation
  (rank or z-score *within the universe on that date*) is preferred, because it is robust to
  regime shifts in absolute levels.
- **Missing:** `None`, never a default value.
- **Provenance:** what inputs produced it, so a surprising score can be traced.

Raw, human-readable numbers should still be reported alongside; standardisation is for the
combiner, not for the reader.

Internally, normalized scores use `[0, 1]` for simple mathematical contracts. Reports display the
same values as `0–100` with clear labels, while always retaining raw values, percentile/rank, and
reference-universe identity. A displayed `80` means a favorable normalized score of `0.80`; it
does not automatically mean an 80% probability of profit.

#### Dimension-specific reference universes

There is no single correct comparison set for every score. Each dimension declares its reference
policy:

| Dimension | Primary reference |
|---|---|
| Profitability and capital efficiency | companies with similar business model and industry economics |
| Technology and competitive edge | direct product/technology competitors and relevant industry |
| Valuation | business peers, growth cohort, and the company's own history |
| Financial strength | comparable capital structure; specialized models for banks, insurers, and REITs |
| Momentum and short-horizon expectation | whole eligible market plus sector/industry |
| Industry prospectiveness | industry and adjacent industries competing for capital |
| Market regime | broad market indexes, rates, inflation, credit, and macro conditions |
| Sentiment | company, peer/industry, and broad-market narrative, kept as separate components |

Reference membership must be point-in-time for historical testing. The report records which
reference set was used for every normalized score.

### Layer 3 — Expectation

Combines layer-2 scores with information that is *not* specific to the stock:

- overall market trend and regime
- scores of peer and sector constituents (a stock cheap against a collapsing sector is not cheap)
- macro and policy conditions
- known event calendar

**Output should be an expected forward excess return with an uncertainty estimate, not a price
target.** A price target invites false precision; the honest claim is directional and
probabilistic. Two horizons are in scope — short and long — and they should be allowed to
disagree, since that disagreement is itself informative.

**The combiner should start deliberately simple** — equal weights, or a small monotone
combination — and only gain complexity when evidence justifies it. See "Overfitting" below.

### Layer 4 — Compare and decide

Ranks candidates against each other and turns ranking into decision-support scores.

Deciding *which* stock to buy is fundamentally a **relative** problem, which is why evaluation is
already defined as forward return versus a benchmark rather than in absolute terms. A stock that
falls 5% while the market falls 20% was a good hold.

This layer needs rules the earlier layers do not:

- **Optional portfolio context** supplied by the Trading System, such as whether a candidate is
  currently held. The analyzer may use this to distinguish entry attractiveness from exit
  pressure, but it does not size orders.
- **Turnover limits**, so a marginal score change does not churn the portfolio.
- **Hysteresis (a dead band) between buy and sell.** The threshold to *sell* something already
  held should be meaningfully higher than the threshold to *not buy* it. Without this, small
  score fluctuations trigger trades.
- **Costs**, including tax on realised gains and spread. Selling is not free, so a switch must
  clear a bar, not merely be marginally preferred.
- **Asymmetry.** Prematurely selling a company that continues to compound forfeits the entire
  remaining run, whereas holding a mediocre position costs opportunity but preserves capital.
  The evaluation objective already weights these errors unequally; layer 4 is where that belief
  turns into behaviour.

#### Layer-4 output contract

Every candidate remains in the output, including candidates with insufficient data. At minimum,
the result contains:

- an overall opportunity score and cross-sectional rank
- buying attractiveness and selling pressure; these are separate because holding state, costs,
  uncertainty, and hysteresis mean one is not necessarily `1 -` the other
- optional `buy`, `hold`, `trim`, `sell`, or `no action` decision-support label
- short- and long-horizon expectations with uncertainty
- every Layer-2 dimension score and its raw evidence
- data-quality, provider-agreement, and coverage indicators from Layer 1
- Step-0 screening score and selection reason when market-discovery mode was used
- short summary, detailed report, number tables, charts, assumptions, caveats, and provenance

These outputs form a stable machine-readable interface for the separate trading system.
**The Market Analyzer does not size orders, connect to a broker, or execute trades.** Historical
analysis and model improvement belong here; portfolio simulation and execution remain in the
Trading System package.

The machine-readable report must be rich enough for an AI trading component to design a strategy
rather than blindly mapping a high score to a purchase. It therefore includes:

- schema, analyzer model, parameter, and data-snapshot versions
- as-of date, horizon, benchmark, candidate and reference-universe definitions
- raw observations, normalized scores, weights, uncertainty, and missing-data states
- provider observations, disagreements, freshness, and source provenance
- valuation assumptions and bear/base/bull scenarios
- catalysts, known events, material risks, and thesis-invalidation conditions
- historical calibration and backtest diagnostics for the model version
- concise machine-oriented facts separately from narrative explanation

The Trading System remains responsible for interpreting this report together with portfolio,
risk, cash, tax-lot, and execution state. It must apply independent risk controls even when an AI
component designs the proposed strategy.

## How This Maps To The Existing Code

| Layer | Status | Where |
|---|---|---|
| 1 Collect | Largely built, point-in-time | `data/` providers, `models/` |
| 0 Discover | Not built | Future screening/universe modules |
| 2 Score | Quality-only vertical slice; more dimensions needed | `analysis/dimensions/` |
| 3 Expect | Simple ordinal combiner built | `analysis/expectation.py` |
| 4 Compare | Initial ranking and hysteresis built | `analysis/comparison.py` |
| Evaluation | Built | `backtest/` — forward excess return, asymmetric loss, coverage |

The new layered pipeline separates per-company measurement from cross-sectional normalization.
The existing `AnalysisPipeline` remains available for legacy single-company explanatory reports.

## Principal Risks

### Overfitting

This is the dominant statistical risk. Observations are far scarcer than they look: stocks are
correlated with each other and with the market, and overlapping forward-return windows are
serially correlated, so the effective sample size is a small fraction of the raw row count. A
combiner with several free weights, tuned on the full history, will fit noise and look excellent.

Countermeasures:

- Prefer equal or fixed weights until evidence demands otherwise; each added parameter must earn
  its place.
- **Walk-forward validation only** — fit on data up to a date, evaluate strictly after it.
- Hold out a period never used for tuning.
- Judge on the asymmetric loss *and* coverage together. A model can trivially reduce loss by
  abstaining, so abstention must be visible.
- Treat a large in-sample improvement as a warning sign, not a success.

### Look-ahead bias, including through AI tools

Look-ahead bias does not fail loudly; it produces excellent results and worthless parameters.
Layer-1 and price handling already guard against the classical forms.

**Language models introduce a subtler and more dangerous form.** A model with a knowledge cutoff
later than the as-of date already knows what happened. Asking it to characterise sentiment or
prospects "as of" a past date will return an answer contaminated by hindsight, and the
contamination is invisible — it simply looks like a strong signal.

If AI tools are used for layer-2 scores:

- Supply only documents timestamped on or before the as-of date, and instruct the model to use
  nothing else.
- Ask it to **extract or summarise provided text**, never to recall events from memory.
- Prefer structured extraction from point-in-time sources (filings, dated news) over open-ended
  judgement.
- Record the exact inputs so a score can be audited later.
- Watch for the tell: a signal that predicts the *past* better than the future is leaking.

### Unfalsifiable dimensions

"Technology trend" and "public opinion" are easy to describe and hard to measure. Each needs an
operational definition and a standalone backtest before it is trusted, or it becomes a channel
for the analyst's prior beliefs.

### Survivorship bias

A universe chosen from today's successful companies excludes everything that failed, which
flatters any strategy. Test universes must deliberately include names that de-rated, stagnated,
or declined.

## Suggested Build Order

Ordered by evidence strength and implementation cost, cheapest and best-supported first.

1. **Score contract** — direction, scale, missing-value handling. Prerequisite for everything in
   layer 3.
2. **Profitability / quality and financial strength.** Computable now from data already cached;
   among the better-supported effects in the empirical literature.
3. **Momentum / market expectation.** Computable now from price history.
4. **Backtest each dimension standalone** before combining any of them.
5. **Layer 3, equal-weighted first.** Establishes a baseline that any cleverer combiner must beat.
6. **Layer 4 ranking**, with hysteresis and costs.
7. **Stable Layer-4 report/API contract** for the separate trading system.
8. **Step 0 market discovery**, after detailed candidate analysis can be trusted and evaluated.
9. **Industry/technology trend** — needs a new data source.
10. **Sentiment / public opinion last** — weakest evidential support, hardest to make point-in-time,
   most exposed to AI look-ahead.

Valuation deliberately does not lead this list. The current valuation signal is close to circular
— it reduces to "cheaper than a hand-picked peer set" — and cheapness alone is precisely the
signal that misjudges companies whose growth justifies a premium multiple.

## Open Questions

1. What replaces the current peer-multiple valuation signal once the backtest shows its limits?
2. Should layer 3 emit one blended expectation, or keep short- and long-horizon views separate all
   the way to layer 4?
3. How should a dimension with no data be handled in the combiner — drop it, or fall back to a
   neutral cross-sectional rank?
4. Is a paid fundamentals source warranted? Public SEC data cannot supply forward estimates, and
   several dimensions want them.
5. How wide should the layer-4 dead band be, and should it be tuned or set from tax and cost
   assumptions?
6. What exact liquidity, price, market-capitalization, and listing-history gates define the first
   U.S. common-stock universe?
7. If threshold relaxation still cannot find the requested minimum without accepting weak or
   incomplete companies, may Step 0 return fewer than the requested minimum?
8. What source and taxonomy define point-in-time industry and business-peer membership?
9. Which candidate-selection horizon should Step 0 optimize: short, long, or separate short- and
   long-horizon shortlists?
10. What fields will the Trading System provide back as optional portfolio context, and what
    versioned JSON envelope will it consume?
