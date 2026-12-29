import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, expect, test, vi } from "vitest"
import { brand } from "./config/brand"

/** Answers each request by path. Anything not listed gets a 401. */
function stubServer(replies: Record<string, () => Response>) {
  const fetchMock = vi.fn(async (url: string) => {
    const path = new URL(url).pathname
    return replies[path]?.() ?? Response.json({ detail: "Not authenticated" }, { status: 401 })
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

async function openPage(path: string) {
  window.history.replaceState(null, "", path)
  vi.resetModules() // the router reads the address when the module loads
  const { default: App } = await import("./App")
  render(<App />)
}

const signedIn = { "/auth/me": () => Response.json({ id: 1, email: "a@example.com" }) }

beforeEach(() => vi.stubGlobal("scrollTo", vi.fn()))
afterEach(cleanup)

const signups = (mode: string) => ({ "/auth/options": () => Response.json({ signups: mode }) })

test("the landing page labels made-up data and offers sign up", async () => {
  stubServer(signups("waitlist"))
  await openPage("/")
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/survives the prop firm rules/)
  expect(screen.getAllByText("Sample data")).toHaveLength(2)
  expect(screen.getByText("Illustration")).toBeInTheDocument()
  expect(await screen.findByRole("link", { name: "Join the waitlist" })).toHaveAttribute("href", "/signup")
})

test("the app sends signed-out visitors to log in", async () => {
  stubServer({})
  await openPage("/app")
  expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument()
})

test("the app explains when the server is unreachable", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")))
  await openPage("/app")
  expect(await screen.findByRole("heading", { name: /can't reach the server/ })).toBeInTheDocument()
})

test("signing up opens the builder with an example", async () => {
  let loggedIn = false
  const fetchMock = stubServer({
    ...signups("open"),
    "/auth/me": () => (loggedIn ? signedIn["/auth/me"]() : Response.json({ detail: "Not authenticated" }, { status: 401 })),
    "/auth/signup": () => ((loggedIn = true), signedIn["/auth/me"]()),
    "/setup": () => Response.json({ presets: [], markets: [], synthetic_prices: true, runs_left_today: 5 }),
  })
  await openPage("/signup")
  expect(await screen.findByRole("checkbox", { name: /product updates/ })).not.toBeChecked()

  fireEvent.change(screen.getByLabelText("Email"), { target: { value: " a@example.com " } })
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "long-enough-1" } })
  fireEvent.click(screen.getByRole("button", { name: "Create account" }))

  expect(await screen.findByLabelText("Strategy", {}, { timeout: 4000 })).toHaveDisplayValue(/opening range/)
  const [, request] = fetchMock.mock.calls.find(([url]) => url.endsWith("/auth/signup")) as unknown as [string, RequestInit]
  expect(JSON.parse(String(request.body))).toEqual({
    email: "a@example.com",
    password: "long-enough-1",
    marketing_opt_in: false,
  })
})

test("a short password is explained without calling the server", async () => {
  const fetchMock = stubServer(signups("open"))
  await openPage("/signup")
  fireEvent.change(await screen.findByLabelText("Email"), { target: { value: "a@example.com" } })
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "short" } })
  fireEvent.click(screen.getByRole("button", { name: "Create account" }))

  expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(/at least 10 characters/)
  expect(screen.getByLabelText("Password")).toHaveFocus()
  expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/auth/signup"))).toBe(false)
})

test("a failed login shows the server's message", async () => {
  stubServer({ "/auth/login": () => Response.json({ detail: "That didn't match." }, { status: 401 }) })
  await openPage("/login")
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@example.com" } })
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "x" } })
  fireEvent.click(screen.getByRole("button", { name: "Log in" }))
  expect(await screen.findByText("That didn't match.")).toBeInTheDocument()
})

test("logging out returns to the landing page", async () => {
  stubServer({ ...signedIn, "/auth/logout": () => Response.json({}) })
  await openPage("/app")
  fireEvent.click(await screen.findByRole("button", { name: "Log out" }))
  expect(await screen.findByRole("heading", { level: 1, name: /survives/ })).toBeInTheDocument()
})

test("a failed log out does not pretend to work", async () => {
  stubServer({ ...signedIn, "/auth/logout": () => new Response(null, { status: 500 }) })
  await openPage("/app")
  fireEvent.click(await screen.findByRole("button", { name: "Log out" }))
  expect(await screen.findByText(/still logged in/)).toBeInTheDocument()
})

test("legal pages are marked as drafts", async () => {
  stubServer({})
  for (const path of ["/terms", "/privacy", "/risk"]) {
    await openPage(path)
    expect(screen.getByText("Draft - needs legal review")).toBeInTheDocument()
    expect(document.title).toContain(brand.name)
    cleanup()
  }
})

test("the privacy page explains the waitlist email use and how to ask for removal", async () => {
  stubServer(signups("waitlist"))
  await openPage("/privacy")
  expect(await screen.findByText(/to decide who gets access from the waitlist/)).toBeInTheDocument()
  const links = screen.getAllByRole("link", { name: brand.supportEmail! })
  expect(links[0]).toHaveAttribute("href", "mailto:aarenpanbusiness@gmail.com")
  expect(screen.getByText(/ask us to remove it/)).toBeInTheDocument()
})

test("with sign-ups closed the landing page leads to the demo and offers no sign up", async () => {
  stubServer(signups("closed"))
  await openPage("/")
  const demoLinks = await screen.findAllByRole("link", { name: "See the demo" })
  expect(demoLinks).toHaveLength(3)
  demoLinks.forEach((link) => expect(link).toHaveAttribute("href", "/demo"))
  expect(document.querySelector('a[href="/signup"]')).toBeNull()
  expect(document.body).not.toHaveTextContent(/waitlist|not live/i)
})

test.each(["/login", "/privacy", "/signup"])("with sign-ups closed %s has no sign up or waitlist wording", async (path) => {
  stubServer(signups("closed"))
  await openPage(path)
  await screen.findAllByRole("link", { name: path === "/privacy" ? brand.supportEmail! : /demo|Log in/ })
  expect(document.querySelector('a[href="/signup"]')).toBeNull()
  expect(document.body).not.toHaveTextContent(/waitlist|Create account/i)
})

test("the demo shows labelled synthetic results without logging in or calling for results", async () => {
  const fetchMock = stubServer({})
  await openPage("/demo")
  await screen.findByRole("heading", { level: 1, name: /made-up prices/ }, { timeout: 4000 })
  expect(screen.getByText(/random synthetic data\. These are not market results/)).toBeInTheDocument()
  expect(screen.getByText(/Synthetic prices: random sample data/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole("button", { name: "Prior day breakout" }))
  expect(screen.getByRole("heading", { name: "MNQ prior day breakout" })).toBeInTheDocument()
  const asked = fetchMock.mock.calls.map(([url]) => new URL(url).pathname)
  expect(asked.filter((path) => path !== "/auth/me")).toEqual([])
})
