import { render, screen } from "@testing-library/react"
import { expect, test, vi } from "vitest"
import App from "./App"

function stubFetch(status: number) {
  const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status }))
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

test("shows the login form when signed out", async () => {
  const fetchMock = stubFetch(401)
  render(<App />)
  expect(await screen.findByRole("heading", { name: "Log In" })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/auth/me", { credentials: "include" })
})

test("shows the strategy form when signed in", async () => {
  stubFetch(200)
  render(<App />)
  expect(await screen.findByRole("button", { name: /Run Backtest/ })).toBeInTheDocument()
})
