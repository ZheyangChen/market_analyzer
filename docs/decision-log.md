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

## 2026-07-24: Scoring Thresholds Are Learned, Not Hardcoded

Decision: Evaluation metrics and scoring thresholds in the Market Analyzer are tunable parameters, evolved by testing against historical data, rather than fixed constants chosen by hand.

Reasoning:

- Hand-picked cutoffs are unjustified magic numbers, and replacing one set with another is not progress.
- Backtesting settles questions that argument cannot, such as whether a peer-relative cheapness signal predicts anything.
- Every decision boundary therefore lives in a single parameters object so a tuning loop can sweep it.

Constraint:

- Backtests must be point-in-time. Look-ahead bias fails silently and flatteringly, so it has to be designed out from the start rather than patched later.

## 2026-07-26: Analysis Is Structured As Four Layers

Decision: The Market Analyzer reasons in four separable layers — collect, score by dimension, form an expectation using information beyond the individual stock, then compare candidates against each other. Recorded in full in [Market Analyzer Methodology](tools/market-analyzer-methodology.md).

Reasoning:

- Compressing many unlike kinds of information into a single buy/sell answer in one step hides the reasoning and makes failures impossible to diagnose.
- Layering keeps each step inspectable, individually testable, and separately replaceable.
- Choosing between stocks is inherently a relative problem, so a dedicated cross-sectional comparison layer is needed rather than judging each stock in isolation.

Constraint:

- A dimension score may not enter the expectation layer until it has a precise definition, a point-in-time guarantee, a standard scale and direction, an explicit missing state, and demonstrated standalone predictive power.

## 2026-07-26: Market Analyzer Has Two Entry Modes And No Execution Role

Decision: The analyzer accepts either a user-supplied candidate list or no list. With no list it
runs a Step-0 market screen to select potential candidates, optionally respecting a requested
candidate-count range. Both modes then use the same four-layer detailed analysis.

Reasoning:

- User-supplied analysis and market-wide discovery are different entry workflows but should not
  duplicate the expensive analysis pipeline.
- Candidate stocks must remain distinct from the broader peer/reference universe used for
  comparison and normalization.
- Every candidate needs overall strategy scores, component scores, and detailed evidence so the
  result is useful both to a person and to another package.

Constraint:

- The analyzer may research and improve its models with point-in-time historical data and produce
  buying/selling decision-support scores. It does not simulate a portfolio, size or place orders,
  connect to a broker, or execute trades. Those responsibilities remain in the separate Trading
  System.

## 2026-07-26: Candidate Discovery Uses Adaptive Thresholds And Dimension-Specific References

Decision: In market-discovery mode, candidate-count ranges are targets governed by an adaptive
quality threshold. Step 0 begins with a strict outlier threshold, caps results at the requested
maximum, and relaxes the threshold in recorded steps when fewer than the requested minimum qualify.
Each score dimension selects a reference universe appropriate to what it measures.

Reasoning:

- Returning the maximum automatically would ignore whether the last candidates are genuinely
  distinctive.
- Literal multiples of an average are not robust across signals with outliers or negative values;
  percentile or robust standardized thresholds preserve the intended behavior more reliably.
- Market momentum and macro regime require broad references, while profitability, technology,
  financial structure, and valuation require business-appropriate peers.

Constraint:

- Reference policies, threshold relaxation, and eligible-universe membership must be explicit,
  point-in-time, reproducible, and included in reports.
- Internal normalized scores use `[0, 1]`; human-facing reports display `0–100` without describing
  the score as a probability.
