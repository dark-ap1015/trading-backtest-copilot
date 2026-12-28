import { useRef, useState } from "react"
import { useLocation, useNavigate } from "react-router"
import AccountRules from "./AccountRules"
import { api, messageOf, useLoad } from "./api"
import { Alert, Field, NumberField } from "./fields"
import { CUSTOM_START } from "./profile"
import RulesForm from "./RulesForm"
import type { Parsed, Profile, Run, Setup, Spec } from "./types"

const EXAMPLES = [
  {
    title: "Opening range breakout",
    text: "ES 5 minute opening range breakout, stop at the other side of the range, target 2R.",
  },
  {
    title: "Prior day levels",
    text: "ES: after 9:45, go long when a 5 minute bar closes above yesterday's high and short when one closes below yesterday's low. 8 point stop, 16 point target, one trade a day.",
  },
  {
    title: "VWAP pullback",
    text: "NQ: between 9:45 and 11:30, buy when a 1 minute bar dips to VWAP and closes back above it. 20 point stop, 40 point target, 1 contract.",
  },
]

export default function Builder() {
  const { data: setup, error } = useLoad<Setup>("/setup")
  if (error) {
    return (
      <div className="container-page py-16">
        <Alert message={error} />
      </div>
    )
  }
  if (!setup) {
    return (
      <p role="status" className="container-page py-16 text-muted">
        Loading...
      </p>
    )
  }
  if (setup.approved === false) return <Waitlisted />
  return <BuilderForm setup={setup} />
}

function Waitlisted() {
  return (
    <div className="container-page max-w-[640px] py-12">
      <h1 className="text-[28px] leading-tight lg:text-[38px]">You're on the waitlist</h1>
      <p className="mt-3">
        Your account is saved. We're letting a few traders in at a time, and you can run tests once yours is approved.
      </p>
      <p className="mt-3 text-muted">
        We don't send an email yet, so log in again later to check. You can delete your account under Account.
      </p>
    </div>
  )
}

/** Contract fees differ, so this is only a starting figure that the user should replace. */
const assumedCommission = (symbol: string) => (symbol.startsWith("M") ? 0.5 : 2.5)

function startingProfile(setup: Setup, from?: Run): Profile {
  if (!from) return setup.presets[0] ?? CUSTOM_START
  const preset = setup.presets.find((p) => p.id === from.profile.id && p.version === from.profile.version)
  return preset ?? { ...from.profile, id: "custom" }
}

function BuilderForm({ setup }: { setup: Setup }) {
  const state = useLocation().state as { from?: Run; showExample?: boolean } | null
  const from = state?.from
  const navigate = useNavigate()

  const [description, setDescription] = useState(from?.description ?? (state?.showExample ? EXAMPLES[0].text : ""))
  const [profile, setProfile] = useState(() => startingProfile(setup, from))
  const [parsed, setParsed] = useState<Parsed | null>(
    from ? { status: "ready", message: "Copied from your earlier test. Change one thing and run it.", spec: from.spec, questions: [], unsupported: [] } : null,
  )
  const [spec, setSpec] = useState<Spec | null>(from?.spec ?? null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  // undefined means untouched, so the assumed figure for the market is shown.
  const [commission, setCommission] = useState<number | null | undefined>(from ? from.costs.commission_cents / 100 : undefined)
  const [slippage, setSlippage] = useState<number | null>(from?.costs.slippage_ticks ?? 1)
  const [start, setStart] = useState(from?.period?.first_day ?? "")
  const [end, setEnd] = useState(from?.period?.last_day ?? "")
  const [busy, setBusy] = useState<"reading" | "starting" | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const nextStep = useRef<HTMLHeadingElement>(null)

  const market = setup.markets.find((m) => m.symbol === spec?.symbol)
  const noRuns = setup.runs_left_today === 0

  function describe(text: string) {
    setDescription(text)
    // The rules shown no longer match what is written.
    setParsed(null)
    setSpec(null)
    setAnswers({})
    setProblem(null)
  }

  async function read(e?: React.FormEvent) {
    e?.preventDefault()
    if (!description.trim()) return setProblem("Describe your strategy first.")
    setBusy("reading")
    setProblem(null)
    try {
      const given = Object.entries(answers)
        .filter(([, answer]) => answer.trim())
        .map(([question, answer]) => ({ question, answer }))
      const reply = await api<Parsed>("/strategies/parse", { description, answers: given })
      setParsed(reply)
      setSpec(reply.status === "ready" ? reply.spec : null)
      setTimeout(() => nextStep.current?.focus(), 0)
    } catch (error) {
      setProblem(messageOf(error))
    } finally {
      setBusy(null)
    }
  }

  async function run(e: React.FormEvent) {
    e.preventDefault()
    if (!spec) return
    if (commission === null) return setProblem("Enter your commission. Use 0 if there is none.")
    setBusy("starting")
    setProblem(null)
    try {
      const created = await api<{ id: number }>("/runs", {
        description,
        spec: { ...spec, entry_rules: spec.entry_rules.filter((rule) => rule.trim()) },
        confirmed: true,
        ...(profile.id === "custom" ? { custom_profile: profile } : { preset_id: profile.id }),
        commission_dollars: commission === undefined ? assumedCommission(spec.symbol) : commission,
        slippage_ticks: slippage ?? 1,
        start: start || null,
        end: end || null,
        based_on: from?.id ?? null,
      })
      navigate(`/app/runs/${created.id}`)
    } catch (error) {
      setProblem(messageOf(error))
      setBusy(null)
    }
  }

  return (
    <div className="container-page max-w-[768px] space-y-6 py-8 lg:py-12">
      <div>
        <h1 className="text-[32px] leading-tight tracking-tight lg:text-[38px]">Test your strategy</h1>
        <p className="mt-2 text-muted">
          {setup.synthetic_prices
            ? "Prices are random sample data for now, so results say nothing about real trading."
            : "See whether it would have passed your evaluation, and which rule ended it if not."}
        </p>
      </div>
      {noRuns && (
        <p className="rounded-control bg-brand-tint px-4 py-3 font-medium text-brand">
          You've used all your tests for today. You can still write and check a strategy, then run it tomorrow.
        </p>
      )}
      {setup.markets.length === 0 && (
        <Alert message="No price data is loaded on the server, so tests can't run yet." />
      )}

      <AccountRules presets={setup.presets} profile={profile} onChange={setProfile} />

      <form onSubmit={read} className="rounded-card bg-surface p-5 shadow-card sm:p-6">
        <h2 className="h3">Your strategy</h2>
        <Field
          label="Strategy"
          className="mt-3"
          hint="ES, MES, NQ and MNQ day trades: entries at the market after a bar closes, with stops, targets, breakeven and trailing stops. Not yet: resting limit or stop entries, exits on an indicator or a timer, or partial profits."
        >
          {(props) => (
            <textarea {...props} rows={5} maxLength={4000} className="field" value={description} onChange={(e) => describe(e.target.value)} />
          )}
        </Field>
        <fieldset className="mt-3">
          <legend className="text-sm font-semibold">Try an example</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <button key={example.title} type="button" className="btn-secondary min-h-11 px-4 text-sm" onClick={() => describe(example.text)}>
                {example.title}
              </button>
            ))}
          </div>
        </fieldset>
        {!parsed && (
          <button type="submit" className="btn-primary mt-5 w-full sm:w-auto" disabled={busy !== null}>
            {busy === "reading" ? "Reading your strategy..." : "Check my rules"}
          </button>
        )}
      </form>

      {!spec && <Alert message={problem} />}

      {parsed && parsed.status !== "ready" && (
        <section className="rounded-card bg-surface p-5 shadow-card sm:p-6">
          <h2 ref={nextStep} tabIndex={-1} className="h3">
            {parsed.status === "needs_answers" ? "A few questions" : parsed.status === "unsupported" ? "We can't test this yet" : "That doesn't look like a strategy"}
          </h2>
          <p className="mt-2">{parsed.message}</p>
          {parsed.unsupported.length > 0 && (
            <ul className="mt-3 space-y-3">
              {parsed.unsupported.map((u) => (
                <li key={u.item}>
                  <strong>{u.item}.</strong> {u.reason}
                  {u.alternative && <span className="block text-muted">Closest we can test: {u.alternative}</span>}
                </li>
              ))}
            </ul>
          )}
          {parsed.status === "needs_answers" && (
            <form onSubmit={read} className="mt-4 space-y-5">
              {parsed.questions.map((q) => (
                <fieldset key={q.question}>
                  <legend className="font-semibold">{q.question}</legend>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {q.options.map((option) => (
                      <button
                        key={option}
                        type="button"
                        aria-pressed={answers[q.question] === option}
                        className="btn-secondary min-h-11 px-4 text-sm aria-pressed:bg-brand aria-pressed:text-white"
                        onClick={() => setAnswers({ ...answers, [q.question]: option })}
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                  <Field label="Or answer in your own words" className="mt-2">
                    {(props) => (
                      <input {...props} className="field" maxLength={500} value={answers[q.question] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.question]: e.target.value })} />
                    )}
                  </Field>
                </fieldset>
              ))}
              <button type="submit" className="btn-primary w-full sm:w-auto" disabled={busy !== null || parsed.questions.some((q) => !answers[q.question]?.trim())}>
                {busy === "reading" ? "Reading your strategy..." : "Use these answers"}
              </button>
            </form>
          )}
          {parsed.status !== "needs_answers" && <p className="mt-3 text-muted">Change your description above, then check it again.</p>}
          {parsed.status !== "needs_answers" && (
            <button type="button" className="btn-primary mt-4" onClick={() => read()} disabled={busy !== null}>
              Check again
            </button>
          )}
        </section>
      )}

      {spec && (
        <form onSubmit={run} className="rounded-card bg-surface p-5 shadow-card sm:p-6">
          <h2 ref={nextStep} tabIndex={-1} className="h3">
            Rules we understood
          </h2>
          <p className="mt-2 mb-5 text-muted">
            {parsed?.message} Anything marked <strong>Assumed</strong> is our guess. Change whatever is wrong.
          </p>
          <RulesForm spec={spec} markets={setup.markets} onChange={setSpec} />

          <h3 className="mt-7 mb-3 text-lg">Costs and dates</h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <NumberField
              label="Commission per contract, per side ($)"
              note={commission === undefined ? "A starting figure. Use your broker's, with all fees." : undefined}
              value={commission === undefined ? assumedCommission(spec.symbol) : commission}
              onChange={setCommission}
              step="0.01"
            />
            <NumberField label="Slippage (ticks per side)" hint="Applied to market and stop orders." value={slippage} onChange={setSlippage} step="1" />
            <Field label="First day" hint={market ? `Data starts ${market.first_day}.` : undefined}>
              {(props) => <input {...props} type="date" className="field" min={market?.first_day} max={market?.last_day} value={start} onChange={(e) => setStart(e.target.value)} />}
            </Field>
            <Field label="Last day" hint={market ? `Data ends ${market.last_day}. The newest 20% is kept back for one final check.` : undefined}>
              {(props) => <input {...props} type="date" className="field" min={market?.first_day} max={market?.last_day} value={end} onChange={(e) => setEnd(e.target.value)} />}
            </Field>
          </div>

          <div className="mt-6 space-y-3">
            <Alert message={problem} />
            <button type="submit" className="btn-primary w-full sm:w-auto" disabled={busy !== null || noRuns}>
              {busy === "starting" ? "Starting..." : "Confirm rules and run test"}
            </button>
            <p className="text-sm text-muted">
              {noRuns ? "No tests left today." : `${setup.runs_left_today} test${setup.runs_left_today === 1 ? "" : "s"} left today.`}
              {from && " If only account rules, size or costs changed, we reuse the same signal code."}
            </p>
          </div>
        </form>
      )}
    </div>
  )
}
