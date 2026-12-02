import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Download, Plus, Upload } from '@/lib/icons'
import { notify, notifyError } from '@/store/notifications'

import { AgentEditor } from './agent-editor'
import { type VoiceStudioApi, voiceStudioApi } from './api'
import { copy } from './copy'
import { blankAgent, downloadText, parseAgentJson, serializeAgent, slugify } from './definition'
import { TestPanel } from './test-panel'
import type { VoiceAgent } from './types'
import type { PlayAudio } from './use-voice-session'

interface Props {
  api?: VoiceStudioApi
  play?: PlayAudio
}

const AGENTS_KEY = ['voice-studio', 'agents'] as const
const META_KEY = ['voice-studio', 'meta'] as const

export function VoiceStudioPage({ api = voiceStudioApi, play }: Props) {
  const queryClient = useQueryClient()
  const agents = useQuery({ queryFn: api.listAgents, queryKey: AGENTS_KEY })
  const meta = useQuery({ queryFn: api.meta, queryKey: META_KEY, staleTime: 60_000 })
  const [draft, setDraft] = useState<null | VoiceAgent>(null)
  const [dirty, setDirty] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)

  const edit = (agent: VoiceAgent) => {
    setDraft(agent)
    setDirty(true)
  }

  const open = (agent: VoiceAgent) => {
    setDraft(agent)
    setDirty(false)
  }

  const refresh = () => queryClient.invalidateQueries({ queryKey: AGENTS_KEY })

  const create = () => {
    const taken = new Set((agents.data ?? []).map(a => a.id))
    const base = slugify(copy.newAgent)
    let id = base
    let n = 1

    while (taken.has(id)) {
      n += 1
      id = `${base}-${n}`
    }

    setDraft(blankAgent(copy.newAgent, id))
    setDirty(true)
  }

  const save = async () => {
    if (!draft) {
      return
    }

    try {
      open(await api.saveAgent(draft))
      await refresh()
      notify({ kind: 'success', message: copy.saved })
    } catch (error) {
      notifyError(error, copy.save)
    }
  }

  const remove = async () => {
    if (!draft) {
      return
    }

    // A draft that was never saved has nothing on the server to delete.
    if (agents.data?.some(a => a.id === draft.id)) {
      await api.deleteAgent(draft.id)
      await refresh()
    }

    setDraft(null)
    setDirty(false)
  }

  const importFile = async (file: File | undefined) => {
    if (!file) {
      return
    }

    const parsed = parseAgentJson(await file.text())

    if (!parsed.ok) {
      notify({ kind: 'error', message: parsed.error, title: copy.importJson })

      return
    }

    try {
      open(await api.importAgent(parsed.agent))
      await refresh()
    } catch (error) {
      notifyError(error, copy.importJson)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 overflow-y-auto p-5" data-testid="voice-studio">
      <header className="flex flex-wrap items-center gap-3">
        <div className="mr-auto">
          <h1 className="text-base font-semibold">{copy.title}</h1>
          <p className="text-xs text-muted-foreground">{copy.subtitle}</p>
        </div>
        <Button onClick={create} size="sm">
          <Plus /> {copy.newAgent}
        </Button>
        <Button onClick={() => fileInput.current?.click()} size="sm" variant="outline">
          <Upload /> {copy.importJson}
        </Button>
        <input
          accept="application/json,.json"
          aria-label={copy.importJson}
          className="hidden"
          data-testid="import-input"
          onChange={e => {
            void importFile(e.target.files?.[0])
            e.target.value = ''
          }}
          ref={fileInput}
          type="file"
        />
      </header>

      <div className="grid min-h-0 gap-6 lg:grid-cols-[14rem_1fr]">
        <nav aria-label={copy.title} className="grid content-start gap-1">
          {agents.data?.length === 0 && !draft && <p className="text-xs text-muted-foreground">{copy.noAgents}</p>}
          {agents.data?.map(agent => (
            <Button className="justify-start" key={agent.id} onClick={() => open(agent)} size="sm" variant="ghost">
              {agent.name}
            </Button>
          ))}
        </nav>

        {draft && (
          <div className="grid items-start gap-8 xl:grid-cols-2">
            <div className="grid gap-4">
              <div className="flex flex-wrap items-center gap-2">
                <Button onClick={() => void save()} size="sm">
                  {copy.save}
                </Button>
                <Button
                  onClick={() => downloadText(`${draft.id}.voice-agent.json`, serializeAgent(draft))}
                  size="sm"
                  variant="outline"
                >
                  <Download /> {copy.exportJson}
                </Button>
                <Button onClick={() => setConfirmDelete(true)} size="sm" variant="ghost">
                  {copy.delete}
                </Button>
                {dirty && <span className="text-xs text-muted-foreground">{copy.unsaved}</span>}
              </div>
              <AgentEditor agent={draft} meta={meta.data ?? null} onChange={edit} />
            </div>
            <TestPanel agent={draft} api={api} key={draft.id} play={play} />
          </div>
        )}
      </div>

      <ConfirmDialog
        confirmLabel={copy.delete}
        description={draft?.name ?? ''}
        destructive
        onClose={() => setConfirmDelete(false)}
        onConfirm={remove}
        open={confirmDelete}
        title={copy.delete}
      />
    </div>
  )
}
