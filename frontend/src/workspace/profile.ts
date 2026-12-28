import { DRAWDOWN_MODES, money } from "./format"
import type { Profile } from "./types"

/** A starting point for your own rules. These are not any firm's numbers. */
export const CUSTOM_START: Profile = {
  id: "custom",
  version: 1,
  firm: "Custom",
  label: "Custom rules",
  account_size: 50000,
  profit_target: 3000,
  max_drawdown: 2000,
  drawdown_mode: "eod_trailing",
  drawdown_lock_balance: null,
  daily_loss_limit: null,
  daily_loss_action: "stop_for_day",
  consistency_pct: null,
  min_trading_days: 0,
  max_calendar_days: null,
  max_minis: 5,
  max_micros: 50,
  flat_by_et: null,
  source_url: null,
  verified_on: null,
  notes: [],
}

export function summarise(p: Profile): string {
  return [
    `${money(p.account_size)} account`,
    `${DRAWDOWN_MODES[p.drawdown_mode]} drawdown ${money(p.max_drawdown)}`,
    `target ${money(p.profit_target)}`,
    p.daily_loss_limit ? `daily loss ${money(p.daily_loss_limit)}` : "no daily loss limit",
    p.consistency_pct ? `best day at most ${p.consistency_pct}% of profit` : "no consistency rule",
  ].join(" · ")
}
