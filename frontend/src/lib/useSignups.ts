import { useLoad } from "../workspace/api"

export type Signups = "open" | "waitlist" | "closed"

/** Whether people can sign up. Until the server says so, or if it can't be reached, we treat it as closed. */
export function useSignups(): { signups: Signups; loading: boolean } {
  const { data, error } = useLoad<{ signups: Signups }>("/auth/options")
  return { signups: data?.signups ?? "closed", loading: !data && !error }
}
