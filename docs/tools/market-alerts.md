# Market Alerts Tool

## Location

Separate companion repository; it is not included in this public repository.

## Current Role

Operational market-awareness tool. It sends regular market snapshots, emergency market-move alerts, and calendar/digest notifications.

## Main Entry Points

- `./market-monitor report --config config/config.local.json`
- `./market-monitor notify --config config/config.local.json`
- `./market-monitor emergency-check --config config/config.local.json`
- `./market-monitor calendar-notify --config config/config.local.json`
- `./market-monitor close-digest --config config/config.local.json`
- GitHub Actions workflow: `.github/workflows/market-monitor.yml`

## Main Capabilities

- watchlist and index monitoring
- symbol aliases, e.g. `BRK.A -> BRK-A`, `BYD -> BYDDY`
- quote fetching through public Yahoo/Stooq endpoints
- regular phone notifications through ntfy
- emergency threshold alerts
- duplicate emergency-alert suppression
- market calendar generation
- FOMC and options-expiration event handling
- early OpenAI-powered market-close digest
- GitHub Actions scheduling when the local Mac is off

## Strengths

- Already useful day to day.
- Has remote scheduling through GitHub Actions.
- Has notification delivery.
- Has state persistence for duplicate alert suppression.
- Has practical watchlist/config conventions.

## Weaknesses / Risks

- Most implementation is concentrated in `src/market_monitor/cli.py`.
- Data fetching, formatting, notifications, state, calendar, and AI digest are coupled.
- Public no-key quote endpoints may be fragile.
- Test coverage is minimal.
- It is not yet a clean reusable library for other tools.

## Desired Future Role

This should become the market-status and notification subsystem.

It should own:

- scheduled market snapshots
- intraday emergency alerts
- market calendar reminders
- close digest
- phone notification delivery
- concise daily market reporting

It should not own:

- strategy backtesting
- portfolio simulation
- broker execution
- order approval logic

## Candidate Refactor

Keep the CLI behavior stable, but split internals:

```text
market_monitor/
  cli.py
  config.py
  symbols.py
  quotes.py
  calendar.py
  alerts.py
  notifications.py
  reports.py
  ai_digest.py
  state.py
```

## Integration Contract Candidates

Future general assistant should be able to request:

- latest snapshot summary
- threshold alerts
- emergency alert state
- watchlist movers
- calendar window
- close digest markdown
