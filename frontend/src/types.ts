import type { ReactNode } from "react"

export interface TranscriptEvent {
  id: string
  text: string
  time: string
  metadata?: Record<string, unknown>
  render?: Record<string, unknown>
}

export interface TranscriptMessage {
  type: "transcript"
  event: TranscriptEvent
}

export interface StatusMessage {
  type: "status"
  system_silent: boolean
}

export interface Settings {
  devices: { id: number; name: string }[]
  system: number
  mic: number | null
  language: string
  languages: string[]
  system_silent: boolean
}

export type SettingsChange = Partial<Pick<Settings, "system" | "mic" | "language">>

export type TranscriptFilter = (event: TranscriptEvent) => TranscriptEvent
export type MainPaneRenderer = (events: TranscriptEvent[]) => ReactNode
