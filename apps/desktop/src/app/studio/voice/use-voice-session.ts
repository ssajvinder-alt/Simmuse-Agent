import { useCallback, useRef, useState } from 'react'

import type { VoiceStudioApi } from './api'
import type { LoggedTurn, VoiceAgent } from './types'

export type PlayAudio = (b64: string, mime: string) => Promise<void>

export const playDataAudio: PlayAudio = async (b64, mime) => {
  await new Audio(`data:${mime};base64,${b64}`).play()
}

export async function blobToBase64(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await blob.arrayBuffer())
  let binary = ''

  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  }

  return btoa(binary)
}

export type TurnInput = { audio: Blob } | { text: string }

interface Options {
  agent: VoiceAgent
  api: Pick<VoiceStudioApi, 'turn'>
  onError: (error: unknown) => void
  play?: PlayAudio
}

/** One in-app test call. Nothing is sent before consent; history lives only in this hook (never persisted). */
export function useVoiceSession({ agent, api, onError, play = playDataAudio }: Options) {
  const [consented, setConsented] = useState(false)
  const [turns, setTurns] = useState<LoggedTurn[]>([])
  const [busy, setBusy] = useState(false)
  const [stepIndex, setStepIndex] = useState(0)
  const turnsInStep = useRef(0)
  const generation = useRef(0)

  const reset = useCallback(() => {
    generation.current += 1
    turnsInStep.current = 0
    setTurns([])
    setStepIndex(0)
    setBusy(false)
  }, [])

  const goToStep = useCallback((index: number) => {
    turnsInStep.current = 0
    setStepIndex(index)
  }, [])

  const send = useCallback(
    async (input: TurnInput) => {
      if (!consented || busy) {
        return
      }

      const ticket = generation.current
      setBusy(true)

      try {
        const history = turns.flatMap(turn => [
          { content: turn.user_text, role: 'user' as const },
          { content: turn.assistant_text, role: 'assistant' as const }
        ])

        const base = {
          consent: true,
          definition: agent,
          history,
          step_index: stepIndex,
          turns_in_step: turnsInStep.current
        }

        const result = await api.turn(
          'text' in input
            ? { ...base, text: input.text }
            : { ...base, audio_b64: await blobToBase64(input.audio), audio_mime: input.audio.type || 'audio/webm' }
        )

        if (ticket !== generation.current) {
          return
        }

        const { opening: _opening, ...turn } = result
        setTurns(prev => [...prev, { ...turn, index: prev.length + 1 }])
        turnsInStep.current = result.next_step_index === stepIndex ? turnsInStep.current + 1 : 0

        if (result.next_step_index !== null) {
          setStepIndex(result.next_step_index)
        }

        if (result.audio_b64 && result.audio_mime) {
          await play(result.audio_b64, result.audio_mime).catch(onError)
        }
      } catch (error) {
        if (ticket === generation.current) {
          onError(error)
        }
      } finally {
        if (ticket === generation.current) {
          setBusy(false)
        }
      }
    },
    [agent, api, busy, consented, onError, play, stepIndex, turns]
  )

  return { busy, consented, goToStep, reset, send, setConsented, stepIndex, turns }
}
