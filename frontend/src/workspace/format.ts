export function money(n: number): string {
  const text = Math.abs(n).toLocaleString("en-US", { maximumFractionDigits: 2, minimumFractionDigits: n % 1 ? 2 : 0 })
  return `${n < 0 ? "-" : ""}$${text}`
}

/** Profit and loss always carry a sign, so colour is never the only clue. */
export const signed = (n: number) => (n > 0 ? "+" : "") + money(n)

export const toneOf = (n: number) => (n > 0 ? "text-profit" : n < 0 ? "text-loss" : "text-ink")

const RULES: Record<string, string> = {
  drawdown: "Drawdown floor",
  daily_loss: "Daily loss limit",
  time_limit: "Time limit",
}
export const ruleName = (rule: string) => RULES[rule] ?? rule.replaceAll("_", " ")

export const DRAWDOWN_MODES = {
  eod_trailing: "End-of-day trailing",
  intraday_trailing: "Intraday trailing",
  static: "Static",
} as const
