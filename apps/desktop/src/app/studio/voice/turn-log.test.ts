import { describe, expect, it } from 'vitest'

import { averageLatency, formatMs, serializeTranscript } from './turn-log'
import type { LoggedTurn } from './types'

const turn = (index: number, stt: number, llm: number, tts: number): LoggedTurn => ({
  assistant_text: `a${index}`,
  audio_b64: 'AAAA',
  audio_mime: 'audio/wav',
  errors: [],
  fallbacks: [],
  index,
  latency_ms: { llm, stt, total: stt + llm + tts, tts },
  next_step_index: null,
  providers: { llm: 'mock', stt: 'mock', tts: 'mock' },
  step_index: null,
  user_text: `u${index}`
})

describe('turn log', () => {
  it('averages only turns that ran the stage (typed turns have no STT)', () => {
    const avg = averageLatency([turn(1, 0, 100, 50), turn(2, 300, 200, 50)])

    expect(avg).toEqual({ llm: 150, stt: 300, total: 350, tts: 50 })
  })

  it('formats milliseconds and seconds', () => {
    expect(formatMs(850)).toBe('850 ms')
    expect(formatMs(1500)).toBe('1.5 s')
  })

  it('exports the transcript without audio', () => {
    const json = serializeTranscript('Ada', [turn(1, 10, 20, 30)])

    expect(JSON.parse(json).turns[0]).toMatchObject({ user_text: 'u1', latency_ms: { total: 60 } })
    expect(json).not.toContain('AAAA')
  })
})
