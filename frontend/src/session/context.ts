import { createContext, useContext } from "react"

/** "offline" means the server could not be reached, so we don't know. */
export type SessionStatus = "checking" | "signedIn" | "signedOut" | "offline"

export interface Session {
  status: SessionStatus
  check: () => Promise<void>
  /** Call after a successful login or sign up. */
  signIn: () => void
  /** Ends the session, then runs `leave` before protected pages react. False if the server failed. */
  signOut: (leave: () => void | Promise<void>) => Promise<boolean>
}

export const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error("useSession must be used inside SessionProvider")
  return session
}
