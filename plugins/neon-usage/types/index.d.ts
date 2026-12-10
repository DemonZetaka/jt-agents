// What the HUD draws. Kept in $.state so a redraw happens whenever it changes.
export type Usage = {
  /** Context window fill, 0-100. Absent before the first reply. */
  context?: number
  /** Plan limit windows. Empty off a subscription or before the first reply. */
  limits: { kind: string; percentUsed: number; resetsAt?: string }[]
  /** Estimated session cost in US dollars. */
  cost?: number
  /** When this reading was taken (ms), for the reset countdowns. */
  now: number
}

// The open request from a crew member, if any.
export type Request = {
  agentId: string
  /** Counts presses, so a slow reply to an old press is thrown away. */
  seq: number
  /** thinking: drafting; ask: awaiting your answer; change: typing a change; error: no draft. */
  phase: 'thinking' | 'ask' | 'change' | 'error'
  /** The proposed task, or the reason there is none. */
  task: string
  /** Tasks already offered, so "Different task" does not repeat one. */
  past: string[]
}

declare module 'claude-code' {
  interface PluginState {
    'neon-usage': { usage: Usage | null; request: Request | null }
  }
}
