import { useState } from 'react'

import { useMicRecorder } from '@/app/chat/composer/hooks/use-mic-recorder'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { useI18n } from '@/i18n'
import { Download, Mic, Square } from '@/lib/icons'
import { notifyError } from '@/store/notifications'

import type { VoiceStudioApi } from './api'
import { copy } from './copy'
import { downloadText, withDisclosureDefaults } from './definition'
import { averageLatency, formatMs, serializeTranscript, stageLatencies } from './turn-log'
import type { VoiceAgent } from './types'
import { type PlayAudio, useVoiceSession } from './use-voice-session'

interface Props {
  agent: VoiceAgent
  api: Pick<VoiceStudioApi, 'turn'>
  play?: PlayAudio
}

export function TestPanel({ agent, api, play }: Props) {
  const { t } = useI18n()
  const { handle, recording } = useMicRecorder(t.notifications.voice)
  const [text, setText] = useState('')
  const onError = (error: unknown) => notifyError(error, copy.test.replyFailed)
  const session = useVoiceSession({ agent, api, onError, play })
  const { busy, consented, stepIndex, turns } = session
  const canInteract = consented && !busy
  const average = averageLatency(turns)
  const step = agent.flow[stepIndex]
  const { disclosure } = withDisclosureDefaults(agent)

  const toggleRecording = async () => {
    try {
      if (recording) {
        const take = await handle.stop()

        if (take?.audio.size) {
          await session.send({ audio: take.audio })
        }
      } else {
        await handle.start({ onError: error => notifyError(error, t.notifications.voice.recordingFailed) })
      }
    } catch (error) {
      notifyError(error, t.notifications.voice.recordingFailed)
    }
  }

  const submitText = async () => {
    const value = text.trim()

    if (value) {
      setText('')
      await session.send({ text: value })
    }
  }

  return (
    <div className="grid gap-4">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{copy.test.heading}</h3>
      <p className="text-xs text-muted-foreground">{copy.test.unsavedHint}</p>

      <div className="grid gap-1 rounded bg-foreground/5 p-3 text-xs" data-testid="opening-notices">
        <p>{disclosure.recording_notice}</p>
        <p className="font-medium">{disclosure.ai_disclosure}</p>
      </div>

      <label className="flex items-start gap-2 text-xs">
        <Checkbox
          aria-label={copy.test.consentCheckbox}
          checked={consented}
          onCheckedChange={value => session.setConsented(value === true)}
        />
        <span>{copy.test.consentCheckbox}</span>
      </label>

      {step && (
        <div className="flex items-center gap-2 text-xs">
          <span>
            {copy.test.step} {stepIndex + 1}/{agent.flow.length}: {step.name}
          </span>
          {stepIndex < agent.flow.length - 1 && (
            <Button onClick={() => session.goToStep(stepIndex + 1)} size="sm" variant="ghost">
              {copy.test.nextStep}
            </Button>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button
          disabled={!consented || (busy && !recording)}
          onClick={toggleRecording}
          variant={recording ? 'destructive' : 'default'}
        >
          {recording ? <Square /> : <Mic />} {recording ? copy.test.stop : copy.test.record}
        </Button>
        <Input
          aria-label={copy.test.textPlaceholder}
          className="min-w-48 flex-1"
          disabled={!canInteract}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && void submitText()}
          placeholder={copy.test.textPlaceholder}
          value={text}
        />
        <Button disabled={!canInteract || !text.trim()} onClick={() => void submitText()} variant="outline">
          {copy.test.send}
        </Button>
      </div>
      {!consented && <p className="text-xs text-muted-foreground">{copy.test.consentNeeded}</p>}
      {busy && <p className="text-xs text-muted-foreground">{copy.test.working}</p>}

      <ol className="grid gap-3" data-testid="transcript">
        {turns.length === 0 && <li className="text-xs text-muted-foreground">{copy.test.noTurns}</li>}
        {turns.map(turn => (
          <li className="grid gap-1 rounded bg-foreground/5 p-3 text-sm" key={turn.index}>
            <p>
              <strong>{copy.test.you}:</strong> {turn.user_text}
            </p>
            <p>
              <strong>{copy.test.agent}:</strong> {turn.assistant_text}
            </p>
            <p className="flex flex-wrap gap-2 text-[0.7rem] text-muted-foreground" data-testid="turn-latency">
              {stageLatencies(turn.latency_ms).map(({ ms, stage }) => (
                <span key={stage}>
                  {stage.toUpperCase()} {turn.providers[stage]} {formatMs(ms)}
                </span>
              ))}
              <span className="font-medium">total {formatMs(turn.latency_ms.total)}</span>
            </p>
            {turn.fallbacks.map((f, i) => (
              <p className="text-[0.7rem] text-amber-600" key={i}>
                {f.stage.toUpperCase()}: {f.provider} failed ({f.error}); {copy.test.fallback} {turn.providers[f.stage]}
              </p>
            ))}
            {turn.errors.map((e, i) => (
              <p className="text-[0.7rem] text-destructive" key={i}>
                {e}
              </p>
            ))}
          </li>
        ))}
      </ol>

      {turns.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span data-testid="average-latency">
            {copy.test.latencyHeading}: STT {formatMs(average.stt)} / LLM {formatMs(average.llm)} / TTS{' '}
            {formatMs(average.tts)} / total {formatMs(average.total)}
          </span>
          <Button
            onClick={() => downloadText(`${agent.id}-transcript.json`, serializeTranscript(agent.name, turns))}
            size="sm"
            variant="outline"
          >
            <Download /> {copy.test.exportTranscript}
          </Button>
          <Button onClick={session.reset} size="sm" variant="ghost">
            {copy.test.reset}
          </Button>
        </div>
      )}
    </div>
  )
}
