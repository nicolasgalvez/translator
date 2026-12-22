import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { SessionSettings } from "@/components/SessionSettings"

const settings = {
  devices: [
    { id: 0, name: "BlackHole 2ch" },
    { id: 2, name: "Shure MV5" },
  ],
  system: 0,
  mic: null,
  language: "es",
  languages: ["auto", "en", "es"],
  system_silent: false,
}

const reply = (body: unknown, ok = true) => ({ ok, json: async () => body })

describe("SessionSettings", () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal("fetch", fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("shows the current devices and language", async () => {
    fetchMock.mockResolvedValue(reply(settings))
    render(<SessionSettings connected silent={false} />)

    expect(await screen.findByLabelText("System audio")).toHaveDisplayValue("BlackHole 2ch")
    expect(screen.getByLabelText("Mic")).toHaveDisplayValue("Off")
    expect(screen.getByLabelText("Language")).toHaveDisplayValue("Spanish")
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })

  it("sends only the changed setting", async () => {
    fetchMock.mockResolvedValueOnce(reply(settings))
    render(<SessionSettings connected silent={false} />)
    const mic = await screen.findByLabelText("Mic")

    fetchMock.mockResolvedValueOnce(reply({ ...settings, mic: 2 }))
    fireEvent.change(mic, { target: { value: "2" } })
    await waitFor(() => expect(mic).toHaveDisplayValue("Shure MV5"))
    expect(JSON.parse(fetchMock.mock.lastCall![1].body)).toEqual({ mic: 2 })

    fetchMock.mockResolvedValueOnce(reply(settings))
    fireEvent.change(mic, { target: { value: "" } })
    await waitFor(() => expect(mic).toHaveDisplayValue("Off"))
    expect(JSON.parse(fetchMock.mock.lastCall![1].body)).toEqual({ mic: null })
  })

  it("keeps the previous selection and says why when a change fails", async () => {
    fetchMock.mockResolvedValueOnce(reply(settings))
    render(<SessionSettings connected silent={false} />)
    const system = await screen.findByLabelText("System audio")

    fetchMock.mockResolvedValueOnce(reply({ error: "Could not open Shure MV5" }, false))
    fireEvent.change(system, { target: { value: "2" } })
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not open Shure MV5")
    expect(system).toHaveDisplayValue("BlackHole 2ch")
  })

  it("warns while no system audio is coming in", async () => {
    fetchMock.mockResolvedValue(reply(settings))
    const { rerender } = render(<SessionSettings connected silent />)
    await screen.findByLabelText("System audio")
    expect(screen.getByRole("alert")).toHaveTextContent(
      "No system audio is reaching BlackHole 2ch",
    )

    rerender(<SessionSettings connected silent={false} />)
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })
})
