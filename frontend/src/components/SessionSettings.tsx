import { useEffect, useState, type ReactNode } from "react"
import { TriangleAlert } from "lucide-react"

import type { Settings, SettingsChange } from "@/types"

interface SessionSettingsProps {
  connected: boolean
  silent: boolean
}

const languageNames = new Intl.DisplayNames(["en"], { type: "language" })

function languageLabel(code: string) {
  return code === "auto" ? "Detect automatically" : (languageNames.of(code) ?? code)
}

async function requestSettings(change?: SettingsChange): Promise<Settings> {
  const response = await fetch(
    "/settings",
    change && {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(change),
    },
  )
  const body = await response.json()
  if (!response.ok) throw new Error(body.error ?? "Could not change the setting")
  return body as Settings
}

export function SessionSettings({ connected, silent }: SessionSettingsProps) {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  // Reload on every connect: after a restart the server's devices may differ.
  useEffect(() => {
    if (!connected) return
    let stale = false
    requestSettings()
      .then((loaded) => !stale && setSettings(loaded))
      .catch(() => !stale && setError("Could not load the session settings"))
    return () => {
      stale = true
    }
  }, [connected])

  const change = async (update: SettingsChange) => {
    setSaving(true)
    setError(null)
    try {
      setSettings(await requestSettings(update))
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure))
    } finally {
      setSaving(false)
    }
  }

  const deviceName = settings?.devices.find(({ id }) => id === settings.system)?.name
  const devices = settings?.devices.map(({ id, name }) => (
    <option key={id} value={id}>
      {name}
    </option>
  ))
  const disabled = !connected || saving

  return (
    <>
      {settings && (
        <div className="flex shrink-0 flex-wrap items-center gap-x-6 gap-y-2 border-b px-4 py-2">
          <Dropdown
            label="System audio"
            value={settings.system}
            disabled={disabled}
            onChange={(value) => change({ system: Number(value) })}
          >
            {devices}
          </Dropdown>
          <Dropdown
            label="Mic"
            value={settings.mic ?? ""}
            disabled={disabled}
            onChange={(value) => change({ mic: value === "" ? null : Number(value) })}
          >
            <option value="">Off</option>
            {devices}
          </Dropdown>
          <Dropdown
            label="Language"
            value={settings.language}
            disabled={disabled}
            onChange={(value) => change({ language: value })}
          >
            {settings.languages
              .map((code) => ({ code, label: languageLabel(code) }))
              .sort(
                (a, b) =>
                  Number(b.code === "auto") - Number(a.code === "auto") ||
                  a.label.localeCompare(b.label),
              )
              .map(({ code, label }) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
          </Dropdown>
        </div>
      )}
      {error && <Alert>{error}</Alert>}
      {silent && (
        <Alert>
          No system audio is reaching {deviceName ?? "the capture device"}. Check that
          your Mac&rsquo;s sound output, and the speaker selected in your call app, feed it.
        </Alert>
      )}
    </>
  )
}

interface DropdownProps {
  label: string
  value: string | number
  disabled: boolean
  onChange: (value: string) => void
  children: ReactNode
}

function Dropdown({ label, value, disabled, onChange, children }: DropdownProps) {
  return (
    <label className="flex items-center gap-2 text-xs text-muted-foreground">
      {label}
      <select
        className="max-w-56 rounded-md border bg-background px-2 py-1 text-sm text-foreground disabled:opacity-50"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      >
        {children}
      </select>
    </label>
  )
}

function Alert({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="flex shrink-0 items-center gap-2 border-b bg-primary px-4 py-2 text-sm text-primary-foreground"
    >
      <TriangleAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
      <span>{children}</span>
    </div>
  )
}
