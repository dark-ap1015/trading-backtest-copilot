import { useState } from "react"
import { useNavigate } from "react-router"
import { useSession } from "../session/context"
import { api, messageOf } from "./api"
import { Alert, Field } from "./fields"

export default function Account() {
  const navigate = useNavigate()
  const session = useSession()
  const [password, setPassword] = useState("")
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function remove(e: React.FormEvent) {
    e.preventDefault()
    if (!password) return setProblem("Enter your password to delete your account.")
    setSending(true)
    setProblem(null)
    try {
      await api("/auth/account", { password }, "DELETE")
      await session.signOut(() => navigate("/", { replace: true, flushSync: true }))
    } catch (error) {
      setProblem(messageOf(error))
      setSending(false)
    }
  }

  return (
    <div className="container-page max-w-[640px] py-10">
      <h1 className="text-[28px] leading-tight lg:text-[38px]">Account</h1>
      <form onSubmit={remove} className="mt-6 space-y-4 rounded-card bg-surface p-5 shadow-card sm:p-6">
        <h2 className="h3">Delete your account</h2>
        <p>
          This permanently removes your account, your saved tests, your strategies and any old backtests. It can't be
          undone. Copies in our database backups remain until those backups are deleted.
        </p>
        <Field label="Your password">
          {(props) => (
            <input
              {...props}
              type="password"
              autoComplete="current-password"
              maxLength={200}
              className="field"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          )}
        </Field>
        <Alert message={problem} />
        <button type="submit" className="btn-primary" disabled={sending}>
          {sending ? "Deleting..." : "Delete my account permanently"}
        </button>
      </form>
    </div>
  )
}
