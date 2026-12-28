import { useEffect, useState } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { ApiError, api, messageOf } from "./api"
import { Alert } from "./fields"
import { money } from "./format"
import Results from "./Results"
import type { Run, RunSummary, Setup } from "./types"

const STAGES: [string, string][] = [
  ["queued", "Waiting to start"],
  ["reading_data", "Reading price data"],
  ["writing_signals", "Writing the signal code"],
  ["testing_signals", "Testing the code in a sandbox"],
  ["checking_lookahead", "Checking it doesn't use future prices"],
  ["running_evaluations", "Starting an evaluation on every day"],
  ["writing_review", "Writing the review"],
]
export const POLL_MS = 2000

/** Loads a run and keeps checking while it is still working. */
function useRun(id: string) {
  const [state, setState] = useState<{ id: string; run: Run | null; error: string | null }>({ id, run: null, error: null })
  useEffect(() => {
    let current = true
    let timer: number | undefined
    async function load() {
      try {
        const run = await api<Run>(`/runs/${id}`)
        if (!current) return
        setState({ id, run, error: null })
        if (run.status === "queued" || run.status === "running") timer = window.setTimeout(load, POLL_MS)
      } catch (e) {
        if (!current) return
        setState((s) => ({ id, run: s.id === id ? s.run : null, error: messageOf(e) }))
        // A dropped connection is worth retrying. A missing test is not.
        if (e instanceof ApiError && (e.status === 0 || e.status >= 500)) timer = window.setTimeout(load, POLL_MS * 3)
      }
    }
    load()
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [id])
  return state.id === id ? state : { run: null, error: null }
}

export default function RunPage() {
  const { id = "" } = useParams()
  const { run, error } = useRun(id)

  if (!run) {
    return (
      <div className="container-page py-16">
        {error ? <Alert message={error} /> : <p role="status" className="text-muted">Loading your test...</p>}
      </div>
    )
  }
  if (run.status === "queued" || run.status === "running") return <Running run={run} error={error} />
  if (run.status === "failed" || !run.result) return <Failed run={run} />
  return (
    <div className="container-page grid grid-cols-1 items-start gap-6 py-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
      <Strategy run={run} />
      <Results key={run.id} run={run} result={run.result} />
    </div>
  )
}

function Running({ run, error }: { run: Run; error: string | null }) {
  // A final check reuses accepted code, so it never writes new code.
  const stages = STAGES.filter(([key]) => !(run.code && key === "writing_signals"))
  const now = stages.findIndex(([key]) => key === (run.stage ?? "queued"))
  return (
    <div className="container-page max-w-[640px] py-12">
      <h1 className="text-[28px] leading-tight lg:text-[38px]">{run.kind === "final_check" ? "Running the final check" : "Testing your strategy"}</h1>
      <p className="mt-2 text-muted">{run.name}. This can take a few minutes. You can leave this page and find it under History.</p>
      <p role="status" className="sr-only">
        {stages[Math.max(now, 0)][1]}
      </p>
      <ol className="mt-6 space-y-2">
        {stages.map(([key, label], i) => (
          <li key={key} aria-current={i === now ? "step" : undefined} className={i === now ? "font-semibold" : "text-muted"}>
            <span aria-hidden="true" className="inline-block w-7">
              {i < now ? "✓" : i === now ? "●" : "○"}
            </span>
            {label}
            {i < now && <span className="sr-only"> (done)</span>}
          </li>
        ))}
      </ol>
      <div className="mt-4">
        <Alert message={error} />
      </div>
    </div>
  )
}

function Failed({ run }: { run: Run }) {
  const navigate = useNavigate()
  return (
    <div className="container-page max-w-[640px] py-12">
      <h1 className="text-[28px] leading-tight lg:text-[38px]">This test didn't finish</h1>
      <p className="mt-3 mb-6 font-medium break-words text-loss" role="alert">
        {run.error ?? "Something went wrong on our side. Try again."}
      </p>
      <button type="button" className="btn-primary" onClick={() => navigate("/app", { state: { from: run } })}>
        Check the rules and try again
      </button>
    </div>
  )
}

/** The left column: what was tested, and what to do next. */
function Strategy({ run }: { run: Run }) {
  const navigate = useNavigate()
  const [others, setOthers] = useState<RunSummary[]>([])
  const [setup, setSetup] = useState<Setup | null>(null)
  const [starting, setStarting] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    api<RunSummary[]>("/runs").then(setOthers, () => {})
    api<Setup>("/setup").then(setSetup, () => {})
  }, [run.id])

  const checked = others.find((r) => r.kind === "final_check" && r.parent_id === run.id && r.status !== "failed")
  const seenBefore = others.some((r) => r.kind === "final_check" && r.symbol === run.symbol && r.status !== "failed")

  async function finalCheck() {
    setStarting(true)
    setProblem(null)
    try {
      const created = await api<{ id: number }>(`/runs/${run.id}/final-check`, {})
      navigate(`/app/runs/${created.id}`)
    } catch (e) {
      setProblem(messageOf(e))
      setStarting(false)
    }
  }

  const size = run.spec.contracts ? `${run.spec.contracts} contract(s)` : `${money(run.spec.risk_dollars ?? 0)} risk`
  return (
    <aside className="space-y-5 rounded-card bg-surface p-5 shadow-card lg:sticky lg:top-24">
      <div>
        <h2 className="h3">{run.spec.name}</h2>
        {run.kind === "final_check" && <p className="sample-tag mt-2">Final check on unseen days</p>}
        <p className="mt-2 text-sm text-muted">
          {run.spec.symbol} · {run.spec.bar_minutes}-minute bars · {size} · {run.profile.label}
        </p>
      </div>
      <dl className="space-y-2 text-sm">
        <div>
          <dt className="font-semibold">Entries</dt>
          {run.spec.entry_rules.map((rule) => (
            <dd key={rule}>{rule}</dd>
          ))}
        </div>
        <div>
          <dt className="font-semibold">Stop</dt>
          <dd>{run.spec.stop}</dd>
        </div>
        <div>
          <dt className="font-semibold">Target</dt>
          <dd>{run.spec.target ?? "None"}</dd>
        </div>
      </dl>
      <button type="button" className="btn-primary w-full" onClick={() => navigate("/app", { state: { from: run } })}>
        Change one thing and retest
      </button>
      {checked && (
        <Link className="link inline-flex min-h-11 items-center" to={`/app/compare?a=${run.id}&b=${checked.id}`}>
          Compare with its final check
        </Link>
      )}
      {run.kind === "test" && !checked && (
        <div className="border-t border-line pt-4">
          <h3 className="text-lg">Final check</h3>
          <p className="mt-1 mb-3 text-sm text-muted">
            The newest days, from {run.period?.unseen_from}, were kept back. Use them once, when you've stopped changing things.
            {seenBefore && " You've already seen these days in another test, so they're less of a fresh test now."}
          </p>
          <button type="button" className="btn-secondary w-full" onClick={finalCheck} disabled={starting || setup?.runs_left_today === 0}>
            Run the final check
          </button>
          {setup?.runs_left_today === 0 && <p className="mt-2 text-sm">You've used all your tests for today.</p>}
        </div>
      )}
      {run.parent_id && (
        <Link className="link inline-flex min-h-11 items-center" to={`/app/compare?a=${run.parent_id}&b=${run.id}`}>
          Compare with the original test
        </Link>
      )}
      <Alert message={problem} />
    </aside>
  )
}
