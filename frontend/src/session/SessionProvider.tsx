import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react"
import { apiUrl } from "../config/api"
import { SessionContext, type SessionStatus } from "./context"

function fetchStatus(): Promise<SessionStatus> {
  return fetch(apiUrl("/auth/me"), { credentials: "include" })
    .then((res): SessionStatus => (res.ok ? "signedIn" : res.status === 401 ? "signedOut" : "offline"))
    .catch((): SessionStatus => "offline")
}

export default function SessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<SessionStatus>("checking")

  useEffect(() => {
    // If someone logged in while this was loading, keep that newer answer.
    fetchStatus().then((loaded) => setStatus((now) => (now === "checking" ? loaded : now)))
  }, [])

  const check = useCallback(async () => {
    setStatus("checking")
    setStatus(await fetchStatus())
  }, [])

  const signOut = useCallback(async (leave: () => void | Promise<void>) => {
    try {
      const res = await fetch(apiUrl("/auth/logout"), { method: "POST", credentials: "include" })
      if (!res.ok) return false
    } catch {
      return false
    }
    await leave()
    setStatus("signedOut")
    return true
  }, [])

  const session = useMemo(
    () => ({ status, check, signIn: () => setStatus("signedIn"), signOut }),
    [status, check, signOut],
  )
  return <SessionContext value={session}>{children}</SessionContext>
}
