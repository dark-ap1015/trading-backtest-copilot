import { expect, test } from "vitest"
import { SAMPLE_TARGET, endOfDayFloors, failingRun, greenTradeRun, intradayFloors, passingRun, sampleReport } from "./sample"

test("the end-of-day floor only moves after the close and never falls", () => {
  expect(endOfDayFloors([50_000, 51_000, 50_500, 52_000, 52_100], 2_000)).toEqual([48_000, 48_000, 49_000, 49_000, 50_000])
})

test("the intraday floor follows the live peak", () => {
  expect(intradayFloors([50_000, 51_000, 50_500], 2_000)).toEqual([48_000, 49_000, 49_000])
})

test("the passing sample reaches the target on its last day without a breach", () => {
  expect(passingRun.every((p) => p.balance > p.floor)).toBe(true)
  expect(passingRun.findIndex((p) => p.balance >= SAMPLE_TARGET)).toBe(12)
})

test("the failing sample breaches the floor only on day 10, inside its daily loss limit", () => {
  expect(failingRun.findIndex((p) => p.balance <= p.floor)).toBe(10)
  expect(failingRun[10]).toEqual({ label: "Day 10", balance: 49_960, floor: 49_980 })
  expect(failingRun.every((p, i) => i === 0 || failingRun[i - 1].balance - p.balance < 1_000)).toBe(true)
})

test("the illustration breaches while the trade is still in profit", () => {
  const last = greenTradeRun.at(-1)!
  expect(greenTradeRun.findIndex((p) => p.balance <= p.floor)).toBe(greenTradeRun.length - 1)
  expect(last.balance - greenTradeRun[0].balance).toBe(350)
})

test("the sample outcomes add up", () => {
  const { startDates, passed, failedDrawdown, failedDailyLoss, unfinished } = sampleReport
  expect(passed + failedDrawdown + failedDailyLoss + unfinished).toBe(startDates)
})
