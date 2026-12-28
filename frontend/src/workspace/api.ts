import { useEffect, useState } from "react"
import { apiUrl } from "../config/api"

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** The server sends either a sentence or a list of field problems. */
function explain(detail: unknown): string {
  if (typeof detail === "string") return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const field = d.loc?.filter((part) => part !== "body" && part !== "spec").join(" ")
        return [field?.replaceAll("_", " "), d.msg?.replace("Value error, ", "")].filter(Boolean).join(": ")
      })
      .join(". ")
  }
  return "Something went wrong on our side. Try again."
}

export async function api<T>(path: string, body?: unknown, method = body === undefined ? "GET" : "POST"): Promise<T> {
  let res: Response
  try {
    res = await fetch(apiUrl(path), {
      method,
      credentials: "include",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError("We couldn't reach the server. Check your connection and try again.", 0)
  }
  const data = await res.json().catch(() => null)
  if (res.status === 401) throw new ApiError("Your session ended. Log in again.", 401)
  if (!res.ok) throw new ApiError(explain(data?.detail), res.status)
  return data as T
}

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong. Try again.")

/** Loads a path once. `key` pages by it, so a new path starts from scratch. */
export function useLoad<T>(path: string): { data: T | null; error: string | null } {
  const [state, setState] = useState<{ path: string; data: T | null; error: string | null }>({ path, data: null, error: null })
  useEffect(() => {
    let current = true
    api<T>(path).then(
      (data) => current && setState({ path, data, error: null }),
      (e) => current && setState({ path, data: null, error: messageOf(e) }),
    )
    return () => {
      current = false
    }
  }, [path])
  return state.path === path ? state : { data: null, error: null }
}
