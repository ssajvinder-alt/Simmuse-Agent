/** Pure helpers for voice agent definitions: defaults, slugs, JSON export/import. */
import { type FlowStep, VOICE_AGENT_KIND, VOICE_AGENT_SCHEMA_VERSION, type VoiceAgent } from './types'

export const DEFAULT_AI_DISCLOSURE = 'You are speaking with an AI voice assistant, not a human.'

export const DEFAULT_RECORDING_NOTICE =
  'This conversation may be recorded and transcribed. By continuing you consent to this.'

export function slugify(name: string): string {
  const slug = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 64)
    .replace(/-+$/, '')

  return slug || 'voice-agent'
}

export function blankAgent(name = 'New voice agent', id = slugify(name)): VoiceAgent {
  return {
    allowed_tools: [],
    disclosure: { ai_disclosure: DEFAULT_AI_DISCLOSURE, recording_notice: DEFAULT_RECORDING_NOTICE },
    flow: [],
    id,
    kind: VOICE_AGENT_KIND,
    knowledge: [],
    language: 'en',
    name,
    persona: '',
    providers: { llm: '', stt: '', tts: '' },
    schema_version: VOICE_AGENT_SCHEMA_VERSION,
    system_prompt: '',
    voice: { id: '', speed: 1 }
  }
}

export function newFlowStep(existing: readonly FlowStep[]): FlowStep {
  let n = existing.length + 1

  while (existing.some(step => step.id === `step-${n}`)) {
    n += 1
  }

  return { id: `step-${n}`, instruction: '', max_turns: 0, name: `Step ${n}` }
}

/** Blank disclosure fields fall back to the defaults, mirroring the backend: it can be reworded, never removed. */
export function withDisclosureDefaults(agent: VoiceAgent): VoiceAgent {
  return {
    ...agent,
    disclosure: {
      ai_disclosure: agent.disclosure.ai_disclosure.trim() || DEFAULT_AI_DISCLOSURE,
      recording_notice: agent.disclosure.recording_notice.trim() || DEFAULT_RECORDING_NOTICE
    }
  }
}

export function serializeAgent(agent: VoiceAgent): string {
  return `${JSON.stringify(withDisclosureDefaults(agent), null, 2)}\n`
}

export type ParseResult = { agent: VoiceAgent; ok: true } | { error: string; ok: false }

/** Parse an exported definition. Shape is re-validated server-side on import; this only rejects what cannot be shown. */
export function parseAgentJson(text: string): ParseResult {
  let raw: unknown

  try {
    raw = JSON.parse(text)
  } catch {
    return { error: 'Not valid JSON', ok: false }
  }

  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return { error: 'Expected a JSON object', ok: false }
  }

  const obj = raw as Partial<VoiceAgent>

  if (obj.kind !== undefined && obj.kind !== VOICE_AGENT_KIND) {
    return { error: `Unsupported file kind "${String(obj.kind)}"`, ok: false }
  }

  if (typeof obj.name !== 'string' || !obj.name.trim()) {
    return { error: 'The definition has no name', ok: false }
  }

  return { agent: { ...blankAgent(obj.name), ...obj, kind: VOICE_AGENT_KIND } as VoiceAgent, ok: true }
}

export function downloadText(filename: string, text: string, mime = 'application/json'): void {
  const url = URL.createObjectURL(new Blob([text], { type: mime }))
  const link = document.createElement('a')

  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
