const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "")

/** Full URL for a backend path such as "/auth/me". Set VITE_API_URL to change the server. */
export function apiUrl(path: string): string {
  return `${API_URL}${path}`
}
