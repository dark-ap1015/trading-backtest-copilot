import type { ReactNode } from "react"
import { Link } from "react-router"
import { Logo } from "../components/Logo"
import SiteFooter from "../components/SiteFooter"
import { brand } from "../config/brand"
import { HYPOTHETICAL_STATEMENT } from "../config/disclaimer"
import { useDocumentTitle } from "../lib/useDocumentTitle"
import { useSignups } from "../lib/useSignups"

function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  useDocumentTitle(title)
  return (
    <>
      <header className="border-b border-line bg-surface">
        <div className="container-page flex min-h-[72px] items-center">
          <Link to="/" className="inline-flex min-h-11 items-center text-brand">
            <Logo />
          </Link>
        </div>
      </header>
      <main className="container-page py-12 lg:py-16">
        <h1 className="text-[38px] leading-tight tracking-tight">{title}</h1>
        <p className="mt-4 inline-block rounded-control bg-[#fdecec] px-4 py-2 font-semibold text-loss">
          Draft - needs legal review
        </p>
        <div className="mt-8 max-w-[65ch] [&_h2]:mt-9 [&_h2]:mb-2 [&_h2]:text-[22px] [&_li]:mb-1.5 [&_p]:mb-4 [&_ul]:mb-4 [&_ul]:list-disc [&_ul]:pl-6">
          {children}
        </div>
      </main>
      <SiteFooter />
    </>
  )
}

function Contact() {
  return brand.supportEmail ? (
    <a className="link" href={`mailto:${brand.supportEmail}`}>
      {brand.supportEmail}
    </a>
  ) : (
    <strong>[contact email to be added before launch]</strong>
  )
}

export function TermsPage() {
  return (
    <LegalPage title="Terms of use">
      <p>
        These terms cover your use of {brand.name}. The service is still in development and may change, break or lose
        data.
      </p>
      <h2>What the service is</h2>
      <p>
        {brand.name} tests trading ideas on historical data. It is an educational tool. It does not give financial,
        investment or trading advice, it does not place trades, and it does not manage money.
      </p>
      <h2>No promise of results</h2>
      <p>
        Results are hypothetical. We do not promise that a strategy will make money, that you will pass an evaluation,
        or that a prop firm will fund or pay you. You are responsible for your own trading decisions.
      </p>
      <h2>Prop firms</h2>
      <p>
        We are not affiliated with any prop firm. Firms change their rules, and our description of a rule may be out of
        date. The firm's own published rules always apply.
      </p>
      <h2>Your account</h2>
      <ul>
        <li>Keep your password private. You are responsible for activity on your account.</li>
        <li>Give an email address that belongs to you.</li>
        <li>Do not try to break, overload or get around limits on the service.</li>
        <li>Do not resell or redistribute market data shown in the service.</li>
      </ul>
      <h2>Your strategies</h2>
      <p>
        The strategies you write remain yours. You allow us to store and process them so that we can run your tests and
        show you the results.
      </p>
      <h2>To be completed with a lawyer</h2>
      <p>
        <strong>
          [Legal entity, governing law, limits on liability, minimum age, ending an account, and how changes are
          announced]
        </strong>
      </p>
      <h2>Contact</h2>
      <p>
        <Contact />
      </p>
    </LegalPage>
  )
}

export function PrivacyPage() {
  const waitlist = useSignups().signups === "waitlist"
  return (
    <LegalPage title="Privacy policy">
      <p>This page describes what {brand.name} stores today and which companies help us run it.</p>
      <h2>What we store</h2>
      <ul>
        <li>Your email address. Older accounts also have a username.</li>
        <li>A scrambled (hashed) version of your password. We cannot read the original.</li>
        <li>Whether you chose to receive product updates, and whether your account has been approved.</li>
        <li>The strategies you write, your answers to our questions, the settings you choose, and the results.</li>
        <li>How much AI processing each request used, so we can limit costs.</li>
      </ul>
      <h2>What we use it for</h2>
      <ul>
        <li>
          {waitlist
            ? "Your email: to decide who gets access from the waitlist, to tell you about your place on it, and to sign you in."
            : "Your email: to sign you in."}
        </li>
        <li>Your password: to sign you in.</li>
        <li>Your strategies and settings: to run your tests and show you the results and history.</li>
        <li>Usage counts and network address: to limit cost and abuse.</li>
        <li>Your choice about product updates: we only send them if you ticked the box.</li>
      </ul>
      <p>We do not use your data for advertising.</p>
      <h2>Cookies</h2>
      <p>
        We use one cookie, named "session", which keeps you logged in. It holds your account number, can't be read by
        scripts on the page, and expires 14 days after you log in. Logging out removes it from your browser. We do not use
        advertising or analytics cookies.
      </p>
      <h2>Who else handles your data</h2>
      <ul>
        <li>
          <strong>Anthropic</strong> receives your strategy text, your answers and figures from your results, including
          the trade that ended an account, so its AI can write the test and explain it.
        </li>
        {waitlist && (
          <li>
            <strong>Google</strong> (Gmail) delivers our emails about the waitlist, so it receives your email address.
          </li>
        )}
        <li>
          <strong>E2B</strong> runs the generated test code in an isolated environment.
        </li>
      </ul>
      <p>We do not sell your personal information.</p>
      <h2>Network addresses</h2>
      <p>
        We briefly keep your IP address in memory to limit repeated sign-in attempts. It may also appear in server logs.
      </p>
      <h2>How long we keep it</h2>
      <p>
        We keep your account and saved tests until you delete your account. Nothing is deleted automatically.
      </p>
      <p>
        You can delete your account yourself on the Account page. That removes your account, strategies and results from
        our database. Copies remain in database backups until those are deleted. We keep the time of your last day's tests,
        with nothing that identifies you, to enforce daily limits. Companies that processed your data for us, listed
        above, may keep it under their own terms.
      </p>
      <p>
        If you can't log in, email <Contact /> from the address on your account and ask us to remove it.
      </p>
      <h2>To be completed with a lawyer</h2>
      <p>
        <strong>
          [Legal entity, how long data is kept, where it is stored, your rights by region, and how to request a copy of
          your data]
        </strong>
      </p>
      <h2>Contact</h2>
      <p>
        <Contact />
      </p>
    </LegalPage>
  )
}

export function RiskPage() {
  return (
    <LegalPage title="Risk disclosure">
      <p>
        Trading futures carries a substantial risk of loss and is not suitable for everyone. You can lose more than you
        first put in. Only trade with money you can afford to lose.
      </p>
      <h2>Results here are hypothetical</h2>
      <blockquote className="mb-4 border-l-4 border-brand pl-4 font-medium">{HYPOTHETICAL_STATEMENT}</blockquote>
      <p>
        <strong>[A lawyer to confirm this statement, and whether NFA Compliance Rule 2-29 also applies.]</strong>
      </p>
      <p>In plain language, a backtest is limited because:</p>
      <ul>
        <li>No real trades were placed. Real fills, costs and delays will differ.</li>
        <li>The strategy may have been chosen because it looked good on this data.</li>
        <li>It cannot show how you would act during a losing streak.</li>
        <li>Markets change, and past results do not predict future results.</li>
      </ul>
      <h2>Pass rates</h2>
      <p>
        A historical pass rate counts how many past start dates would have passed. It is not the probability that you
        will pass an evaluation.
      </p>
      <h2>Not advice, not affiliated</h2>
      <p>
        {brand.name} is an educational tool, not financial advice. It is not affiliated with, endorsed by or sponsored by
        any prop firm.
      </p>
    </LegalPage>
  )
}

export function NotFoundPage() {
  useDocumentTitle("Page not found")
  return (
    <main className="container-page flex min-h-dvh flex-col items-start justify-center">
      <h1 className="h2">This page doesn't exist.</h1>
      <p className="mt-3 mb-7 text-muted">The link may be old or mistyped.</p>
      <Link to="/" className="btn-primary">
        Go to the home page
      </Link>
    </main>
  )
}
