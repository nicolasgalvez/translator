import { act, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import App from "@/App"
import { applyTranscriptFilters, clearFrontendPlugins } from "@/plugins/registry"
import "@/plugins/highlightKeyword"

class MockWebSocket {
  static instances: MockWebSocket[] = []
  onopen: (() => void) | null = null
  onclose: (() => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null

  constructor(public url: string) {
    MockWebSocket.instances.push(this)
  }

  close() {}
}

describe("App", () => {
  beforeEach(() => {
    MockWebSocket.instances = []
    vi.stubGlobal("WebSocket", MockWebSocket)
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("renders the resizable transcript and plugin panes", () => {
    render(<App />)

    expect(screen.getByText("Live Transcript")).toBeInTheDocument()
    expect(screen.getByText("Plugin Output")).toBeInTheDocument()
    expect(screen.getByText("Waiting for audio...")).toBeInTheDocument()
  })

  it("follows the server's silence status and drops it on disconnect", () => {
    render(<App />)
    const ws = MockWebSocket.instances[0]
    const status = (system_silent: boolean) =>
      act(() => {
        ws.onmessage?.({
          data: JSON.stringify({ type: "status", system_silent }),
        } as MessageEvent)
      })

    act(() => ws.onopen?.())
    status(true)
    expect(screen.getByText(/No system audio/)).toBeInTheDocument()
    status(false)
    expect(screen.queryByText(/No system audio/)).not.toBeInTheDocument()
    status(true)
    act(() => ws.onclose?.())
    expect(screen.queryByText(/No system audio/)).not.toBeInTheDocument()
  })
})

describe("highlight plugin", () => {
  afterEach(() => {
    clearFrontendPlugins()
  })

  it("adds highlighted html before transcript rendering", async () => {
    const event = applyTranscriptFilters({
      id: "1",
      text: "This is important.",
      time: "12:00:00",
    })

    expect(event.render?.html).toContain("<mark>important</mark>")
  })
})
