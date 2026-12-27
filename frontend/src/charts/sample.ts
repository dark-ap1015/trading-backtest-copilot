/**
 * Made-up numbers for the landing page. Everything drawn from this file must be labelled
 * as sample data or an illustration. The floors follow the rules in CLAUDE.md section 9.4.
 */
export interface EvaluationPoint {
  label: string
  balance: number
  floor: number
}

export const SAMPLE_START = 50_000
export const SAMPLE_DRAWDOWN = 2_000
export const SAMPLE_TARGET = 53_000

/** End-of-day trailing: today's floor comes from the best close before today. */
export function endOfDayFloors(balances: number[], drawdown: number): number[] {
  let best = balances[0]
  return balances.map((balance) => {
    const floor = best - drawdown
    best = Math.max(best, balance)
    return floor
  })
}

/** Intraday trailing: the floor follows the highest live equity so far. */
export function intradayFloors(equity: number[], drawdown: number): number[] {
  let peak = equity[0]
  return equity.map((value) => {
    peak = Math.max(peak, value)
    return peak - drawdown
  })
}

function toPoints(balances: number[], floors: number[], label: (i: number) => string): EvaluationPoint[] {
  return balances.map((balance, i) => ({ label: label(i), balance, floor: floors[i] }))
}

const dayLabel = (i: number) => (i === 0 ? "Start" : `Day ${i}`)

const passing = [50_000, 50_380, 50_120, 50_790, 51_240, 50_910, 51_530, 51_360, 51_990, 52_470, 52_210, 52_680, 53_060]
export const passingRun = toPoints(passing, endOfDayFloors(passing, SAMPLE_DRAWDOWN), dayLabel)

const failing = [50_000, 50_420, 50_180, 50_860, 51_240, 50_790, 51_560, 51_980, 51_310, 50_740, 49_960]
export const failingRun = toPoints(failing, endOfDayFloors(failing, SAMPLE_DRAWDOWN), dayLabel)

/** One trade: open profit peaks at +$2,400, then gives most of it back. */
const greenTrade = [50_000, 50_350, 50_200, 50_900, 51_450, 51_250, 51_900, 52_400, 51_850, 51_500, 50_950, 50_350]
const clock = (i: number) => `${9 + Math.floor((35 + i * 5) / 60)}:${String((35 + i * 5) % 60).padStart(2, "0")}`
export const greenTradeRun = toPoints(greenTrade, intradayFloors(greenTrade, SAMPLE_DRAWDOWN), clock)

export const sampleReport = {
  startDates: 120,
  passed: 46,
  failedDrawdown: 43,
  failedDailyLoss: 18,
  unfinished: 13,
}
