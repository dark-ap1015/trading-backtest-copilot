import { fireEvent, render, screen } from "@testing-library/react"
import { expect, test, vi } from "vitest"
import TradeReplay from "./TradeReplay"

function renderAndAsk(response: Response) {
  const fetchMock = vi.fn().mockResolvedValue(response)
  vi.stubGlobal("fetch", fetchMock)
  render(<TradeReplay trades={[{ PnL: "10" }]} strategy="ORB" ticker="ES" />)
  fireEvent.click(screen.getByRole("button", { name: "Click for more info" }))
  return fetchMock
}

test("sends the session cookie when asking for commentary", async () => {
  const fetchMock = renderAndAsk(Response.json({ commentary: "Good entry." }))
  expect(await screen.findByText("Good entry.")).toBeInTheDocument()
  expect(fetchMock.mock.calls[0][1]).toMatchObject({ credentials: "include" })
})

test("shows a message when commentary fails", async () => {
  renderAndAsk(new Response("{}", { status: 401 }))
  expect(await screen.findByText(/Could not load commentary/)).toBeInTheDocument()
})
