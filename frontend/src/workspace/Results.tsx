import { Suspense, lazy, useState } from "react"
import { Link } from "react-router"
import EvaluationChart from "../charts/EvaluationChart"
import { HYPOTHETICAL_STATEMENT } from "../config/disclaimer"
import { money, ruleName, signed, toneOf } from "./format"
import { summarise } from "./profile"
import type { SavedWindows } from "./PriceChart"
import Tabs from "./Tabs"
import type { Run, Result, TradeRow, Verdict } from "./types"

const PriceChart = lazy(() => import("./PriceChart"))

const PAGE = 50
const card = "rounded-card bg-surface p-5 shadow-card sm:p-6"

function commonCause(v: Verdict): string {
  const [rule, count] = Object.entries(v.failed_by_rule)[0] ?? []
  if (!rule) return v.failed === 0 ? "No start date failed." : ""
  return `Most common cause of failure: ${ruleName(rule).toLowerCase()} (${count} of ${v.failed}).`
}

function Metric({ label, value, note, tone = "text-ink" }: { label: string; value: string; note?: string; tone?: string }) {
  return (
    <div>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className={`text-2xl font-semibold tabular-nums ${tone}`}>{value}</dd>
      {note && <dd className="text-sm text-muted">{note}</dd>}
    </div>
  )
}

/** `demoCharts` is given on the public demo: charts come from the file, and there is no AI review. */
export default function Results({ run, result, demoCharts }: { run: Run; result: Result; demoCharts?: SavedWindows }) {
  const Title = demoCharts ? "h2" : "h1"
  const v = result.verdict
  const account = result.example_account
  const breach = account.breach
  const [selected, setSelected] = useState(breach?.trade?.number ?? account.trades[0]?.number ?? 1)
  const [page, setPage] = useState(0)
  const trade: TradeRow | undefined = result.trades[selected - 1]
  const range = [v.historical_pass_rate_percent, v.pass_rate_if_order_inside_minutes_was_favourable]

  const points = [
    { label: "Start", balance: run.profile.account_size, floor: run.profile.account_size - run.profile.max_drawdown },
    ...account.trades.map((t) => ({ label: `Trade ${t.number}`, balance: t.balance, floor: t.floor })),
  ]
  const outcome = { passed: "passed", failed: "failed", unfinished: "had not finished" }[account.status]

  function show(number: number) {
    setSelected(number)
    document.getElementById("price-chart")?.scrollIntoView({ block: "start" })
  }

  const trades = (
    <div>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="All trades">
        <table className="w-full min-w-[640px] text-left text-sm tabular-nums">
          <caption className="mb-2 text-left text-muted">
            Every trade the strategy signalled, before account rules stop it. New York time.
          </caption>
          <thead>
            <tr className="border-b border-line">
              {["Trade", "Entered", "Side", "Entry", "Exit", "Closed by", "Net"].map((h) => (
                <th key={h} className="py-2 pr-3 font-semibold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.trades.slice(page * PAGE, (page + 1) * PAGE).map((t) => (
              <tr key={t.number} className={`border-b border-line ${t.number === selected ? "bg-brand-tint" : ""}`}>
                <td>
                  <button type="button" className="link min-h-11 pr-3" onClick={() => show(t.number)} aria-label={`Show trade ${t.number} on the price chart`}>
                    {t.number}
                  </button>
                </td>
                <td className="pr-3">{t.entry_time}</td>
                <td className="pr-3">
                  {t.direction} {t.contracts}
                </td>
                <td className="pr-3">{t.entry_price}</td>
                <td className="pr-3">{t.exit_price}</td>
                <td className="pr-3">{t.exit_reason}</td>
                <td className={`font-medium ${toneOf(t.net)}`}>{signed(t.net)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {result.trades.length > PAGE && (
        <div className="mt-3 flex items-center gap-3 text-sm">
          <button type="button" className="btn-secondary min-h-11 px-4" disabled={page === 0} onClick={() => setPage(page - 1)}>
            Previous
          </button>
          <span>
            Page {page + 1} of {Math.ceil(result.trades.length / PAGE)}
          </span>
          <button type="button" className="btn-secondary min-h-11 px-4" disabled={(page + 1) * PAGE >= result.trades.length} onClick={() => setPage(page + 1)}>
            Next
          </button>
        </div>
      )}
    </div>
  )

  const skipped = Object.entries(result.signals_skipped).filter(([, n]) => n > 0)
  const assumptions = (
    <div className="space-y-3 text-sm">
      <ul className="list-disc pl-5">
        {run.spec.assumptions.map((a) => (
          <li key={a.text}>{a.text}</li>
        ))}
        <li>
          Commission {money(run.costs.commission_cents / 100)} per contract per side. Slippage {run.costs.slippage_ticks} tick(s) per side.
        </li>
        <li>A signal fills at the next bar's open. When a minute could have gone either way, we assume the worst order.</li>
        <li>
          Tested {run.period?.tested_from} to {run.period?.tested_to} on {result.synthetic ? "synthetic (random)" : "historical"} prices.
        </li>
        {skipped.map(([reason, n]) => (
          <li key={reason}>
            {n} signal(s) skipped: {reason.replaceAll("_", " ")}.
          </li>
        ))}
      </ul>
      <p>
        <strong>{run.profile.label}:</strong> {summarise(run.profile)}.
      </p>
      {run.profile.notes.length > 0 && (
        <ul className="list-disc pl-5 text-muted">
          {run.profile.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      <p className="text-muted">
        The signal code was checked for look-ahead at {result.lookahead_checks} points, which catches common mistakes but is not
        proof. Engine version {run.engine_version}, data version {run.data_version}.
      </p>
    </div>
  )

  return (
    <div className="min-w-0 space-y-6">
      <section className={card}>
        {result.synthetic && <p className="sample-tag mb-3">Synthetic prices: random sample data, not real results</p>}
        <Title className="text-[28px] leading-tight tracking-tight lg:text-[38px]">
          {v.trades === 0 ? "This strategy made no trades" : `Passed in ${v.historical_pass_rate_percent}% of ${v.start_dates} start dates`}
        </Title>
        <p className="mt-2 text-lg">
          {v.trades === 0 ? "Loosen or check the entry rules, then run it again." : commonCause(v)}
        </p>
        {range[0] !== range[1] && (
          <p className="mt-2 text-sm">
            Between {Math.min(...range)}% and {Math.max(...range)}%, depending on price order inside single minutes.
          </p>
        )}
        {result.warnings.filter((w) => v.trades > 0 || !w.includes("no trades")).map((warning) => (
          <p key={warning} className="mt-2 text-sm font-medium">
            <span aria-hidden="true">⚠ </span>Warning: {warning}
          </p>
        ))}
        <p className="mt-4 text-sm text-muted">{HYPOTHETICAL_STATEMENT}</p>
        <p className="mt-2 text-sm text-muted">
          A historical pass rate is not the chance you will pass. Educational tool, not financial advice, not affiliated with any
          prop firm. <Link className="link" to="/risk">Risk disclosure</Link>
        </p>
      </section>

      {v.trades > 0 && (
        <>
          <section aria-label="Key numbers" className={card}>
            <dl className="grid grid-cols-2 gap-5 lg:grid-cols-3">
              <Metric label="Historical pass rate" value={`${v.historical_pass_rate_percent}%`} note={`${v.passed} passed, ${v.failed} failed, ${v.unfinished} unfinished`} />
              <Metric label="Median days to pass" value={v.median_trading_days_to_pass?.toString() ?? "Never"} note="Trading days" />
              <Metric label="Closest to the floor" value={money(account.closest_to_floor)} note="In the account shown below" tone={toneOf(account.closest_to_floor)} />
              <Metric label="Net after costs" value={signed(v.net_after_costs)} note="All trades, ignoring account rules" tone={toneOf(v.net_after_costs)} />
              <Metric label="Trades" value={v.trades.toLocaleString("en-US")} note={`Longest losing run: ${result.longest_losing_streak}`} />
              {result.half_size && (
                <Metric
                  label="At half the size"
                  value={`${result.half_size.historical_pass_rate_percent}%`}
                  note={result.half_size.contracts ? `${result.half_size.contracts} contract(s), same rules` : `Risking ${money(result.half_size.risk_dollars ?? 0)}`}
                />
              )}
            </dl>
          </section>

          <section className={card}>
            <h2 className="h3">One account, trade by trade</h2>
            <p className="mt-1 mb-4 text-muted">
              Started {account.start}: it {outcome} after {account.trading_days} trading day(s), ending at {money(account.final_balance)}.
            </p>
            <EvaluationChart
              points={points}
              balanceName="Balance"
              pointName="Point"
              target={run.profile.account_size + run.profile.profit_target}
              breach={breach ? "Account failed" : undefined}
              explorable
              summary={`Account balance and drawdown floor after each trade. It ${outcome} with a balance of ${money(account.final_balance)}.`}
            />
            {breach && (
              <div className="mt-4 rounded-control bg-[#fdecec] p-4">
                <h3 className="text-lg text-loss">What ended it: {ruleName(breach.rule)}</h3>
                <p className="mt-1 tabular-nums">
                  {breach.time}: equity was {money(breach.equity)} against a limit of {money(breach.limit)}. After closing, the balance
                  was {money(breach.balance_after_closing)}.
                </p>
                {breach.trade && (
                  <button type="button" className="link mt-1 min-h-11" onClick={() => show(breach.trade!.number)}>
                    Show trade {breach.trade.number} on the price chart
                  </button>
                )}
              </div>
            )}
          </section>

          {trade && (
            <section id="price-chart" className={card}>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                <h2 className="h3">Price chart</h2>
                <div className="flex gap-2">
                  <button type="button" className="btn-secondary min-h-11 px-4 text-sm" disabled={selected <= 1} onClick={() => setSelected(selected - 1)}>
                    Earlier trade
                  </button>
                  <button type="button" className="btn-secondary min-h-11 px-4 text-sm" disabled={selected >= result.trades.length} onClick={() => setSelected(selected + 1)}>
                    Later trade
                  </button>
                </div>
              </div>
              <Suspense fallback={<p role="status" className="text-muted">Loading chart...</p>}>
                <PriceChart runId={run.id} saved={demoCharts} trade={trade} />
              </Suspense>
            </section>
          )}

          <section className={card}>
            <h2 className="h3">AI review</h2>
            {demoCharts ? (
              <p className="mt-2 text-muted">
                The demo makes no AI calls, so there is no review here. In the app, an AI explains what broke the account and
                suggests one thing to test.
              </p>
            ) : run.review ? (
              <div className="mt-3 space-y-3">
                <p>{run.review.verdict}</p>
                <p>
                  <strong>Main cause: </strong>
                  {run.review.cause}
                </p>
                {run.review.next_test ? (
                  <p>
                    <strong>One thing to test next: </strong>
                    {run.review.next_test} <span className="text-muted">Tweaking until it passes fits the past, not the future.</span>
                  </p>
                ) : (
                  <p className="text-muted">No changes are suggested after a final check, so these days don't shape your next idea.</p>
                )}
              </div>
            ) : (
              <p className="mt-2 text-muted">The review was left out because it didn't pass our checks. Your results are complete without it.</p>
            )}
          </section>
        </>
      )}

      <section className={card}>
        <Tabs
          label="Details"
          tabs={[
            ...(v.trades > 0 ? [{ name: "Trades", content: trades }] : []),
            { name: "Assumptions", content: assumptions },
            {
              name: "Signal code",
              content: (
                <pre className="max-h-96 overflow-auto rounded-control bg-canvas p-4 text-sm" tabIndex={0} aria-label="Signal code, read only">
                  {run.code}
                </pre>
              ),
            },
          ]}
        />
      </section>
    </div>
  )
}
