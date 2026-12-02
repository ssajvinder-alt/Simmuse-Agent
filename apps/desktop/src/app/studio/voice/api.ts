/** REST door to the bundled `voice_studio` plugin (`plugins/voice_studio/dashboard/plugin_api.py`). */
import { pluginRest } from '@/api/plugins'

import type { TurnRequest, TurnResult, VoiceAgent, VoiceMeta } from './types'

const PLUGIN = 'voice_studio'
// A turn runs STT + LLM + TTS back to back; the default 15s is too tight for a cold local model.
const TURN_TIMEOUT_MS = 120_000

export interface VoiceStudioApi {
  deleteAgent: (id: string) => Promise<unknown>
  importAgent: (raw: unknown) => Promise<VoiceAgent>
  listAgents: () => Promise<VoiceAgent[]>
  meta: () => Promise<VoiceMeta>
  saveAgent: (agent: VoiceAgent) => Promise<VoiceAgent>
  turn: (request: TurnRequest) => Promise<TurnResult>
}

export const voiceStudioApi: VoiceStudioApi = {
  deleteAgent: id => pluginRest(PLUGIN, `/agents/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  importAgent: raw => pluginRest(PLUGIN, '/agents/import', { body: raw, method: 'POST' }),
  listAgents: async () => (await pluginRest<{ agents: VoiceAgent[] }>(PLUGIN, '/agents')).agents,
  meta: () => pluginRest(PLUGIN, '/meta'),
  saveAgent: agent => pluginRest(PLUGIN, `/agents/${encodeURIComponent(agent.id)}`, { body: agent, method: 'PUT' }),
  turn: request => pluginRest(PLUGIN, '/turn', { body: request, method: 'POST', timeoutMs: TURN_TIMEOUT_MS })
}
