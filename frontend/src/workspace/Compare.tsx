import { Link, useSearchParams } from "react-router"
import { useLoad } from "./api"
import { Alert } from "./fields"
import { money, signed } from "./format"
import { summarise } from "./profile"
import type { Run } from "./types"

const size = (r: Run) => (r.spec.contracts ? `${r.spec.contracts} contract(s)` : `${money(r.spec.risk_dollars ?? 0)} risk`)

/** What was tested, then what happened. Rows that differ say so. */
const ROWS: [string, (r: Run) => string][] = [
  ["Market and bars", (r) => `${r.spec.symbol}, ${r.spec.bar_minutes} minute`],
  ["Entry rules", (r) => r.spec.entry_rules.join(" ")],
  ["Stop", (r) => r.spec.stop],
  ["Target", (r) => r.spec.target ?? "None"],
  ["Size", size],
  ["Entry window", (r) => `${r.spec.window_start_et} to ${r.spec.window_end_et}`],
  ["Account", (r) => summarise(r.profile)],
  ["Costs per side", (r) => `${money(r.costs.commission_cents / 100)}, ${r.costs.slippage_ticks} tick(s) slippage`],
  ["Days tested", (r) => `${r.period?.tested_from} to ${r.period?.tested_to}`],
  ["Historical pass rate", (r) => `${r.result?.verdict.historical_pass_rate_percent}% of ${r.result?.verdict.start_dates}`],
  ["Passed / failed / unfinished", (r) => `${r.result?.verdict.passed} / ${r.result?.verdict.failed} / ${r.result?.verdict.unfinished}`],
  ["Median days to pass", (r) => r.result?.verdict.median_trading_days_to_pass?.toString() ?? "Never"],
  ["Trades", (r) => `${r.result?.verdict.trades}`],
  ["Net after costs", (r) => signed(r.result?.verdict.net_after_costs ?? 0)],
]

export default function Compare() {
  const [params] = useSearchParams()
  const a = useLoad<Run>(`/runs/${params.get("a")}`)
  const b = useLoad<Run>(`/runs/${params.get("b")}`)
  const error = a.error ?? b.error
  const ready = a.data?.result && b.data?.result

  return (
    <div className="container-page py-8">
      <h1 className="text-[28px] leading-tight lg:text-[38px]">Compare two tests</h1>
      <div className="mt-4">
        <Alert message={error ?? (a.data && b.data && !ready ? "Both tests need to have finished." : null)} />
      </div>
      {!error && !(a.data && b.data) && <p role="status" className="text-muted">Loading...</p>}
      {ready && a.data && b.data && (
        <>
          <p className="mb-4 text-muted">
            {a.data.code === b.data.code ? "Both used the same signal code." : "Each used its own signal code, so entries may differ."}
            {(a.data.result!.synthetic || b.data.result!.synthetic) && " Prices are synthetic: these results are not real."} A
            better number after many tries can be luck.
          </p>
          <div className="overflow-x-auto rounded-card bg-surface p-4 shadow-card" tabIndex={0} role="region" aria-label="Comparison">
            <table className="w-full min-w-[640px] text-left text-sm tabular-nums">
              <thead>
                <tr className="border-b border-line">
                  <td />
                  {[a.data, b.data].map((r, i) => (
                    <th key={i} scope="col" className="p-2 align-top">
                      <Link className="link" to={`/app/runs/${r.id}`}>
                        {r.spec.name}
                        {r.kind === "final_check" && " (final check)"}
                      </Link>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ROWS.map(([label, value]) => {
                  const [left, right] = [value(a.data!), value(b.data!)]
                  return (
                    <tr key={label} className={`border-b border-line ${left !== right ? "bg-brand-tint" : ""}`}>
                      <th scope="row" className="p-2 align-top font-semibold">
                        {label}
                        {left !== right && <span className="block font-normal text-muted">Different</span>}
                      </th>
                      <td className="p-2 align-top">{left}</td>
                      <td className="p-2 align-top">{right}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
