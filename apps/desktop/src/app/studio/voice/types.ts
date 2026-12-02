export const VOICE_AGENT_KIND = 'saju-rai.voice-agent'
export const VOICE_AGENT_SCHEMA_VERSION = 1

export type Stage = 'llm' | 'stt' | 'tts'

export interface KnowledgeSnippet {
  text: string
  title: string
}

export interface FlowStep {
  id: string
  instruction: string
  /** 0 = advance manually. */
  max_turns: number
  name: string
}

export interface VoiceAgent {
  allowed_tools: string[]
  created_at?: number
  disclosure: { ai_disclosure: string; recording_notice: string }
  flow: FlowStep[]
  id: string
  kind: typeof VOICE_AGENT_KIND
  knowledge: KnowledgeSnippet[]
  language: string
  name: string
  persona: string
  providers: Record<Stage, string>
  schema_version: number
  system_prompt: string
  updated_at?: number
  voice: { id: string; speed: number }
}

export interface ProviderRow {
  available: boolean
  name: string
}

export interface VoiceMeta {
  defaults: Record<Stage, string>
  disclosure: { ai_disclosure: string; recording_notice: string }
  providers: Record<Stage, ProviderRow[]>
  schema_version: number
  telephony: string[]
}

export interface LatencyMs {
  llm: number
  stt: number
  total: number
  tts: number
}

export interface TurnResult {
  assistant_text: string
  audio_b64: null | string
  audio_mime: null | string
  errors: string[]
  fallbacks: { error: string; provider: string; stage: Stage }[]
  latency_ms: LatencyMs
  next_step_index: null | number
  opening: string[]
  providers: Record<Stage, string>
  step_index: null | number
  user_text: string
}

/** A turn as shown in the transcript: the server result plus the client-side turn number. */
export interface LoggedTurn extends Omit<TurnResult, 'opening'> {
  index: number
}

export interface TurnRequest {
  audio_b64?: string
  audio_mime?: string
  consent: boolean
  definition: VoiceAgent
  history: { content: string; role: 'assistant' | 'user' }[]
  step_index: number
  text?: string
  turns_in_step: number
}
