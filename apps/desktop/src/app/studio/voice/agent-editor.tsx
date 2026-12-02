import { Button } from '@/components/ui/button'
import { controlVariants } from '@/components/ui/control'
import { Field } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Plus, Trash2 } from '@/lib/icons'

import { copy } from './copy'
import { newFlowStep } from './definition'
import type { FlowStep, KnowledgeSnippet, Stage, VoiceAgent, VoiceMeta } from './types'

const STAGES: readonly Stage[] = ['stt', 'llm', 'tts']

interface Props {
  agent: VoiceAgent
  meta: null | VoiceMeta
  onChange: (agent: VoiceAgent) => void
}

function Section({ children, title }: { children: React.ReactNode; title: string }) {
  return (
    <section className="grid gap-3">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{title}</h3>
      {children}
    </section>
  )
}

export function AgentEditor({ agent, meta, onChange }: Props) {
  const patch = (next: Partial<VoiceAgent>) => onChange({ ...agent, ...next })

  const setKnowledge = (index: number, next: Partial<KnowledgeSnippet>) =>
    patch({ knowledge: agent.knowledge.map((k, i) => (i === index ? { ...k, ...next } : k)) })

  const setStep = (index: number, next: Partial<FlowStep>) =>
    patch({ flow: agent.flow.map((s, i) => (i === index ? { ...s, ...next } : s)) })

  return (
    <div className="grid gap-6">
      <Section title={copy.fields.name}>
        <Input aria-label={copy.fields.name} onChange={e => patch({ name: e.target.value })} value={agent.name} />
        <Field htmlFor="vs-persona" label={copy.fields.persona}>
          <Textarea id="vs-persona" onChange={e => patch({ persona: e.target.value })} value={agent.persona} />
        </Field>
        <Field htmlFor="vs-prompt" label={copy.fields.systemPrompt}>
          <Textarea
            className="min-h-32"
            id="vs-prompt"
            onChange={e => patch({ system_prompt: e.target.value })}
            value={agent.system_prompt}
          />
        </Field>
      </Section>

      <Section title={copy.fields.voice}>
        <div className="grid items-start gap-4 sm:grid-cols-3">
          <Field htmlFor="vs-lang" label={copy.fields.language}>
            <Input id="vs-lang" onChange={e => patch({ language: e.target.value })} value={agent.language} />
          </Field>
          <Field htmlFor="vs-voice" label={copy.fields.voice}>
            <Input
              id="vs-voice"
              onChange={e => patch({ voice: { ...agent.voice, id: e.target.value } })}
              value={agent.voice.id}
            />
          </Field>
          <Field htmlFor="vs-speed" label={copy.fields.speed}>
            <Input
              id="vs-speed"
              max={4}
              min={0.25}
              onChange={e => patch({ voice: { ...agent.voice, speed: Number(e.target.value) || 1 } })}
              step={0.05}
              type="number"
              value={agent.voice.speed}
            />
          </Field>
        </div>
      </Section>

      <Section title={copy.providers.heading}>
        <p className="text-xs text-muted-foreground">{copy.providers.hint}</p>
        <div className="grid gap-4 sm:grid-cols-3">
          {STAGES.map(stage => (
            <Field htmlFor={`vs-provider-${stage}`} key={stage} label={copy.providers[stage]}>
              <select
                className={controlVariants({})}
                id={`vs-provider-${stage}`}
                onChange={e => patch({ providers: { ...agent.providers, [stage]: e.target.value } })}
                value={agent.providers[stage]}
              >
                <option value="">
                  {copy.providers.useDefault}
                  {meta ? ` (${meta.defaults[stage]})` : ''}
                </option>
                {meta?.providers[stage].map(row => (
                  <option key={row.name} value={row.name}>
                    {row.name}
                    {row.available ? '' : ` (${copy.providers.unavailable})`}
                  </option>
                ))}
              </select>
            </Field>
          ))}
        </div>
      </Section>

      <Section title={copy.fields.knowledge}>
        {agent.knowledge.map((snippet, i) => (
          <div className="grid gap-2 rounded bg-foreground/5 p-3" key={i}>
            <Input
              aria-label={copy.fields.knowledgeTitle}
              onChange={e => setKnowledge(i, { title: e.target.value })}
              placeholder={copy.fields.knowledgeTitle}
              value={snippet.title}
            />
            <Textarea
              aria-label={copy.fields.knowledgeText}
              onChange={e => setKnowledge(i, { text: e.target.value })}
              placeholder={copy.fields.knowledgeText}
              value={snippet.text}
            />
            <Button
              onClick={() => patch({ knowledge: agent.knowledge.filter((_, j) => j !== i) })}
              size="sm"
              variant="ghost"
            >
              <Trash2 /> {copy.fields.removeItem}
            </Button>
          </div>
        ))}
        <Button
          onClick={() => patch({ knowledge: [...agent.knowledge, { text: '', title: '' }] })}
          size="sm"
          variant="outline"
        >
          <Plus /> {copy.fields.addSnippet}
        </Button>
      </Section>

      <Section title={copy.fields.tools}>
        <Textarea
          aria-label={copy.fields.tools}
          onChange={e =>
            patch({
              allowed_tools: e.target.value
                .split('\n')
                .map(s => s.trim())
                .filter(Boolean)
            })
          }
          value={agent.allowed_tools.join('\n')}
        />
      </Section>

      <Section title={copy.fields.flow}>
        {agent.flow.map((step, i) => (
          <div className="grid gap-2 rounded bg-foreground/5 p-3" key={step.id}>
            <div className="grid items-start gap-2 sm:grid-cols-[1fr_12rem]">
              <Input
                aria-label={copy.fields.stepName}
                onChange={e => setStep(i, { name: e.target.value })}
                placeholder={copy.fields.stepName}
                value={step.name}
              />
              <Input
                aria-label={copy.fields.stepMaxTurns}
                max={100}
                min={0}
                onChange={e =>
                  setStep(i, { max_turns: Math.max(0, Math.min(100, Math.trunc(Number(e.target.value) || 0))) })
                }
                title={copy.fields.stepMaxTurns}
                type="number"
                value={step.max_turns}
              />
            </div>
            <Textarea
              aria-label={copy.fields.stepInstruction}
              onChange={e => setStep(i, { instruction: e.target.value })}
              placeholder={copy.fields.stepInstruction}
              value={step.instruction}
            />
            <Button onClick={() => patch({ flow: agent.flow.filter((_, j) => j !== i) })} size="sm" variant="ghost">
              <Trash2 /> {copy.fields.removeItem}
            </Button>
          </div>
        ))}
        <Button onClick={() => patch({ flow: [...agent.flow, newFlowStep(agent.flow)] })} size="sm" variant="outline">
          <Plus /> {copy.fields.addStep}
        </Button>
      </Section>

      <Section title={copy.fields.recordingNotice}>
        <Textarea
          aria-label={copy.fields.recordingNotice}
          onChange={e => patch({ disclosure: { ...agent.disclosure, recording_notice: e.target.value } })}
          value={agent.disclosure.recording_notice}
        />
        <Field htmlFor="vs-ai" label={copy.fields.aiDisclosure}>
          <Textarea
            id="vs-ai"
            onChange={e => patch({ disclosure: { ...agent.disclosure, ai_disclosure: e.target.value } })}
            value={agent.disclosure.ai_disclosure}
          />
        </Field>
        <p className="text-xs text-muted-foreground">{copy.fields.disclosureHint}</p>
      </Section>
    </div>
  )
}
