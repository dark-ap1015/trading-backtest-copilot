import { cleanup, fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, expect, test, vi } from "vitest"
import { CUSTOM_START } from "./profile"
import type { Parsed, Run, Spec, Verdict } from "./types"

const SPEC: Spec = {
  name: "Opening range", symbol: "ES", bar_minutes: 5, direction: "both", window_start_et: "09:45", window_end_et: "15:30",
  entry_rules: ["Close outside the range"], stop: "Other side", target: "2R", breakeven_after_points: null,
  breakeven_after_r: null, trail_points: null, trail_after_points: null, contracts: 1, risk_dollars: null,
  max_trades_per_day: null, flat_by_et: "15:55", assumptions: [{ field: "flat_by_et", text: "Close by 15:55." }],
}
const PRESET = { ...CUSTOM_START, id: "firm-50k", firm: "Firm", label: "Firm 50K" }
const SETUP = {
  presets: [PRESET],
  markets: [{ symbol: "ES", name: "E-mini", first_day: "2024-01-02", last_day: "2024-12-31" }],
  synthetic_prices: true,
  runs_left_today: 5,
}
const READY: Parsed = { status: "ready", message: "Check these.", spec: SPEC, questions: [], unsupported: [] }
const VERDICT: Verdict = {
  historical_pass_rate_percent: 41, pass_rate_if_order_inside_minutes_was_favourable: 41, start_dates: 212, passed: 87,
  failed: 120, unfinished: 5, failed_by_rule: { drawdown: 120 }, median_trading_days_to_pass: 9, trades: 300,
  net_after_costs: -1250,
}
const RUN: Run = {
  id: 7, kind: "test", parent_id: null, status: "done", stage: null, error: null, name: "Opening range", symbol: "ES",
  account: "Firm 50K", verdict: VERDICT, synthetic_prices: true, created_at: "2026-01-01T00:00:00Z", description: "ORB",
  spec: SPEC, profile: PRESET, costs: { commission_cents: 250, slippage_ticks: 1 },
  period: { first_day: null, last_day: null, unseen_from: "2024-10-01", tested_from: "2024-01-02", tested_to: "2024-09-30" },
  code: "def generate_signals(bars, params): ...", engine_version: "3", data_version: "abc",
  review: { verdict: "Sample result.", cause: "The floor was reached.", next_test: null },
  result: {
    verdict: VERDICT, warnings: [], signals_skipped: {}, longest_losing_streak: 4, half_size: null, synthetic: true,
    lookahead_checks: 9,
    trades: [{ number: 1, direction: "long", contracts: 1, entry_time: "2024-01-02 10:00", entry_price: 5000, stop: 4990, target: 5020, exit_time: "2024-01-02 10:30", exit_price: 4990, exit_reason: "stop", net: -505 }],
    example_account: {
      start: "2024-01-02", end: "2024-01-05", status: "failed", trading_days: 4, final_balance: 47900, closest_to_floor: -100,
      trades: [{ number: 1, net: -505, balance: 49495, floor: 48000, closed_by: "stop" }],
      breach: { rule: "drawdown", time: "2024-01-05 10:15", equity: 47950, limit: 48000, balance_after_closing: 47900, trade: null },
    },
  },
}

type Handler = (body: unknown) => unknown
function stubServer(replies: Record<string, Handler>) {
  const calls: { path: string; body: unknown }[] = []
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const { pathname } = new URL(url)
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ path: pathname, body })
    const all: Record<string, Handler> = {
      "/auth/me": () => ({ id: 1, email: "a@example.com" }), "/setup": () => SETUP, "/runs": () => [], ...replies,
    }
    return all[pathname] ? Response.json(all[pathname](body)) : Response.json({ detail: "Not found" }, { status: 404 })
  }))
  return calls
}

async function openPage(path: string) {
  window.history.replaceState(null, "", path)
  vi.resetModules()
  const { default: App } = await import("../App")
  render(<App />)
}
const find = { timeout: 4000 }

beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn())
  Element.prototype.scrollIntoView = vi.fn()
})
afterEach(cleanup)

async function writeAndCheck() {
  fireEvent.change(await screen.findByLabelText("Strategy", {}, find), { target: { value: "ORB on ES" } })
  fireEvent.click(screen.getByRole("button", { name: "Check my rules" }))
  await screen.findByRole("heading", { name: "Rules we understood" })
}

test("nothing runs until the rules are shown and confirmed", async () => {
  const calls = stubServer({ "/strategies/parse": () => READY, "/runs": (body) => (body ? { id: 7 } : []), "/runs/7": () => RUN })
  await openPage("/app")
  await writeAndCheck()
  expect(screen.getByLabelText("Close all positions by (New York)")).toHaveAccessibleDescription(/Assumed/)
  expect(calls.some((c) => c.path === "/runs" && c.body)).toBe(false)

  fireEvent.click(screen.getByRole("button", { name: "Confirm rules and run test" }))
  await screen.findByRole("heading", { level: 1, name: "Passed in 41% of 212 start dates" }, find)
  const sent = calls.find((c) => c.path === "/runs" && c.body)!.body as Record<string, unknown>
  expect(sent).toMatchObject({ confirmed: true, preset_id: "firm-50k", commission_dollars: 2.5, based_on: null })
  expect(sent).not.toHaveProperty("custom_profile")
})

test("editing a firm's rules makes them custom", async () => {
  const calls = stubServer({ "/strategies/parse": () => READY, "/runs": (body) => (body ? { id: 7 } : []), "/runs/7": () => RUN })
  await openPage("/app")
  fireEvent.change(await screen.findByLabelText("Maximum drawdown ($)", {}, find), { target: { value: "2500" } })
  await writeAndCheck()
  fireEvent.click(screen.getByRole("button", { name: "Confirm rules and run test" }))
  await screen.findByRole("heading", { level: 1, name: /Passed in/ }, find)
  const sent = calls.find((c) => c.path === "/runs" && c.body)!.body as { custom_profile: Record<string, unknown> }
  expect(sent).not.toHaveProperty("preset_id")
  expect(sent.custom_profile).toMatchObject({ id: "custom", firm: "Custom", max_drawdown: 2500 })
})

test("questions are answered before any rules appear", async () => {
  const calls = stubServer({
    "/strategies/parse": (body) =>
      (body as { answers: unknown[] }).answers.length
        ? READY
        : { status: "needs_answers", message: "One thing first.", spec: null, unsupported: [], questions: [{ question: "Which stop?", options: ["8 points", "Range"] }] },
  })
  await openPage("/app")
  fireEvent.change(await screen.findByLabelText("Strategy", {}, find), { target: { value: "ORB" } })
  fireEvent.click(screen.getByRole("button", { name: "Check my rules" }))
  fireEvent.click(await screen.findByRole("button", { name: "8 points" }))
  fireEvent.click(screen.getByRole("button", { name: "Use these answers" }))
  await screen.findByRole("heading", { name: "Rules we understood" })
  expect(calls.at(-1)!.body).toMatchObject({ answers: [{ question: "Which stop?", answer: "8 points" }] })
})

test("results lead with the verdict and carry the disclaimer", async () => {
  stubServer({ "/runs/7": () => RUN })
  await openPage("/app/runs/7")
  await screen.findByRole("heading", { level: 1, name: "Passed in 41% of 212 start dates" }, find)
  expect(screen.getByText(/Most common cause of failure: drawdown floor \(120 of 120\)/)).toBeInTheDocument()
  expect(screen.getByText(/hypothetical performance results/)).toBeInTheDocument()
  expect(screen.getByText(/Synthetic prices/)).toBeInTheDocument()
  expect(screen.getByRole("heading", { name: "What ended it: Drawdown floor" })).toBeInTheDocument()
  expect(screen.getByText(/No changes are suggested after a final check/)).toBeInTheDocument()

  fireEvent.click(screen.getByRole("tab", { name: "Signal code" }))
  expect(within(screen.getByRole("tabpanel")).getByText(/def generate_signals/)).toBeInTheDocument()
})

test("a working test shows the server's stage", async () => {
  stubServer({ "/runs/7": () => ({ ...RUN, status: "running", stage: "checking_lookahead", result: null, code: null }) })
  await openPage("/app/runs/7")
  await screen.findByRole("heading", { level: 1, name: "Testing your strategy" }, find)
  expect(screen.getByRole("listitem", { current: "step" })).toHaveTextContent("Checking it doesn't use future prices")
})

test("a failed test says why and offers another go", async () => {
  stubServer({ "/runs/7": () => ({ ...RUN, status: "failed", error: "There are only 3 trading days.", result: null }) })
  await openPage("/app/runs/7")
  expect(await screen.findByRole("alert", {}, find)).toHaveTextContent("only 3 trading days")
  fireEvent.click(screen.getByRole("button", { name: "Check the rules and try again" }))
  expect(await screen.findByLabelText("Strategy", {}, find)).toHaveValue("ORB")
})

test("a strategy with no trades says so", async () => {
  const verdict = { ...VERDICT, trades: 0 }
  stubServer({ "/runs/7": () => ({ ...RUN, review: null, result: { ...RUN.result!, verdict, trades: [], warnings: ["The strategy made no trades."] } }) })
  await openPage("/app/runs/7")
  await screen.findByRole("heading", { level: 1, name: "This strategy made no trades" }, find)
  expect(screen.queryByRole("heading", { name: "Price chart" })).not.toBeInTheDocument()
})

const WAITING = { "/auth/me": () => ({ id: 1, email: "a@example.com", approved: false }) }

test.each(["/app", "/app/runs/7", "/app/compare?a=1&b=2", "/app/legacy/1", "/app/anything"])(
  "a waiting account sees the waitlist at %s and nothing is loaded",
  async (path) => {
    const calls = stubServer(WAITING)
    await openPage(path)
    await screen.findByRole("heading", { name: "You're on the waitlist" }, find)
    expect(screen.queryByLabelText("Strategy")).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "History" })).not.toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "New test" })).not.toBeInTheDocument()
    expect(calls.map((c) => c.path).filter((p) => p !== "/auth/me")).toEqual([])
  },
)

test.each([
  [true, /We'll email you when your account is approved/],
  [false, /We won't email you/],
])("the waitlist only promises an email when the server sends them (%s)", async (email_updates, wording) => {
  stubServer({ "/auth/me": () => ({ id: 1, email: "a@example.com", approved: false, email_updates }) })
  await openPage("/app")
  expect(await screen.findByText(wording, {}, find)).toBeInTheDocument()
})

test("with sign-ups closed an unapproved account hears nothing of a waitlist", async () => {
  stubServer({ "/auth/me": () => ({ id: 1, email: "a@example.com", approved: false, signups: "closed" }) })
  await openPage("/app")
  await screen.findByRole("heading", { name: "Your account isn't approved" }, find)
  expect(document.body).not.toHaveTextContent(/waitlist/i)
})

test("a waiting account can still open the Account page", async () => {
  stubServer(WAITING)
  await openPage("/app/account")
  expect(await screen.findByRole("button", { name: "Delete my account permanently" }, find)).toBeInTheDocument()
})

test("deleting the account sends the password and returns to the landing page", async () => {
  const calls = stubServer({ "/auth/account": () => ({}), "/auth/logout": () => ({}) })
  await openPage("/app/account")
  fireEvent.change(await screen.findByLabelText("Your password", {}, find), { target: { value: "my-password-1" } })
  fireEvent.click(screen.getByRole("button", { name: "Delete my account permanently" }))
  await screen.findByRole("heading", { level: 1, name: /survives/ }, find)
  expect(calls.find((c) => c.path === "/auth/account")!.body).toEqual({ password: "my-password-1" })
})
