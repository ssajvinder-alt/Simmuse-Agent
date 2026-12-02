import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mic = vi.hoisted(() => ({ start: vi.fn(), stop: vi.fn() }))

// Stateful stand-in for the real MediaRecorder hook: start() flips `recording`, stop() resolves a take.
vi.mock('@/app/chat/composer/hooks/use-mic-recorder', async () => {
  const { useState } = await import('react')

  return {
    useMicRecorder: () => {
      const [recording, setRecording] = useState(false)

      return {
        handle: {
          cancel: vi.fn(),
          start: async () => {
            mic.start()
            setRecording(true)
          },
          stop: async () => {
            mic.stop()
            setRecording(false)

            return { audio: new Blob(['voice'], { type: 'audio/webm' }), durationMs: 500, heardSpeech: true }
          }
        },
        level: 0,
        recording
      }
    }
  }
})

const notifications = vi.hoisted(() => ({ notify: vi.fn(), notifyError: vi.fn() }))

vi.mock('@/store/notifications', () => notifications)

import type { VoiceStudioApi } from './api'
import { blankAgent } from './definition'
import type { TurnResult, VoiceAgent, VoiceMeta } from './types'

import { VoiceStudioPage } from './index'

const meta: VoiceMeta = {
  defaults: { llm: 'hermes', stt: 'hermes', tts: 'hermes' },
  disclosure: { ai_disclosure: 'x', recording_notice: 'y' },
  providers: {
    llm: [{ available: true, name: 'mock' }],
    stt: [{ available: true, name: 'mock' }],
    tts: [{ available: false, name: 'hermes-local' }]
  },
  schema_version: 1,
  telephony: ['mock']
}

const turnResult = (over: Partial<TurnResult> = {}): TurnResult => ({
  assistant_text: 'Hi there',
  audio_b64: 'AAAA',
  audio_mime: 'audio/wav',
  errors: [],
  fallbacks: [],
  latency_ms: { llm: 120, stt: 80, total: 260, tts: 60 },
  next_step_index: null,
  opening: [],
  providers: { llm: 'mock', stt: 'mock', tts: 'mock' },
  step_index: null,
  user_text: 'hello',
  ...over
})

function makeApi(agent: VoiceAgent): VoiceStudioApi {
  return {
    deleteAgent: vi.fn(async () => ({})),
    importAgent: vi.fn(async raw => raw as VoiceAgent),
    listAgents: vi.fn(async () => [agent]),
    meta: vi.fn(async () => meta),
    saveAgent: vi.fn(async a => a),
    turn: vi.fn(async () => turnResult())
  }
}

function mount(api: VoiceStudioApi, play = vi.fn(async () => undefined)) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  render(
    <QueryClientProvider client={client}>
      <VoiceStudioPage api={api} play={play} />
    </QueryClientProvider>
  )

  return play
}

async function openAgent(name: string) {
  fireEvent.click(await screen.findByRole('button', { name }))
}

describe('VoiceStudioPage', () => {
  let agent: VoiceAgent

  beforeEach(() => {
    agent = {
      ...blankAgent('Front desk'),
      flow: [
        { id: 'a', instruction: 'greet', max_turns: 1, name: 'Greet' },
        { id: 'b', instruction: 'close', max_turns: 0, name: 'Close' }
      ]
    }
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('shows the recording notice and AI disclosure and blocks input until consent', async () => {
    const api = makeApi(agent)
    mount(api)
    await openAgent('Front desk')

    expect(screen.getByTestId('opening-notices').textContent).toContain('may be recorded')
    expect(screen.getByTestId('opening-notices').textContent).toContain('AI voice assistant')
    const input = screen.getByLabelText('Or type a message and press Enter') as HTMLInputElement
    expect(input.disabled).toBe(true)
    expect((screen.getByRole('button', { name: /Hold to talk/ }) as HTMLButtonElement).disabled).toBe(true)
    expect(api.turn).not.toHaveBeenCalled()
  })

  it('runs a typed turn after consent, then shows transcript, per-stage latency and plays the reply', async () => {
    const api = makeApi(agent)
    const play = mount(api)
    await openAgent('Front desk')

    fireEvent.click(screen.getByLabelText(/I understand this test may be recorded/))
    const input = screen.getByLabelText('Or type a message and press Enter')
    fireEvent.change(input, { target: { value: 'hello' } })
    fireEvent.keyDown(input, { key: 'Enter' })

    await waitFor(() => expect(screen.getByTestId('transcript').textContent).toContain('Hi there'))
    expect(api.turn).toHaveBeenCalledWith(
      expect.objectContaining({
        consent: true,
        definition: expect.objectContaining({ id: agent.id }),
        text: 'hello',
        step_index: 0
      })
    )
    expect(screen.getByTestId('turn-latency').textContent).toMatch(
      /STT mock 80 ms.*LLM mock 120 ms.*TTS mock 60 ms.*total 260 ms/
    )
    expect(screen.getByTestId('average-latency').textContent).toContain('total 260 ms')
    expect(play).toHaveBeenCalledWith('AAAA', 'audio/wav')
  })

  it('sends microphone audio base64-encoded and carries history into the next turn', async () => {
    const api = makeApi(agent)
    mount(api)
    await openAgent('Front desk')
    fireEvent.click(screen.getByLabelText(/I understand this test may be recorded/))

    fireEvent.click(screen.getByRole('button', { name: /Hold to talk/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Stop and send/ }))

    await waitFor(() => expect(api.turn).toHaveBeenCalled())
    expect(mic.start).toHaveBeenCalledTimes(1)
    expect(api.turn).toHaveBeenCalledWith(
      expect.objectContaining({ audio_b64: btoa('voice'), audio_mime: 'audio/webm', history: [] })
    )
  })

  it('advances the visible call step from the server answer', async () => {
    const api = makeApi(agent)

    ;(api.turn as ReturnType<typeof vi.fn>).mockResolvedValueOnce(turnResult({ next_step_index: 1, step_index: 0 }))
    mount(api)
    await openAgent('Front desk')
    fireEvent.click(screen.getByLabelText(/I understand this test may be recorded/))
    expect(screen.getByText(/Step 1\/2: Greet/)).toBeTruthy()

    const input = screen.getByLabelText('Or type a message and press Enter')
    fireEvent.change(input, { target: { value: 'hi' } })
    fireEvent.keyDown(input, { key: 'Enter' })

    await waitFor(() => expect(screen.getByText(/Step 2\/2: Close/)).toBeTruthy())
  })

  it('surfaces a provider fallback without hiding the turn', async () => {
    const api = makeApi(agent)

    ;(api.turn as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      turnResult({
        fallbacks: [{ error: 'RuntimeError: cloud down', provider: 'hermes', stage: 'stt' }],
        providers: { llm: 'mock', stt: 'hermes-local', tts: 'mock' }
      })
    )
    mount(api)
    await openAgent('Front desk')
    fireEvent.click(screen.getByLabelText(/I understand this test may be recorded/))
    const input = screen.getByLabelText('Or type a message and press Enter')
    fireEvent.change(input, { target: { value: 'hi' } })
    fireEvent.keyDown(input, { key: 'Enter' })

    await waitFor(() =>
      expect(screen.getByText(/hermes failed \(RuntimeError: cloud down\); fell back to hermes-local/)).toBeTruthy()
    )
  })

  it('reports a failed turn instead of throwing', async () => {
    const api = makeApi(agent)

    ;(api.turn as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error('502'))
    mount(api)
    await openAgent('Front desk')
    fireEvent.click(screen.getByLabelText(/I understand this test may be recorded/))
    const input = screen.getByLabelText('Or type a message and press Enter')
    fireEvent.change(input, { target: { value: 'hi' } })
    fireEvent.keyDown(input, { key: 'Enter' })

    await waitFor(() => expect(notifications.notifyError).toHaveBeenCalled())
    expect(screen.getByTestId('transcript').textContent).toContain('No turns yet')
  })

  it('imports a valid JSON file through the backend and rejects a bad one locally', async () => {
    const api = makeApi(agent)
    mount(api)
    const input = await screen.findByTestId('import-input')

    fireEvent.change(input, { target: { files: [new File(['nope'], 'a.json', { type: 'application/json' })] } })
    await waitFor(() => expect(notifications.notify).toHaveBeenCalledWith(expect.objectContaining({ kind: 'error' })))
    expect(api.importAgent).not.toHaveBeenCalled()

    fireEvent.change(input, {
      target: { files: [new File([JSON.stringify({ name: 'Imported' })], 'b.json', { type: 'application/json' })] }
    })
    await waitFor(() => expect(api.importAgent).toHaveBeenCalledWith(expect.objectContaining({ name: 'Imported' })))
  })
})
