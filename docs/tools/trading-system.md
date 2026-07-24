# Trading System Tool

## Location

Separate companion repository; it is not included in this public repository.

## Current Role

Research, backtesting, paper-trading, and future execution framework.

## Main Entry Points

- `python main.py`
- `python examples/mock_run.py`
- `python examples/backtest_simple.py`
- `python examples/backtest_historical.py`
- `python examples/plot_prices.py`
- `trading-data latest`
- `trading-data history --symbol AAPL --period 6mo --interval 1d`
- `trading-storage trades --limit 10`
- `trading-storage snapshots --limit 3`

## Core Architecture

The core trading loop is:

```text
MarketDataProvider
  -> Strategy
  -> Signal
  -> PortfolioManager
  -> Order
  -> RiskManager
  -> OrderExecutor
  -> OrderResult
  -> TradeStorage / PortfolioSnapshot
```

Important modules:

- `src/trading_system/engine.py`
- `src/trading_system/models.py`
- `src/trading_system/data/`
- `src/trading_system/strategies/`
- `src/trading_system/portfolio/`
- `src/trading_system/risk/`
- `src/trading_system/execution/`
- `src/trading_system/storage/`
- `src/trading_system/backtest/`
- `src/trading_system/visualization/`

## Main Capabilities

- Yahoo Finance data via `yfinance`
- market data service and cache
- mock market data provider
- strategy interface and moving-average crossover example
- portfolio sizing
- hard and strategy-specific risk limits
- paper execution
- SQLite trade and snapshot storage
- backtesting engine
- plotting and report helpers

## Strengths

- Clean separation between data, strategy, portfolio, risk, execution, and storage.
- Suitable for experimentation.
- Has mock data and backtesting path.
- Has paper-trading execution.
- Has storage for trades and portfolio snapshots.

## Weaknesses / Risks

- Less operationally hardened than Market Alerts.
- Strategy set is still basic.
- Test coverage needs to be much stronger before live trading.
- No robust scheduler/daemon loop yet.
- No real broker integration yet.
- Risk controls are useful but not sufficient for real-money automation.

## Desired Future Role

This should become the research, backtesting, signal, paper-trading, and eventually controlled execution subsystem.

It should own:

- strategy experiments
- historical backtests
- signal generation
- paper trading
- portfolio simulation
- risk-model experiments
- trade logs
- performance analytics

It should not own:

- casual market notifications
- phone digest formatting
- general market calendar reminders

## Integration Contract Candidates

Future general assistant should be able to request:

- latest paper-trading status
- strategy signals
- backtest results
- risk rejections
- portfolio snapshots
- recent trades
- performance summary
