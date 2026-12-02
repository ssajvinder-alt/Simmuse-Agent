import { describe, expect, it } from 'vitest'

import {
  blankAgent,
  DEFAULT_AI_DISCLOSURE,
  DEFAULT_RECORDING_NOTICE,
  newFlowStep,
  parseAgentJson,
  serializeAgent,
  slugify,
  withDisclosureDefaults
} from './definition'
import { VOICE_AGENT_KIND } from './types'

describe('voice agent definitions', () => {
  it('ships with the AI disclosure and recording notice by default', () => {
    const agent = blankAgent()

    expect(agent.disclosure).toEqual({
      ai_disclosure: DEFAULT_AI_DISCLOSURE,
      recording_notice: DEFAULT_RECORDING_NOTICE
    })
  })

  it('never exports a blank disclosure', () => {
    const agent = blankAgent()
    agent.disclosure = { ai_disclosure: '   ', recording_notice: '' }

    expect(withDisclosureDefaults(agent).disclosure.ai_disclosure).toBe(DEFAULT_AI_DISCLOSURE)
    expect(JSON.parse(serializeAgent(agent)).disclosure.recording_notice).toBe(DEFAULT_RECORDING_NOTICE)
  })

  it('round-trips through export and import', () => {
    const agent = { ...blankAgent('Front desk'), persona: 'warm', allowed_tools: ['web_search'] }
    const parsed = parseAgentJson(serializeAgent(agent))

    expect(parsed).toEqual({ agent: expect.objectContaining({ persona: 'warm', id: 'front-desk' }), ok: true })
  })

  it('rejects unreadable or foreign files with a reason', () => {
    expect(parseAgentJson('not json')).toEqual({ error: 'Not valid JSON', ok: false })
    expect(parseAgentJson('[]')).toMatchObject({ ok: false })
    expect(parseAgentJson(JSON.stringify({ kind: 'other', name: 'x' }))).toMatchObject({ ok: false })
    expect(parseAgentJson(JSON.stringify({ kind: VOICE_AGENT_KIND }))).toMatchObject({ ok: false })
  })

  it('fills missing sections of an older or hand-written file', () => {
    const parsed = parseAgentJson(JSON.stringify({ name: 'Sparse' }))

    expect(parsed.ok && parsed.agent.flow).toEqual([])
    expect(parsed.ok && parsed.agent.disclosure.ai_disclosure).toBe(DEFAULT_AI_DISCLOSURE)
  })

  it('makes safe ids and unique flow step ids', () => {
    expect(slugify('  Hello, World!! ')).toBe('hello-world')
    expect(slugify('***')).toBe('voice-agent')
    expect(newFlowStep([{ id: 'step-2', instruction: '', max_turns: 0, name: 'a' }]).id).toBe('step-3')
  })
})
