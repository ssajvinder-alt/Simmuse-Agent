import type { LatencyMs, LoggedTurn, Stage } from './types'

const STAGES: readonly Stage[] = ['stt', 'llm', 'tts']

export function stageLatencies(latency: LatencyMs): { ms: number; stage: Stage }[] {
  return STAGES.map(stage => ({ ms: latency[stage], stage }))
}

/** Mean per-stage latency over turns that actually ran the stage (an STT of 0 ms means typed input). */
export function averageLatency(turns: readonly LoggedTurn[]): LatencyMs {
  const mean = (pick: (t: LoggedTurn) => number) => {
    const values = turns.map(pick).filter(ms => ms > 0)

    return values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length) : 0
  }

  return {
    llm: mean(t => t.latency_ms.llm),
    stt: mean(t => t.latency_ms.stt),
    total: mean(t => t.latency_ms.total),
    tts: mean(t => t.latency_ms.tts)
  }
}

export function formatMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`
}

/** Transcript export: text and timings only, never audio. */
export function serializeTranscript(agentName: string, turns: readonly LoggedTurn[]): string {
  return `${JSON.stringify(
    {
      agent: agentName,
      turns: turns.map(({ assistant_text, errors, fallbacks, index, latency_ms, providers, user_text }) => ({
        assistant_text,
        errors,
        fallbacks,
        index,
        latency_ms,
        providers,
        user_text
      }))
    },
    null,
    2
  )}\n`
}
