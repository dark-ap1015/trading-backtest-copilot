# CLAUDE.md

Instructions for refactoring this repository into a prop firm backtester for futures day traders.
Read this whole file before starting a phase. Update it when a decision changes.

- **Working name:** Floorline AI (not final; see section 3)
- **Current phase:** 0 to 5 are approved. Phase 6 is in progress: private use and a public synthetic demo.

---

## 1. What we are building

A web app where a futures day trader describes a strategy in plain English and gets an answer to one question:

> **Would this strategy have passed my prop firm's evaluation, and if not, which rule killed it?**

A normal backtester ranks strategies by profit. Prop traders fail for a different reason: they hit the drawdown
floor before they reach the target. Every screen, metric and AI response should serve that question.

**The user:** trades ES, NQ or their micros intraday, is paying for evaluations, has probably failed some, and does not code.

**What makes it different:** plain-English backtesting exists (TradeZella and others), and so do prop rule
simulators (BacktestingMax, PropFirmBacktester and others). Do not claim to be the first or only one. We compete on:

1. **Pass rate, not one lucky run.** Test the evaluation from every possible start date in the data.
2. **The reason for failure.** Show the exact trade, time and rule that ended the account.
3. **Honesty.** Show assumptions, costs and uncertainty. Never flatter a strategy.

**In scope:** intraday CME Group futures, evaluation rules, strategy refinement.

**Out of scope unless the owner asks:** stocks, forex, crypto, options, swing trading, broker connections, live
trading, trade journaling, manual bar replay, payments, Google/Apple sign-in, funded-account payout modelling.

---

## 2. Rules for working on this project

1. **Work one phase at a time** (section 12). At the end of each, show what changed, what you tested and what is
   unverified, then wait for approval.
2. **Read existing code before changing it.** Section 4 is a snapshot and may be out of date.
3. **Never invent market data, prop firm rules, testimonials, user counts or performance results.** Label sample data
   as sample data wherever it is visible.
4. **An LLM never calculates trading results.** All fills, P&L, drawdown and pass/fail come from tested Python.
5. **Do not delete user data or drop tables** without explicit approval.
6. **Keep secrets out of git, logs, chat and frontend code.** They live in `.env`; document names only in `.env.example`.
7. **Ask before** adding a paid service, buying data, or adding a major dependency not listed in section 11.
8. The owner is learning. Explain decisions in plain language and give exact commands to run.
9. Prefer the simple option. Do not add queues, caches, microservices or abstractions before they are needed.

---

## 3. Brand

### Name
Use **Floorline AI** as the working name: the *floor line* is the drawdown level that ends a prop account, and it is
the line we draw on every equity chart. Before launch the owner must check the domain, social handles and trademarks.
A quick web search is not clearance.

Put the name, tagline and support email in one file (`frontend/src/config/brand.ts`) so a rename is a one-file change.
Never hardcode the name elsewhere in the frontend.

### Logo
- **Idea:** an equity line climbing in steps above a flat floor line. Two shapes only.
- Deliver an SVG mark, a mark + wordmark lockup, a version for dark backgrounds, and a favicon.
- It must be recognisable at 16px and work in one colour. No gradients, bulls, bears, rockets or candlesticks.
- **Final:** "Open steps", chosen by the owner. Files are in `brand/`; the website uses `components/Logo.tsx`.

### Voice
Direct, calm and specific, like a trader who has failed evaluations and learned from it. Short sentences.
Never promise profit, funding or passing. Avoid "guaranteed", "beat the prop firm", "crush it" and "revolutionary".

---

## 4. Current repository (snapshot, December 2026)

**Backend** (`backend/`, FastAPI, run from the repo root)

| File | Does |
|---|---|
| `api.py` | App setup, login routes, and read-only routes for old backtests |
| `runs_api.py` | `/setup`, `/strategies/parse`, `/runs`, `/runs/{id}`, `/runs/{id}/chart`, `/runs/{id}/final-check` |
| `private_use.py` | Whether real data may be used on this server |
| `accounts.py`, `users.py`, `mail.py` | Waitlist, account deletion, the terminal command, waitlist emails |
| `demo.py` | Builds the public demo's saved results from random prices |
| `pipeline/` | Reading a strategy, signal code, sandbox, look-ahead check, results, review, background worker |
| `auth.py`, `rate_limit.py` | Email login, bcrypt hashing; in-memory limits (single server only; use the real client IP behind a proxy) |
| `settings.py`, `db.py` | Settings from `.env`; SQLAlchemy engine |
| `models.py` | `User`, `Run`, `StrategyDraft`, and the old `Backtest` |
| `engine/` | Contracts, sessions, bars, `trades.py` (fills and costs), `evaluation.py` (prop rules, pass rate), `profiles.py` |
| `presets/` | One JSON file per firm account and version. Version 3 of each is verified |
| `market_data/` | Databento importer, checks, Parquet storage, synthetic bars, chart window, command line |

**Frontend** (`frontend/`, React 19 + Vite, TypeScript, Tailwind, react-router). Tokens and button styles are in `src/index.css`

| File | Does |
|---|---|
| `App.tsx`, `session/` | Routes and login state |
| `pages/Landing.tsx`, `Demo.tsx`, `AuthPage.tsx`, `LegalPage.tsx` | Public pages |
| `demo/` | Saved synthetic results. Never edit by hand |
| `pages/Workspace.tsx`, `workspace/` | The signed-in app: builder, results, price chart, history, compare, legacy |
| `charts/` | Balance and floor chart, plus labelled sample numbers |

The old stock backtester and the correlation feature were removed in phase 5. Its saved backtests stay in the database and show as Legacy.

`brand.inDevelopment` in `frontend/src/config/brand.ts` shows an "in development" notice on the landing page and app. Keep
it on until the public launch. The Risk page has the CFTC Rule 4.41 statement, copied from ecfr.gov.

---

## 5. Design system

The owner's design rules, turned into requirements. TradeZella is inspiration for *structure and clarity only*. Do not
copy its text, images, logo, illustrations or purple palette.

### 5.1 Visual hierarchy
- Each section has **one** most important element, and it is clearly the largest and boldest. Quieten everything else.
- Each screen has **one** primary action. If two buttons compete, one is wrong.
- **No ghost buttons.** Never use an outline-only button. Secondary actions use a solid tinted fill or a plain text link.
- Test: blur the page. The headline and the primary button should still stand out.

### 5.2 Colour (60-30-10)

| Share | Role | Token | Hex |
|---|---|---|---|
| **60%** neutral | Page background | `canvas` | `#F6F7F9` |
| | Cards, inputs | `surface` | `#FFFFFF` |
| | Main text | `ink` | `#101828` |
| | Secondary text | `muted` | `#4A5568` |
| | Input borders | `border-strong` | `#7B8794` |
| **30%** brand | Links, selected states, icons, equity line | `brand` | `#143A6B` |
| | Secondary buttons, quiet panels | `brand-tint` | `#E3ECF7` |
| | Dark sections, footer | `navy` | `#0C2340` |
| **10%** accent | Primary buttons only | `cta` | `#FFB020` |
| | Primary button hover | `cta-hover` | `#F29F05` |

Meaning-only colours, never decoration: `profit` `#0B7A53`, `loss` `#C0262D`.

- Primary buttons are amber with `ink` text (9.7:1). **Never put white text on amber.**
- Amber is for primary actions only. Using it elsewhere weakens the button. Do not use it as text or as the only
  boundary of an element on white (1.8:1).
- Every text pairing above on its intended background is at least 5:1. Keep new pairings at 4.5:1 or better for
  text, and 3:1 for control borders and chart lines.
- Light theme only for now. Define colours as tokens so a dark theme can be added later.

### 5.3 Typography
- **Headings:** Archivo, weight 700. **Body, buttons and numbers:** IBM Plex Sans, 400/500/600.
- Self-host through Fontsource. Use `font-variant-numeric: tabular-nums` for figures in tables and metrics.

| Element | Desktop | Mobile | Use |
|---|---|---|---|
| `h1` | 60px / 1.05 | 38px | One per page: what the page is about |
| `h2` | 38px / 1.15 | 28px | Divides the page; makes sense read alone |
| `h3` | 22px / 1.3 | 20px | Card and step titles |
| Lead | 20px / 1.5 | 18px | One short paragraph below the `h1` |
| Body | 16px / 1.6 | 16px | Max line length about 65 characters |
| Small | 14px / 1.5 | 14px | Labels and table text; never smaller |

Never skip heading levels to get a size.

### 5.4 Layout
- 8px spacing scale. Content max width 1200px. Section padding 96px desktop, 56px mobile.
- Radius: 8px for controls, 14px for cards. At most one subtle shadow style.
- Do not turn every piece of content into a card. Prefer spacing and alignment.
- Must work from 360px wide with no sideways page scroll. Wide tables scroll inside their own container.

### 5.5 Accessibility (WCAG 2.2 AA is the minimum)
- Everything works by keyboard, with a clearly visible focus ring.
- Every input has a permanent visible label. A placeholder is not a label.
- **Never use colour alone.** Pair pass/fail and profit/loss with a word, sign or icon.
- Charts have a text summary, and trade data is available as a real table.
- Errors say what happened and how to fix it, and are announced to screen readers.
- Tap targets are at least 44px high. Respect `prefers-reduced-motion`.

---

## 6. Landing page (`/`)

### First five seconds
A visitor must know **what it is**, **that it is for them**, and **what to click**.

### Header
Sticky, on a solid background. Logo at the far left. On the right: **Log in** (text link), then one amber button that
follows `SIGNUPS`: **See the demo** (closed), **Join the waitlist** (waitlist) or **Get started** (open).
On desktop, small anchor links in the middle: How it works, Pass rate, FAQ. On mobile, keep the logo and that button
visible and put the rest in a menu. Signed-in users see **Open app** instead.

### Sections, in order

1. **Hero**
   - `h1`: "Find out if your strategy survives the prop firm rules."
   - Lead: "Describe your futures setup in plain English. We test it on historical data against your evaluation's
     drawdown, daily loss and consistency rules."
   - Primary button: **See the demo** while sign-ups are closed, otherwise **Test my strategy** (to sign up). Link:
     "See an example result" (scrolls to section 3).
   - Visual: a real product view with the equity line above the red dashed floor line, plus a result label.
2. **The problem**
   - `h2`: "A profitable strategy can still blow the account."
   - One simple chart: a trade runs up, the floor trails up behind it, price pulls back, and the account fails even
     though the trade closes green. This is the emotional centre of the page, so give it space.
3. **Example result**
   - A readable report: verdict, pass rate, the breach moment and one suggested change.
   - Label it "Sample data" until it can be replaced by a real engine run.
4. **How it works** (a real sequence, so number it): 1. Describe your setup. 2. Check the rules we understood.
   3. See if it passes, and what broke it.
5. **What you get:** pass rate across start dates, the exact breach, mini vs micro sizing, costs included. Lead with
   pass rate; do not use four identical cards.
6. **How we keep it honest:** next-bar fills, commissions and slippage on by default, worst-case order inside each
   bar, no peeking at future data, limits stated.
7. **FAQ:** Do I need to code? Which markets and firms? How accurate is it? Does passing here mean I will pass? Are you
   affiliated with any prop firm? (No.)
8. **Final call to action:** one sentence and one button, on navy.
9. **Footer:** Terms, Privacy, Risk disclosure, contact, non-affiliation statement.

### Copy rules
- `h2`s alone should tell the story. Paragraphs are at most 3 lines on desktop.
- Speak to the motivation: they are tired of paying for evaluations and want to know before they buy the next one.
- Only describe features that work. If something is not live, leave it out.
- No fake reviews, logos, counters, urgency or "As seen in". No pricing section until pricing exists.
- Set the page title, description, social preview image and favicon. The page must be fast; load charts lazily.

---

## 7. Sign up and sign in (`/signup`, `/login`)

`SIGNUPS` is `open`, `waitlist` or `closed`; unset means open in development and closed in production. The server
enforces it. While closed there are no sign-up buttons or waitlist wording, and existing accounts still log in. The
owner makes their account with `python -m backend.users create <email>`, which only takes the password hidden.

`/demo` is public: two saved examples built by `python -m backend.demo` from random prices, with no login, AI call or
stored price data. A test rebuilds them and compares. Rebuild after any change to results.

Based on the owner's reference screenshots: a soft, light background with one centred white card (about 480px wide).

**Sign up, top to bottom:** logo mark; `h1` "Create your account"; one line of support text; Email; Password with a
show/hide control and its requirements; full-width amber **Create account**; an unticked "Send me product updates"
checkbox; Terms and Privacy line; "Already have an account? **Log in**".

**Sign in:** logo mark; `h1` "Log in"; Email; Password; "Forgot password?" link; full-width amber **Log in**; "New here?
**Create an account**".

- **No Google or Apple buttons yet, and no "or" divider.**
- **Email and password only.** Drop username from the UI and log in by email. Lowercase and trim emails and enforce
  case-insensitive uniqueness. Keep existing users working: check for duplicates before migrating and make `username`
  nullable rather than deleting it.
- The checkbox is opt-in rather than the reference's "Don't send me" version. It is clearer and safer legally.
- Show "Forgot password?" only once it works. It needs an email provider and single-use, expiring, hashed tokens.
  Until then, omit it rather than ship a dead link.
- Submit on Enter, use a real `<form>`, set `autocomplete` values, and disable the button while sending.
- Use one generic message for bad credentials, and rate limit sign in, sign up and reset.
- Do not take users to an empty dashboard. After sign up, open the builder with an example ready to run.
- Terms, Privacy and Risk pages need real text. Mark drafts "Draft - needs legal review"; do not launch with drafts.

---

## 8. The app workspace (`/app`)

**Before a run: one focused column**
1. **Account rules bar:** firm/preset, account size, drawdown type, target, daily loss limit. Always visible and editable.
2. **Strategy box** with 3 clickable examples and a note on what is supported.
3. **Clarifying questions**, only for things that change the result. Offer quick answers.
4. **Rules we understood:** a readable summary where every field can be edited. The user must confirm before any run.
   Mark anything we assumed as "Assumed".

**After a run: strategy on the left (about 1/3), results on the right (about 2/3); stacked on mobile**
1. **Verdict banner:** for example "Passed in 41% of 212 start dates" and the most common cause of failure.
2. **Key numbers:** pass rate, median days to pass, closest call to the floor ($), net P&L after costs, trade count.
3. **Equity chart with two lines:** account balance (brand, solid) and drawdown floor (loss, dashed). Mark the breach.
4. **Price chart** with entries and exits. Selecting a trade moves the chart to it.
5. **AI review** (section 10, step 5).
6. **Tabs:** Trades, Assumptions, Signal code (read-only).

**States to design, not just the happy path:** first visit, clarification needed, unsupported strategy, running, no
trades, too few trades, failed run, and run limit reached. While running, show real stages from the server, never a
fake progress bar. A user can leave the page and come back to the result.

**History:** saved runs with name, symbol, preset, verdict and date. Users can duplicate a run, change one thing and
compare the two side by side.

---

## 9. Futures and prop firm rules

### 9.1 Contract registry (`backend/engine/contracts.py`)

| Symbol | Tick | Tick value | Point value | | Symbol | Tick | Tick value | Point value |
|---|---|---|---|---|---|---|---|---|
| ES | 0.25 | $12.50 | $50 | | MES | 0.25 | $1.25 | $5 |
| NQ | 0.25 | $5.00 | $20 | | MNQ | 0.25 | $0.50 | $2 |
| YM | 1 | $5.00 | $5 | | MYM | 1 | $0.50 | $0.50 |
| RTY | 0.10 | $5.00 | $50 | | M2K | 0.10 | $0.50 | $5 |
| GC | 0.10 | $10.00 | $100 | | MGC | 0.10 | $1.00 | $10 |
| CL | 0.01 | $10.00 | $1,000 | | MCL | 0.01 | $1.00 | $100 |

Test that `tick * point_value == tick_value`. **Launch with ES, MES, NQ and MNQ.** Add the rest once those are proven.
These matched search results from cmegroup.com in December 2026; CME's own pages
would not load, so read them before release. Commission is a user-editable setting per contract, not a constant.

### 9.2 Time
- Store UTC. Apply all session logic in `America/New_York`, so daylight saving is handled.
- The CME trading day runs 18:00 to 17:00 ET, with a break from 17:00 to 18:00. Sunday evening belongs to Monday.
- Regular hours for equity index futures are 09:30 to 16:00 ET. Do not assume this for metals or energy.
- Use an exchange calendar for holidays and early closes.
- Every position is closed by the preset's flat time, and always before the session ends. No overnight holds.

### 9.3 Prop profile (data, not code)

Fields: `id`, `firm`, `label`, `account_size`, `profit_target`, `max_drawdown`,
`drawdown_mode` (`eod_trailing` | `intraday_trailing` | `static`), `drawdown_lock_balance` (nullable), `daily_loss_limit`
(nullable), `daily_loss_action` (`stop_for_day` | `fail`), `consistency_pct` (nullable), `min_trading_days`, `max_calendar_days` (nullable), `max_minis`, `max_micros`,
`flat_by_et`, `source_url`, `verified_on`.

Store presets as versioned files, save the full profile with every run so old results never change, and show
`verified_on` to users. **A preset cannot be shown publicly until its values are checked on the firm's own site.**

Presets are in `backend/presets/`. In December 2026 Claude read Topstep's help pages and set
version 2 from them. Apex's pages refuse automated requests, so the owner pasted the two evaluation pages for version 2.
In December 2026 the owner checked every value on the firms' pages. Version 3 of all three presets has a `verified_on`
date and is shown publicly. The Apex presets follow Tradovate; on Rithmic and WealthCharts the floor stops at $53,000.

| 50K evaluation | Target | Drawdown | Daily loss | Consistency | Size | Notes |
|---|---|---|---|---|---|---|
| Topstep | $3,000 | $2,000 end-of-day, locks at $50,000 | Optional $1,000, off in the preset | Best day at most 55% | 5 minis or 50 micros | No time limit; at least 2 trading days |
| Apex, end-of-day | $3,000 | $2,000 end-of-day, no lock on Tradovate | $1,000, stops the day | None | 6 minis or 60 micros, 30 days | Flat before 16:59 ET; 30 days |
| Apex, intraday | $3,000 | $2,000 intraday, no lock on Tradovate | None | None | 6 minis or 60 micros, 30 days | Flat before 16:59 ET; 30 days |

Topstep must be flat by 16:10 ET. It also limits new positions for 5 minutes either side of CPI, FOMC, NFP and PPI releases
(no minis, at most 3 micros), and can tighten limits in volatile markets. **The engine models neither**; see section 15. Apex's end-of-day evaluation lasts 30 calendar days. To change a preset, add a file with a
higher version; never edit an old one. An unknown contract limit stops the run instead of being guessed.

`consistency_basis` was dropped. "Best day over 55% of the target raises the target to best day / 0.55" and "best day at most
55% of total profit" give the same verdict once the target is reached.

Always offer **Custom**. Firm names are used only to describe rules: no firm logos and no implied partnership.

### 9.4 Account simulation

Run on every 1-minute bar while a position is open, including unrealized P&L and costs.

- **End-of-day trailing:** the floor rises only on the session's closing balance, but a breach is checked live.
- **Intraday trailing:** the floor follows the highest live equity, including open profit.
- **Static:** the floor never moves.
- The floor never goes down. If a lock balance is set, the floor stops there.
- **Daily loss:** measured from the session's starting balance, including open P&L; then apply `daily_loss_action`.
- **Consistency:** follow the preset. A miss normally delays passing rather than failing the account.
- **Pass:** target reached with every condition met. After a pass or fail, stop trading that account.
- On a breach, record the time, trade, rule, equity and floor. Liquidation includes slippage, so a loss can exceed the limit.

**Order inside a bar is unknown.** A 1-minute bar does not say whether the high or low came first. By default assume
the worst: the stop fills before the target, and the favourable extreme raises an intraday floor before the adverse
move is tested. Cap the adverse move at the stop when the stop would have closed the trade. Also run the favourable
order. If the verdict differs, tell the user it depends on data finer than 1 minute, and show the range.

How phase 3 does this (`backend/engine/trades.py`, `evaluation.py`):
- A trade depends only on prices, so trades are built once and every start date replays them against the account rules.
- Positions close at the open of the minute before the flat time. If bars run out first, they close at the last price.
- A signal is skipped, and counted, when there is no bar within 5 minutes, price is already past the stop or target, or a
  position is open.
- Breakeven and trailing stops move at the end of a minute and count from the next one.
- Entry commission counts from the fill. Exit commission and slippage count when the position closes.
- Passing is checked after each closed trade. Some firms may only confirm it at the end of the day.
- Raise `ENGINE_VERSION` when a change could alter any result, and save it with every run.

### 9.5 Pass rate
- Simulate a new evaluation starting on **each trading day** in the data, using the same confirmed strategy.
- Report passed, failed (by rule) and **unfinished** separately. Never drop unfinished runs or count them as passes.
- Show the number of start dates and trades. Neighbouring start dates share most of their trades, so they are not
  independent; do not present a normal confidence interval as if they were.
- Warn clearly below 100 trades, or when one trade or one day supplies most of the profit.
- Call it "historical pass rate". **Never call it a probability of passing.**

---

## 10. Backtest pipeline

**Keep** FastAPI, Postgres, Anthropic and E2B. **Change what the AI is responsible for.**

Today Claude writes the whole backtest, including fills and statistics, so two runs of one strategy can use different
maths and nothing can be tested. In the new design, **Claude writes only the entry signals, and our own tested engine
does everything that affects money.**

```
Plain English
  -> 1. Parse      Claude -> StrategySpec (validated JSON)  -> user confirms
  -> 2. Signals    Claude -> generate_signals() only
  -> 3. Sandbox    E2B runs it, no internet, no secrets     -> validated signal table
  -> 4. Engine     our Python: fills, costs, prop rules, pass rate
  -> 5. Review     Claude explains numbers already computed
```

**Step 1: Parse.** Use structured output into a Pydantic `StrategySpec`: symbol, bar size, direction, session window,
entry rules in plain words, stop, target, trailing/breakeven rule, sizing, max trades per day, flat time, assumptions,
questions, and unsupported items. Understand common terms: RTH/ETH, opening range, prior day high/low, VWAP, fair value
gap, break of structure, change of character, liquidity sweep, killzones. Terms such as "fair value gap" have several
definitions, so state the exact one used. If the engine cannot model something, say so. Never silently simplify it.

**Step 2: Signals.** Claude writes one function, `generate_signals(bars, params) -> DataFrame`, returning entry
direction, stop price and target price per bar. It never fetches data, sizes positions or calculates P&L.

**Step 3: Sandbox.** Prebuild an E2B template with pinned packages instead of running `pip install` each time. Create it
with `allow_internet_access=False`, a time limit, and no API keys or database access. Send only the bars needed. Treat
the returned table as untrusted: check columns, types, timestamps, row count and price sanity. On an error, let Claude
fix the code at most 2 times, then show a clear message.

**Look-ahead check (required for every run):** rerun the function on data cut off at several points. Signals before each
cut must be identical to the full run. If not, the code used future data; reject the result.

**Step 4: Engine** (`backend/engine/`, plain Python, no LLM, no network)
- A signal on bar `i` fills at the **open of bar `i + 1`**, never at the close of `i`.
- Market and stop orders pay slippage (default 1 tick per side). A stop that gaps fills at the worse price.
- Limit orders fill only if price trades at least 1 tick through them.
- Round prices to valid ticks. Calculate money in integer ticks or cents to avoid rounding drift.
- One position at a time in v1. The engine handles stops, targets, trailing, breakeven, sizing limits and flat time.
- Same inputs always give the same output. Save the engine version, data version, spec, profile, code and costs.
- We are **not** using vectorbt: rules that react to live equity inside a trade depend on the path and are clearer
  and easier to test in an ordinary bar loop. Optimise with Numba only if it proves too slow.

**Step 5: Review.** Send computed metrics, breach details and grouped stats (hour, weekday, direction, streaks), never raw
bars. Ask for: the verdict, the main cause of failure with the actual trade, and **one** change to test next. Do not
let it invent figures: every number shown must come from the data sent. For sizing advice, rerun the engine at the
other size and report the real result. Warn against repeated tweaking until a strategy passes (overfitting); keep the
most recent part of the data unseen and offer it as a final check.

**Running jobs.** A run can take minutes, so `POST /runs` saves a row and returns an id immediately. The work happens
outside the request, updating `status` and `stage` in Postgres, and the frontend polls `GET /runs/{id}`. Start with a
simple background worker. On restart, mark interrupted runs as failed so none stay stuck. Every query filters by owner.

How phase 4 does this (`backend/pipeline/`):
- **Reading:** one of four statuses: ready, needs_answers, unsupported, not_a_strategy. The spec is checked by our own rules, and a
  reply that breaks one is sent back once.
- **What signal code sees:** bars of the chosen size with regular hours and prior-day levels marked. It returns bar numbers, not times.
  We enforce the entry window and direction ourselves.
- **Look-ahead check:** a second sandbox gets the bars in pieces, oldest first, so later bars are not there to be used. We compare signals
  at about 8 to 13 points, chosen near signals, earlier the same day, and across the data. This catches common cheating, but it is not proof.
- **Unseen days:** the most recent 20% of days are kept back. Each test gets one final check on them, using the same code.
- **Review:** any number that isn't in the data sent is refused. After two tries the review is left out and the result is kept.
- **Half size:** when possible, the same trades are rerun at half the size. Mini vs micro is not compared yet.
- **Not supported yet:** resting entry orders, exits on an indicator or after a time, and partial profits. Claude must say so.
- **Limits:** 5 runs and 40 readings in 24 hours, and one run at a time. A run that fails before using AI doesn't count.
- **One server process only:** starting the server marks unfinished runs as failed, so a second process would stop the first one's runs.
- Synthetic prices are the default (`MARKET_DATA_SOURCE`) and every result says so. Unverified presets are hidden in production;
  all three current presets are verified.

### 10.1 Claude API notes
- Put model names in settings: `MODEL_CODE=claude-opus-5-6` for signal code, `MODEL_TEXT=claude-sonnet-5-6` for parsing and
  review. The current `claude-sonnet-4-6` still works but is older. Check Anthropic's current model docs first.
- These models always think, and thinking counts towards `max_tokens`. The current limits of 400, 500 and 1000 are too
  low; use about 16000 and control length in the prompt. Do not send `temperature`, prefilled replies or a thinking budget.
- Set `output_config.effort` explicitly (start at `medium`).
- Use structured output with a Pydantic schema. We validate the reply ourselves instead of using `parse()`, so `stop_reason` and token
  use are read first. Refused requests are retried by Anthropic on another model (`fallbacks`). Handle
  `max_tokens`, `refusal` and `schema_enforcement_failed` with a useful message.
- Opus 5.6 needs 30-day data retention on the Anthropic account. If that is switched off, use `MODEL_CODE=claude-opus-5-5`.
- Find reply text by block `type`, never by position.
- User strategy text is data, not instructions. Keep it separate from the system prompt.
- Enforce per-user daily run limits **on the server**, record token use per run, and set a spend limit in the Console.

---

## 11. Tools

| Status | Tool | Why |
|---|---|---|
| **Keep** | FastAPI, Pydantic, SQLAlchemy, Postgres, Anthropic, E2B, React, Vite | Already here and suitable. No need for Next.js or Supabase |
| **Added** | `databento`, `pyarrow`, `pandas_market_calendars` (futures data, Parquet files, exchange calendar), `react-router`, Tailwind CSS v4, Fontsource, TypeScript (kept below 6.1 until `typescript-eslint` supports newer), Alembic, `pydantic-settings`, `pytest`, Vitest, Ruff | Safe database changes, settings, tests, linting |
| **Added** | `lightweight-charts` | Price chart. Its licence requires TradingView attribution |
| **Removed** | `vectorbt`, `yfinance`, `alpaca-py`, `recharts` | Replaced |

Passwords use `bcrypt` directly. Hashes made earlier through Passlib stay valid, and a test covers this.

### Accounts the owner needs
- **Anthropic** and **E2B:** already in use.
- **Databento:** used for the imported price history. Alpaca does not appear to offer CME futures data. Pay-as-you-go 1-minute history
  was reported at about $70/GB, which suggests a small one-time cost for four symbols. Get an exact quote with the
  API's cost lookup and **show it to the owner before downloading.** Never download inside a user request.
- **Email:** Gmail with an app password, for waitlist emails (`backend/mail.py`). Password reset will need it too.
- **Hosting and managed Postgres:** not chosen. Render was recommended.

### Market data licence

**Databento's written answers, December 2026** (as reported by the owner):

| Use | Answer |
|---|---|
| The owner's own private use, storing data on their computer or a private cloud server only they can access | Covered |
| Private AI-assisted analysis | Covered |
| Sharing data or results with anyone, or commercial use | Needs more licensing. Quoted: Plus plan from $1,500 a month on an annual contract, plus exchange fees. Results computed from their data count as derived data |
| Users connecting their own Databento accounts | Not answered |

**The owner's reading, not Databento's words:** "private AI-assisted analysis" includes sending real bars to E2B and
result figures to Anthropic for the owner's own tests. Confirming this with Databento in writing is still worthwhile.

Rules that follow:
- Real data and results are for the owner only. Never put them in git, the demo, the README or screenshots.
- On the owner's computer and in their own private tests, real data may go to E2B and Anthropic.
- In production it needs `PRIVATE_USE_DATA=true`, sign-ups closed and exactly one account. This is checked at startup,
  before every test and before showing results (`backend/private_use.py`).
- `ALLOW_PUBLIC_MARKET_DATA` is only for public display with a licence that says so.
- A public or paid product needs a new licence (Databento, another source or CME directly) or users' own data.

### Data handling
- Store 1-minute bars as Parquet, by symbol and year, outside git (`data/` in `.gitignore`).
- Build longer bars from 1-minute bars, within sessions.
- Use a volume-based continuous contract, and keep the underlying contract for each bar. Do not let a contract roll look
  like a price move: flag roll days, and calculate prior-day levels from the same contract.
- Validate on import: gaps, duplicates, zero or bad prices, session boundaries. Report coverage; never fill silently.
- For development, use a small generated dataset, clearly named synthetic. Never show its results as real.

How phase 2 does this (`backend/market_data/`):
- Databento's continuous contract (`ES.v.0`) is expected to switch at midnight UTC, inside a trading day. On a roll day we
  keep only the new contract, so the first hour or two is left out and counted.
- Prior-day levels are empty on a roll day, because we don't have the new contract's previous day. Do not fill them with the
  old contract. "Prior day" means the last day the US stock market was open.
- Bars outside the calendar's hours are left out and listed by date. `sessions.py` corrects the library where real bars
  showed it wrong: 2025-01-09 traded until 09:30 ET, and the day after Thanksgiving, Christmas Eve and July 3 close at
  13:15 ET. The list is by date (2022 to 2026), so add new years.
- First real import (December 2026): ES, MES, NQ, MNQ from 2022-01-03 to 2026-12-24, $25.76. Contracts switch at
  00:00 UTC. The long gap on 2025-11-28 is CME's data centre outage. Databento marks some days as reduced quality.
  See the market data licence above for what it may be used for.
- A day is "incomplete" with more than 2 regular-hours minutes missing or any gap over 60 minutes.
- An import with more than 1% bad bars is refused. `data_version` changes when any stored bar changes; save it with runs.

---

## 12. Phases

Stop for approval after each one.

**Phase 0: Foundation.** Fix `requirements.txt`, settings loading, env-based URLs/CORS, auth on `/trade-commentary`, and the
`SESSION_SECRET` default (required outside development). Add Alembic with a baseline of the current tables, `.env.example`,
test setup, TypeScript config and a README.
*Done when:* a fresh clone runs from the README, existing accounts still work, and tests and type checks pass.

**Phase 1: Brand and front door.** Logo options, design tokens, routes, landing page, sign up/sign in, logout, legal drafts.
*Done when:* it works at 360px, 768px and 1440px, by keyboard alone, with no ghost buttons, no contrast failures and
all sample data labelled. Send screenshots.

**Phase 2: Data and contracts.** Contract registry, sessions, importer, validation and synthetic data for tests.
*Done when:* DST changes, early closes and Sunday opens are tested, and a coverage report exists.

**Phase 3: Engine and prop rules.** Fills, costs, account simulation, pass rate, presets.
*Done when:* hand-calculated cases pass, including: each drawdown mode; an intraday breach on a trade that closes green;
floor lock; daily loss stop vs fail; stop and target in one bar; gap through a stop; consistency raising the target; forced
flat; unfinished evaluation. Compare several real trades against a chart with the owner.

**Phase 4: AI pipeline.** Parser, confirmation, signal generation, sandbox, look-ahead check, review, background runs, limits.
*Done when:* 15 example strategies (clear, vague, unsupported and nonsensical) behave correctly, and a deliberately
cheating signal function is rejected.

Seen in a December 2026 route test: a final check's review suggested a change based on the unseen days (skip Fridays).
Phase 5 decided that final checks suggest no changes.

How phase 5 does this:
- A copied test reuses the earlier signal code when the entry rules, market, bars, window, stop and target are unchanged.
- The equity chart is the SVG chart, showing one typical account after each trade. The price chart is `lightweight-charts`.
- Real prices and results are refused in production unless the licence rules in section 11 are met.
- Topstep's news-release limits are shown as "Not modelled", not simulated.
- The landing page keeps its made-up sample data. The demo page shows engine runs on synthetic prices.

A shell's own `ANTHROPIC_API_KEY` or `E2B_API_KEY` overrides `.env`. If a key is rejected, check that first.

**Phase 5: Workspace.** Everything in section 8. Replace the landing page sample with a real run if licensing allows.
*Done when:* someone new can go from sign up to understanding a result without help.
Approved by the owner before this was tried with a new user; still to do.

**Phase 6: Launch readiness.** Verified presets, data licence, legal review, rate limits, secure cookies, error monitoring,
backups, spend caps, deployment.

The first goal changed in December 2026, after Databento's answer: **the owner's own private use on real data, plus a
public demo on synthetic data.** Invited traders can only be offered synthetic prices until there is a licence.
*Done when:* the demo is public, the owner can log in at a real address and finish a test on real data, nobody else
can, spending is capped, errors reach the owner, and a backup has been restored.

- **Done:** hardening (limits, off switch, account deletion, safety headers, `/health`, error webhook, 14-day login),
  waitlist with Gmail emails, verified presets, closed sign-ups, the demo, private-use checks, `docs/DEPLOY.md`.
- **Deployment (needs the owner):** choose hosting (costs money) and a domain, deploy, test, restore a backup.
- **Before a public launch:** data licence, legal review, name check, password reset.
- Not built: confirming email addresses; uploading your own price data. Logging out clears the cookie, but a copied
  cookie works until it expires.

### Still to check from earlier phases
The cloud session that built phases 0 to 4 had no API keys and could not open these websites. Remove an item once it is done.

These need the owner:
- [ ] Open CME's four contract spec pages.
- [ ] Compare several real trades with a chart (the last part of phase 3).
- [ ] Databento: confirm in writing that E2B and Anthropic count as private use, and ask whether users may connect
  their own Databento accounts.
- [ ] Check the name, domain and trademarks, and have a lawyer review the legal pages.

On the owner's computer, never open, print or edit `.env`. Ask before running anything that costs money.

### Moving old data
Keep old rows in `backtests`; put new runs in new tables. Show old runs as "Legacy" and read-only, or hide them, as the
owner prefers. Do not convert them: they used different maths.

---

## 13. Trust and legal

- Show a hypothetical-performance disclaimer **next to** results, not only in the footer. Use the current wording in CFTC
  Rule 4.41 and NFA Rule 2-29 as the reference, copied from the official source, not from memory.
- State: educational tool, not financial advice, not affiliated with any prop firm, past results do not predict future results.
- A US-qualified lawyer should review the disclaimers, terms and whether personalised suggestions raise registration
  questions. Do not state that we are compliant.
- Never say or imply that a strategy "will pass".

---

## 14. Commands

```bash
# From the repo root with the virtual environment active
uvicorn backend.api:app --reload --port 8000
alembic upgrade head                                    # apply database changes
alembic revision --autogenerate -m "describe change"    # create one after editing models.py
pytest
ruff check .
python -m backend.market_data --help                    # futures data tools
python -m backend.engine --help                         # run the example strategy through the engine
python -m backend.pipeline --help                       # test a strategy written in plain English (uses AI credit)
python -m backend.users --help                          # make, approve and delete accounts
python -m backend.demo                                  # rebuild the public demo (free)

# From frontend/
npm run dev          # http://localhost:5173
npm test
npm run typecheck
npm run lint
npm run build
```

Run all the checks before finishing any phase. First-time setup is in `README.md`.

---

## 15. Open decisions for the owner

| Decision | Default until decided |
|---|---|
| Final name | Floorline AI |
| Support email | aarenpanbusiness@gmail.com, set in `brand.ts` |
| Portfolio project or paid product? | Build for real users; no payments yet |
| Which presets at launch? | Topstep 50K, Apex 50K end-of-day and intraday, Custom. All verified |
| Correlation feature | Removed, as the owner decided |
| Old backtests | Keep, labelled Legacy |
| Free run limit | 5 per user per day |
| Data for other users | None until licensed. Options: a paid licence, CME directly, FirstRate, or users' own uploads |
| Topstep's news-release limits: model them, or state them as a limit? | Noted in the preset; not modelled |
