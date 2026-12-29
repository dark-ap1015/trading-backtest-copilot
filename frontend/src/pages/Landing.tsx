import type { ReactNode } from "react"
import { Link } from "react-router"
import EvaluationChart from "../charts/EvaluationChart"
import {
  SAMPLE_DRAWDOWN,
  SAMPLE_TARGET,
  failingRun,
  greenTradeRun,
  passingRun,
  sampleReport,
} from "../charts/sample"
import SiteFooter from "../components/SiteFooter"
import SiteHeader from "../components/SiteHeader"
import { brand } from "../config/brand"
import { useDocumentTitle } from "../lib/useDocumentTitle"
import { useSignups } from "../lib/useSignups"
import { useSession } from "../session/context"

export default function Landing() {
  useDocumentTitle()
  const signedIn = useSession().status === "signedIn"
  const { signups } = useSignups()
  const closed = signups === "closed"
  const start = signedIn
    ? { to: "/app", label: "Test my strategy" }
    : closed
      ? { to: "/demo", label: "See the demo" }
      : { to: "/signup", label: "Test my strategy" }

  return (
    <>
      <a href="#main" className="btn-secondary absolute -top-20 left-4 z-30 focus:top-3">
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" tabIndex={-1} className="outline-none">
        {brand.inDevelopment && (
          <p className="bg-brand-tint px-5 py-2.5 text-center text-sm font-medium text-brand">
            In development. Examples on this page are sample data, not real results.
          </p>
        )}
        <Hero start={start} />
        <Problem />
        <ExampleResult />
        <HowItWorks />
        <WhatYouGet />
        <Honesty />
        <Faq />
        <section className="on-navy bg-navy py-16 text-white lg:py-24">
          <div className="container-page flex flex-col items-start gap-8 lg:flex-row lg:items-center lg:justify-between">
            <h2 className="h2 max-w-[20ch]">Know what breaks your strategy before you buy the next evaluation.</h2>
            <Link to={start.to} className="btn-primary min-h-14 px-8 text-lg">
              {start.label}
            </Link>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  )
}

function Hero({ start }: { start: { to: string; label: string } }) {
  return (
    <section className="py-12 lg:py-20">
      <div className="container-page grid items-center gap-12 lg:grid-cols-[1.1fr_1fr] lg:gap-14">
        <div>
          <h1 className="h1">Find out if your strategy survives the prop firm rules.</h1>
          <p className="lead mt-6 max-w-[34em]">
            Describe your futures setup in plain English. We test it on historical data against your evaluation's
            drawdown, daily loss and consistency rules.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-x-7 gap-y-3">
            <Link to={start.to} className="btn-primary min-h-14 px-8 text-lg">
              {start.label}
            </Link>
            <a href="#example" className="link inline-flex min-h-11 items-center">
              See an example result
            </a>
          </div>
        </div>
        <div className="min-w-0 rounded-card bg-surface p-5 shadow-card md:p-7">
          <div className="mb-5 flex items-start justify-between gap-4">
            <div>
              <p className="font-display text-2xl font-bold text-profit">✓ Passed on day 12</p>
              <p className="text-sm text-muted">Opening range breakout, 50K evaluation</p>
            </div>
            <span className="sample-tag shrink-0">Sample data</span>
          </div>
          <EvaluationChart
            points={passingRun}
            balanceName="Balance"
            target={SAMPLE_TARGET}
            height={280}
            summary="Sample data. The account balance climbs from $50,000 to $53,060 over 12 days, passing the $53,000 target. The drawdown floor trails up behind it and is never touched."
          />
        </div>
      </div>
    </section>
  )
}

function Problem() {
  return (
    <section className="section bg-surface">
      <div className="container-page">
        <h2 className="h2 max-w-[18ch]">A profitable strategy can still blow the account.</h2>
        <p className="lead mt-5 max-w-[38em]">
          Your trade runs up $2,400 and the floor trails up behind it. Price pulls back. You're still $350 in profit,
          and the account is gone.
        </p>
        <div className="mt-10">
          <div className="mb-3">
            <span className="sample-tag">Illustration</span>
          </div>
          <EvaluationChart
            points={greenTradeRun}
            balanceName="Live equity"
            breach="Failed while up $350"
            height={400}
            summary="Illustration of one trade on a $50,000 account with a $2,000 drawdown that trails live equity. Equity peaks at $52,400, which lifts the floor to $50,400. Price pulls back to $50,350, below the floor, so the account fails with the trade $350 in profit."
          />
        </div>
        <p className="mt-6 max-w-[62ch] text-muted">
          This account uses a ${SAMPLE_DRAWDOWN.toLocaleString("en-US")} drawdown that trails live equity. A normal
          backtest would count this trade as a win.
        </p>
      </div>
    </section>
  )
}

function ExampleResult() {
  const { startDates, passed, failedDrawdown, failedDailyLoss, unfinished } = sampleReport
  const outcomes = [
    { name: "Passed", count: passed, bar: "bg-profit" },
    { name: "Failed: trailing drawdown", count: failedDrawdown, bar: "bg-loss" },
    { name: "Failed: daily loss limit", count: failedDailyLoss, bar: "bg-loss" },
    { name: "Unfinished when the data ended", count: unfinished, bar: "bg-border-strong" },
  ]
  return (
    <section id="example" className="section">
      <div className="container-page">
        <h2 className="h2 max-w-[22ch]">See the trade that ended the account.</h2>
        <p className="lead mt-5 max-w-[38em]">
          Every result names the rule that failed you, when it happened, and one change worth testing.
        </p>

        <article className="mt-10 rounded-card bg-surface p-5 shadow-card md:p-10">
          <span className="sample-tag">Sample data</span>
          <h3 className="mt-4 font-display text-[28px] leading-tight font-bold lg:text-4xl">
            Passed in {Math.round((passed / startDates) * 100)}% of {startDates} start dates
          </h3>
          <p className="mt-2 text-muted">
            1 NQ contract, 30-point stop. 50K evaluation: $3,000 target, $2,000 end-of-day trailing drawdown, $1,000
            daily loss limit.
          </p>

          <dl className="mt-8 grid gap-4">
            {outcomes.map((o) => (
              <div key={o.name} className="grid items-center gap-x-5 gap-y-1 sm:grid-cols-[16rem_1fr]">
                <dt>{o.name}</dt>
                <dd className="flex items-center gap-3 font-semibold tabular-nums">
                  <span className={`h-4 rounded-r ${o.bar}`} style={{ width: `${(o.count / startDates) * 200}%` }} />
                  {o.count}
                </dd>
              </div>
            ))}
          </dl>

          <div className="mt-12 grid gap-10 lg:grid-cols-[1.4fr_1fr] lg:gap-14">
            <div className="min-w-0">
              <h4 className="mb-4 font-display text-xl font-bold">One start date that failed</h4>
              <EvaluationChart
                points={failingRun}
                balanceName="Balance"
                target={SAMPLE_TARGET}
                breach="Failed on day 10"
                height={320}
                explorable
                summary="Sample data. The balance peaks at $51,980 on day 7, which lifts the floor to $49,980. Three losing days follow, and on day 10 equity falls to $49,960, below the floor."
              />
            </div>
            <div>
              <h4 className="font-display text-xl font-bold">What ended it</h4>
              <p className="mt-2">
                <strong className="text-loss">Trailing drawdown, day 10 at 10:42 ET.</strong> The second trade of the
                day opened with $150 of room above the floor, and its stop risked $600.
              </p>
              <h4 className="mt-7 font-display text-xl font-bold">One change to test</h4>
              <p className="mt-2">
                Trade 5 MNQ instead of 1 NQ. The same 30-point stop then risks $300 instead of $600.
              </p>
            </div>
          </div>
          <p className="mt-10 border-t border-line pt-5 text-sm text-muted">
            These numbers are made up to show the format. Hypothetical results have many limits and do not predict
            future results. <Link to="/risk" className="link">Read the risk disclosure</Link>
          </p>
        </article>
      </div>
    </section>
  )
}

function HowItWorks() {
  const steps = [
    {
      title: "Describe your setup",
      text: "Write it the way you'd explain it to another trader. No code and no indicator menus.",
    },
    {
      title: "Check the rules we understood",
      text: "You see the entry, stop, target and session as we read them. Fix anything that's off before the test runs.",
    },
    {
      title: "See if it passes, and what broke it",
      text: "You get the pass rate, the rule that failed you most, and the trade where it happened.",
    },
  ]
  return (
    <section id="how-it-works" className="section bg-surface">
      <div className="container-page">
        <h2 className="h2">Go from an idea to an answer in three steps.</h2>
        <ol className="mt-10 grid gap-10 md:grid-cols-3">
          {steps.map((step, i) => (
            <li key={step.title}>
              <span className="font-display text-4xl font-bold text-brand" aria-hidden="true">
                {i + 1}
              </span>
              <h3 className="h3 mt-3">{step.title}</h3>
              <p className="mt-2 max-w-[42ch] text-muted">{step.text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

function WhatYouGet() {
  return (
    <section id="pass-rate" className="section">
      <div className="container-page grid gap-12 lg:grid-cols-[1.25fr_1fr] lg:gap-20">
        <div>
          <h2 className="h2 max-w-[18ch]">One good month proves nothing. Test every start date.</h2>
          <p className="lead mt-5 max-w-[34em]">
            Start the same evaluation a week later and you can get a different answer. We start one on every trading day
            in the data and count how many pass, fail or never finish.
          </p>
          <p className="mt-5 max-w-[60ch] text-muted">
            That is your historical pass rate. It tells you how the strategy did, not your odds of passing next time.
          </p>
        </div>
        <ul className="divide-y divide-line border-y border-line lg:self-center">
          <Benefit title="The exact breach">The time, the trade, the rule, and how far past the floor you went.</Benefit>
          <Benefit title="Mini or micro">Run the same setup at a smaller size and compare the real results.</Benefit>
          <Benefit title="Costs included">Commissions and slippage come off every trade before the rules are checked.</Benefit>
        </ul>
      </div>
    </section>
  )
}

function Benefit({ title, children }: { title: string; children: string }) {
  return (
    <li className="py-5">
      <h3 className="h3">{title}</h3>
      <p className="mt-1 text-muted">{children}</p>
    </li>
  )
}

function Honesty() {
  const rules = [
    ["Entries fill on the next bar", "You can't buy the close of the candle that gave the signal."],
    ["Costs are on by default", "Every trade pays commission and slippage. You can edit both."],
    ["Ties go against you", "If a bar touches your stop and your target, we count the stop first."],
    ["No peeking ahead", "Each test is checked for signals that used future prices. If one did, we reject it."],
  ]
  return (
    <section className="section bg-surface">
      <div className="container-page">
        <h2 className="h2 max-w-[24ch]">A flattering backtest costs you the next evaluation fee.</h2>
        <p className="lead mt-5 max-w-[38em]">So when the data leaves room for doubt, we assume the worse outcome.</p>
        <dl className="mt-10 grid gap-x-16 gap-y-8 md:grid-cols-2">
          {rules.map(([title, text]) => (
            <div key={title}>
              <dt className="font-display text-xl font-bold">{title}</dt>
              <dd className="mt-1 text-muted">{text}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-10 max-w-[65ch] text-muted">
          It still has limits. One-minute bars don't show every tick, and a backtest can't measure how you trade under
          pressure.
        </p>
      </div>
    </section>
  )
}

function Faq() {
  const questions: [string, ReactNode][] = [
    ["Do I need to code?", "No. You describe the strategy in plain English and confirm the rules we understood."],
    [
      "Which markets and firms does it cover?",
      "It's being built for ES, NQ, MES and MNQ, traded intraday. You'll be able to enter your own evaluation's rules or start from a preset that shows when we last checked it against the firm's site.",
    ],
    [
      "How accurate is it?",
      "It's a simulation on historical one-minute bars, with estimated costs. Real fills will differ. When a result depends on price moves inside a single minute, we tell you.",
    ],
    [
      "Does passing here mean I will pass?",
      "No. It shows how the strategy would have done in the past, and markets change. Use it to find weak spots, not to predict a result.",
    ],
    [
      "Are you affiliated with any prop firm?",
      "No. Firm names are only used to describe their public rules. Always check the current rules on the firm's own site.",
    ],
  ]
  return (
    <section id="faq" className="section">
      <div className="container-page grid gap-8 lg:grid-cols-[1fr_2fr] lg:gap-16">
        <h2 className="h2">Fair questions, straight answers.</h2>
        <div className="divide-y divide-line border-y border-line">
          {questions.map(([question, answer]) => (
            <details key={question} className="group">
              <summary className="flex min-h-16 list-none items-center justify-between gap-4 py-4 [&::-webkit-details-marker]:hidden">
                <h3 className="text-lg font-semibold">{question}</h3>
                <svg
                  width="20"
                  height="20"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.5"
                  aria-hidden="true"
                  className="shrink-0 text-brand group-open:rotate-180"
                >
                  <path d="M4 7l6 6 6-6" />
                </svg>
              </summary>
              <p className="max-w-[65ch] pb-6 text-muted">{answer}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}
