# Floorline AI

Describe a futures day trading strategy in plain English and see whether it would have passed a prop firm
evaluation, and if not, which rule ended it.

"Floorline AI" is a working name. This is an educational tool, not financial advice. It is not affiliated with any
prop firm.

![Demo result on synthetic prices: a pass rate across start dates and the most common cause of failure](docs/images/demo-result.png)

![Demo price chart on synthetic prices, with one trade's entry, exit, stop and target](docs/images/demo-price-chart.png)

Both screenshots come from the public demo page (`/demo`), which uses **random, made-up prices**. They are not
market results.

## How it works

1. You describe a setup. Claude turns it into exact rules, and you check and confirm them.
2. Claude writes one function that marks entry signals. It runs in an E2B sandbox with no internet and no keys, and
   is checked for using future prices.
3. Our own Python fills the trades, takes off costs and applies the evaluation's rules, starting a new evaluation on
   every trading day. No AI calculates results.
4. You get the historical pass rate, the rule that failed most, the trades on a price chart and a short AI review.

## Limits

- A historical pass rate is not the chance that you will pass.
- One-minute bars don't show the order of prices inside a minute. The worst order is assumed, and both are compared.
- Fills, slippage and commissions are estimates. Real trading differs.
- The look-ahead check catches common mistakes. It is not proof.
- Not supported: resting entry orders, exits on an indicator or after a time, partial profits, overnight holds.
- Markets: ES, MES, NQ and MNQ. Presets: Topstep 50K and Apex 50K (Tradovate rules). Firms change their rules, so
  check them on the firm's own site.
- Topstep's limits around news releases are not modelled.

The plan is in [CLAUDE.md](CLAUDE.md).

## What you need

- Python 3.11 or newer
- Node.js 24.15 or newer (22.22.2+ also works)
- PostgreSQL, running
- API keys for [Anthropic](https://platform.claude.com) and [E2B](https://e2b.dev) to run tests. You can open the
  site without them. Make the synthetic data and prepare the sandbox (both below) before your first test.

## Set up (first time)

Run these from the project root.

1. Create a virtual environment and install the backend:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-dev.txt
   ```

2. Create your settings file, then open `.env` and fill it in:

   ```bash
   cp .env.example .env
   ```

3. Create the database and its tables:

   ```bash
   createdb backtest_copilot
   alembic upgrade head
   ```

4. Install the frontend:

   ```bash
   cd frontend && npm install
   ```

## Run

Use two terminals, both starting in the project root.

```bash
source .venv/bin/activate
uvicorn backend.api:app --reload --port 8000
```

```bash
cd frontend && npm run dev
```

Open http://localhost:5173.

## Update an existing copy

After pulling changes, with the virtual environment active:

```bash
pip install -r requirements-dev.txt
alembic upgrade head
cd frontend && npm install
```

`alembic upgrade head` is safe on a database made before migrations were added. It keeps your accounts and backtests.

## Futures data

Prices are stored in `data/`, which is never committed. Run these from the project root with the virtual environment
active. Dates are trading days, and both ends are included.

To develop without buying anything, make random bars. They are stored separately from real ones:

```bash
python -m backend.market_data synthetic ES NQ --start 2023-01-02 --end 2024-12-31
```

### Real prices, with your own Databento key

This repository contains no market data. To test on real prices you need your own
[Databento](https://databento.com) account, and its licence decides what you may do with the data. A personal
licence does not let you show the data, or results made from it, to anyone else.

Add `DATABENTO_API_KEY` to `.env`, then ask for the exact price. This is free:

```bash
python -m backend.market_data quote ES MES NQ MNQ --start 2023-01-03 --end 2024-12-31
```

Downloading **costs money**. It stops before buying a symbol that would go over your limit, and it won't buy the same
file twice:

```bash
python -m backend.market_data download ES --start 2023-01-03 --end 2024-12-31 --max-cost 5
python -m backend.market_data import ES --start 2023-01-03 --end 2024-12-31
```

To make the website use the imported prices, set `MARKET_DATA_SOURCE=databento` in `.env` and restart the server.
A test then sends price bars to E2B, and figures from the results to Anthropic. Check that your licence allows that.

`import` prints a coverage report: missing days, gaps, contract rolls and any bars it left out. Nothing is filled in. To
see it again, run `python -m backend.market_data report ES`.

## Accounts and the demo

`SIGNUPS` in `.env` is `open`, `waitlist` or `closed`. Unset, it is open on your computer and closed in production.
To make an account while sign-ups are closed:

```bash
python -m backend.users create you@example.com
```

It asks for the password without showing it. Never put a password in the command itself.

The demo page shows saved results from random prices. After changing the engine, rebuild it:

```bash
python -m backend.demo
```

## Try the engine

This runs one built-in example strategy (an opening range breakout) through an evaluation, starting on every trading day.
Make the synthetic data above first. `--commission` is dollars per contract, per side; use your own broker's figure.

```bash
python -m backend.engine ES --preset topstep-50k --commission 2.50
```

Synthetic prices are random, so the result says nothing about a real strategy. After importing real prices, add
`--source databento --trades 20` to list trades you can check against a chart.

## Test a strategy written in plain English

This uses your Anthropic and E2B accounts, so it costs a little each time. Make the synthetic data above first.

Prepare the sandbox once. Generated code runs there, with no internet access and no keys:

```bash
python -m backend.pipeline build-sandbox
```

Check that Claude reads 15 example strategies correctly:

```bash
python -m backend.pipeline examples
```

Then try your own. It asks about anything unclear and shows the rules it understood before it runs:

```bash
python -m backend.pipeline try "ES 5 minute opening range breakout, stop at the other side of the range, target 2R" --preset topstep-50k --commission 2.50 --show-code
```

The website does the same thing. Its routes are listed at http://localhost:8000/docs while the backend is running.
Run one server process only: tests run inside it. Variables already set in your terminal override `.env`, so if a key
is rejected, check there first.

## Check your changes

```bash
pytest
ruff check .
```

```bash
cd frontend
npm test
npm run typecheck
npm run lint
```

Tests use a temporary database and fake keys. They never touch your real data or call paid services.

## Put it online

See [docs/DEPLOY.md](docs/DEPLOY.md).

## Change the database

1. Edit `backend/models.py`.
2. Run `alembic revision --autogenerate -m "describe the change"`.
3. Read the new file in `migrations/versions/` before running it.
4. Run `alembic upgrade head`.

## Rename the product

Change the name, tagline and support email in `frontend/src/config/brand.ts`. The social preview image
(`frontend/public/social-preview.png`) and the logo files in `brand/` contain the name too, so they need to be remade.
