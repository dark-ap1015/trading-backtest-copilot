import { useRef, useState, type ReactNode } from "react"
import { Link, Navigate } from "react-router"
import { LogoMark } from "../components/Logo"
import { apiUrl } from "../config/api"
import { useDocumentTitle } from "../lib/useDocumentTitle"
import { useSignups } from "../lib/useSignups"
import { useSession } from "../session/context"

const MIN_PASSWORD = 10

interface FieldErrors {
  email?: string
  password?: string
}

export function LoginPage() {
  const { signups } = useSignups()
  return (
    <AuthForm
      mode="login"
      title="Log in"
      button="Log in"
      busyButton="Logging in..."
      footer={
        signups === "closed" ? (
          <Link to="/demo" className="link inline-flex min-h-11 items-center">
            See the demo
          </Link>
        ) : (
          <>
            New here?{" "}
            <Link to="/signup" className="link inline-flex min-h-11 items-center">
              Create an account
            </Link>
          </>
        )
      }
    />
  )
}

export function SignupPage() {
  const { signups, loading } = useSignups()
  if (loading) {
    return (
      <p role="status" className="p-8 text-muted">
        Loading...
      </p>
    )
  }
  if (signups === "closed") return <SignupsClosed />
  return (
    <AuthForm
      mode="signup"
      title="Create your account"
      intro={
        signups === "waitlist"
          ? "Create an account to join the waitlist. We're letting a few traders in at a time."
          : "Describe a setup and run your first test in minutes."
      }
      button="Create account"
      busyButton="Creating account..."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="link inline-flex min-h-11 items-center">
            Log in
          </Link>
        </>
      }
    />
  )
}

function SignupsClosed() {
  useDocumentTitle("Sign-ups are closed")
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center bg-linear-to-b from-brand-tint to-canvas px-4 py-10">
      <div className="w-full max-w-[480px] rounded-card bg-surface p-6 shadow-card sm:p-10">
        <Link to="/" aria-label="Home" className="inline-flex size-11 items-center text-brand">
          <LogoMark size={40} />
        </Link>
        <h1 className="mt-4 text-[32px] leading-tight tracking-tight">Sign-ups are closed</h1>
        <p className="mt-2 text-muted">We aren't taking new accounts. You can look at example results without one.</p>
        <Link to="/demo" className="btn-primary mt-7 w-full">
          See the demo
        </Link>
        <p className="mt-6 border-t border-line pt-4 text-center">
          Already have an account?{" "}
          <Link to="/login" className="link inline-flex min-h-11 items-center">
            Log in
          </Link>
        </p>
      </div>
    </main>
  )
}

interface AuthFormProps {
  mode: "login" | "signup"
  title: string
  intro?: string
  button: string
  busyButton: string
  footer: ReactNode
}

function AuthForm({ mode, title, intro, button, busyButton, footer }: AuthFormProps) {
  useDocumentTitle(title)
  const session = useSession()
  const isSignup = mode === "signup"
  const [showPassword, setShowPassword] = useState(false)
  const [sending, setSending] = useState(false)
  const [justSignedUp, setJustSignedUp] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const emailRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)

  // New accounts land on a builder that already has an example in it.
  if (session.status === "signedIn") return <Navigate to="/app" replace state={{ showExample: justSignedUp }} />

  function showFieldErrors(errors: FieldErrors) {
    setFieldErrors(errors)
    ;(errors.email ? emailRef : passwordRef).current?.focus()
  }

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    const email = String(data.get("email")).trim()
    const password = String(data.get("password"))

    setFormError(null)
    setFieldErrors({})
    const errors: FieldErrors = {}
    if (!/^\S+@\S+\.\S+$/.test(email)) errors.email = "Enter an email address, like name@example.com."
    if (!password) errors.password = "Enter your password."
    else if (isSignup && password.length < MIN_PASSWORD)
      errors.password = `Use at least ${MIN_PASSWORD} characters. This one has ${password.length}.`
    if (errors.email || errors.password) return showFieldErrors(errors)

    setSending(true)
    try {
      const res = await fetch(apiUrl(`/auth/${mode}`), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(
          isSignup ? { email, password, marketing_opt_in: data.get("updates") === "on" } : { email, password },
        ),
      })
      if (res.ok) {
        setJustSignedUp(isSignup)
        session.signIn()
        return
      }
      const body = await res.json().catch(() => null)
      if (res.status === 422) showFieldErrors({ email: "That email address doesn't look right. Check it and try again." })
      else if (typeof body?.detail === "string") setFormError(body.detail)
      else setFormError("Something went wrong on our side. Try again in a minute.")
    } catch {
      setFormError("We couldn't reach the server. Check your connection and try again.")
    } finally {
      setSending(false)
    }
  }

  return (
    <main className="flex min-h-dvh flex-col items-center justify-center bg-linear-to-b from-brand-tint to-canvas px-4 py-10">
      <div className="w-full max-w-[480px] rounded-card bg-surface p-6 shadow-card sm:p-10">
        <Link to="/" aria-label="Home" className="inline-flex size-11 items-center text-brand">
          <LogoMark size={40} />
        </Link>
        <h1 className="mt-4 text-[32px] leading-tight tracking-tight">{title}</h1>
        {intro && <p className="mt-2 text-muted">{intro}</p>}

        <div role="alert">
          {formError && (
            <p className="mt-5 rounded-control bg-[#fdecec] px-4 py-3 font-medium text-loss">{formError}</p>
          )}
        </div>

        <form onSubmit={handleSubmit} noValidate className="mt-6">
          <label htmlFor="email" className="label">
            Email
          </label>
          <input
            ref={emailRef}
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            className="field"
            aria-invalid={!!fieldErrors.email}
            aria-describedby={fieldErrors.email ? "email-error" : undefined}
          />
          <FieldError id="email-error" message={fieldErrors.email} />

          <label htmlFor="password" className="label mt-5">
            Password
          </label>
          <div className="relative">
            <input
              ref={passwordRef}
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete={isSignup ? "new-password" : "current-password"}
              maxLength={200}
              className="field pr-16"
              aria-invalid={!!fieldErrors.password}
              aria-describedby={fieldErrors.password ? "password-error" : isSignup ? "password-hint" : undefined}
            />
            <button
              type="button"
              className="absolute inset-y-0.5 right-1 min-h-11 px-3 text-sm font-medium text-brand underline underline-offset-4"
              aria-label={showPassword ? "Hide password" : "Show password"}
              onClick={() => setShowPassword(!showPassword)}
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
          {isSignup && !fieldErrors.password && (
            <p id="password-hint" className="mt-1.5 text-sm text-muted">
              At least {MIN_PASSWORD} characters.
            </p>
          )}
          <FieldError id="password-error" message={fieldErrors.password} />

          <button type="submit" disabled={sending} className="btn-primary mt-7 w-full">
            {sending ? busyButton : button}
          </button>

          {isSignup && (
            <>
              <label className="mt-4 flex min-h-11 items-center gap-3 text-sm">
                <input type="checkbox" name="updates" className="size-5 shrink-0 accent-brand" />
                Send me product updates
              </label>
              <p className="mt-2 text-sm text-muted">
                By creating an account you agree to the{" "}
                <Link to="/terms" className="link">
                  Terms
                </Link>{" "}
                and{" "}
                <Link to="/privacy" className="link">
                  Privacy Policy
                </Link>
                .
              </p>
            </>
          )}
        </form>
        <p className="mt-6 border-t border-line pt-4 text-center">{footer}</p>
      </div>
    </main>
  )
}

function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) return null
  return (
    <p id={id} className="mt-1.5 text-sm font-medium text-loss">
      {message}
    </p>
  )
}
