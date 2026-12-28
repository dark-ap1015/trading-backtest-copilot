/** The shapes the server sends. See backend/runs_api.py and backend/pipeline/results.py. */

export interface Profile {
  id: string
  version: number
  firm: string
  label: string
  account_size: number
  profit_target: number
  max_drawdown: number
  drawdown_mode: "eod_trailing" | "intraday_trailing" | "static"
  drawdown_lock_balance: number | null
  daily_loss_limit: number | null
  daily_loss_action: "stop_for_day" | "fail"
  consistency_pct: number | null
  min_trading_days: number
  max_calendar_days: number | null
  max_minis: number | null
  max_micros: number | null
  flat_by_et: string | null
  source_url: string | null
  verified_on: string | null
  notes: string[]
}

export interface Market {
  symbol: string
  name: string
  first_day: string
  last_day: string
}

export interface Setup {
  presets: Profile[]
  markets: Market[]
  synthetic_prices: boolean
  runs_left_today: number
  approved: boolean
}

export interface Spec {
  name: string
  symbol: "ES" | "MES" | "NQ" | "MNQ"
  bar_minutes: number
  direction: "long" | "short" | "both"
  window_start_et: string
  window_end_et: string
  entry_rules: string[]
  stop: string
  target: string | null
  breakeven_after_points: number | null
  breakeven_after_r: number | null
  trail_points: number | null
  trail_after_points: number | null
  contracts: number | null
  risk_dollars: number | null
  max_trades_per_day: number | null
  flat_by_et: string
  assumptions: { field: string; text: string }[]
}

export interface Parsed {
  status: "ready" | "needs_answers" | "unsupported" | "not_a_strategy"
  message: string
  spec: Spec | null
  questions: { question: string; options: string[] }[]
  unsupported: { item: string; reason: string; alternative: string | null }[]
}

export interface Verdict {
  historical_pass_rate_percent: number
  pass_rate_if_order_inside_minutes_was_favourable: number
  start_dates: number
  passed: number
  failed: number
  unfinished: number
  failed_by_rule: Record<string, number>
  median_trading_days_to_pass: number | null
  trades: number
  net_after_costs: number
}

export interface EntryRow {
  number: number
  direction: "long" | "short"
  contracts: number
  entry_time: string
  entry_price: number
  stop: number
  target: number | null
}

export interface TradeRow extends EntryRow {
  exit_time: string
  exit_price: number
  exit_reason: string
  net: number
}

export interface Account {
  start: string
  end: string
  status: "passed" | "failed" | "unfinished"
  trading_days: number
  final_balance: number
  closest_to_floor: number
  breach: {
    rule: string
    time: string
    equity: number
    limit: number
    balance_after_closing: number
    trade: EntryRow | null
  } | null
  trades: { number: number; net: number; balance: number; floor: number; closed_by: string }[]
}

export interface Result {
  verdict: Verdict
  example_account: Account
  warnings: string[]
  trades: TradeRow[]
  signals_skipped: Record<string, number>
  longest_losing_streak: number
  half_size: (Verdict & { contracts?: number; risk_dollars?: number }) | null
  synthetic: boolean
  lookahead_checks: number
}

export interface RunSummary {
  id: number
  kind: "test" | "final_check"
  parent_id: number | null
  status: "queued" | "running" | "done" | "failed"
  stage: string | null
  error: string | null
  name: string
  symbol: string
  account: string
  verdict: Verdict | null
  synthetic_prices: boolean
  created_at: string
}

export interface Run extends RunSummary {
  description: string
  spec: Spec
  profile: Profile
  costs: { commission_cents: number; slippage_ticks: number }
  period: { first_day: string | null; last_day: string | null; unseen_from?: string; tested_from?: string; tested_to?: string } | null
  code: string | null
  result: Result | null
  review: { verdict: string; cause: string; next_test: string | null } | null
  engine_version: string | null
  data_version: string | null
}
