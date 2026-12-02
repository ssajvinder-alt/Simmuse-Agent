import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { notify, notifyError } from '@/store/notifications'

import { metaApi } from './api'
import { M } from './messages'
import { setupGaps } from './model'
import type { MetaStatus } from './types'
import { useMetaKeys } from './use-meta'

const STEP_COPY = { app: M.connect.stepApp, redirect: M.connect.stepRedirect, connect: M.connect.stepConnect } as const

export function ConnectPanel({ status }: { status: MetaStatus }) {
  const { invalidate } = useMetaKeys()
  const [pasted, setPasted] = useState('')
  const [confirmDisconnect, setConfirmDisconnect] = useState(false)
  const gaps = setupGaps(status)

  const open = useMutation({
    mutationFn: async () => {
      const { url } = await metaApi.oauthUrl()
      await window.hermesDesktop.openExternal(url)
    },
    onError: error => notifyError(error, M.connect.open)
  })

  const finish = useMutation({
    mutationFn: () => metaApi.oauthComplete(pasted.trim()),
    onSuccess: () => {
      setPasted('')
      void invalidate()
    },
    onError: error => notifyError(error, M.connect.finish)
  })

  const refresh = useMutation({
    mutationFn: metaApi.refreshAccounts,
    onSuccess: () => void invalidate(),
    onError: error => notifyError(error, M.connect.refresh)
  })

  const disconnect = useMutation({
    mutationFn: metaApi.disconnect,
    onSuccess: () => {
      setConfirmDisconnect(false)
      notify({ kind: 'info', message: 'Disconnected from Meta' })
      void invalidate()
    },
    onError: error => notifyError(error, M.connect.disconnect)
  })

  return (
    <section className="mx-auto flex w-full max-w-2xl flex-col gap-4 p-4">
      <header>
        <h2 className="text-sm font-semibold text-foreground">{M.connect.title}</h2>
        <p className="mt-1 text-xs text-(--ui-text-tertiary)">{M.connect.intro}</p>
      </header>

      {gaps.length > 0 && (
        <ol className="flex list-decimal flex-col gap-1.5 pl-4 text-xs text-(--ui-text-secondary)">
          {gaps.map(gap => (
            <li key={gap}>{STEP_COPY[gap]}</li>
          ))}
        </ol>
      )}

      {status.app_configured && status.redirect_configured && (
        <div className="flex flex-col gap-2">
          <div>
            <Button onClick={() => open.mutate()} size="sm" variant={status.connected ? 'outline' : 'default'}>
              {M.connect.open}
            </Button>
          </div>
          <label className="flex flex-col gap-1 text-xs text-(--ui-text-secondary)">
            {M.connect.paste}
            <Input onChange={e => setPasted(e.target.value)} placeholder="https://…?code=…&state=…" value={pasted} />
          </label>
          <div>
            <Button disabled={!pasted.trim() || finish.isPending} onClick={() => finish.mutate()} size="sm">
              {M.connect.finish}
            </Button>
          </div>
        </div>
      )}

      {status.connected && (
        <div className="flex flex-col gap-2">
          <h3 className="text-xs font-semibold text-foreground">{M.connect.connected}</h3>
          <ul className="flex flex-col gap-1">
            {status.accounts.map(account => (
              <li
                className="flex items-center justify-between rounded-sm bg-(--ui-bg-quaternary) px-2.5 py-1.5 text-xs"
                key={account.page_id}
              >
                <span className="font-medium text-foreground">{account.page_name}</span>
                <span className="text-(--ui-text-tertiary)">
                  {account.ig_username ? `@${account.ig_username}` : M.connect.noInstagram}
                  {typeof account.published_last_24h === 'number' &&
                    ` · ${account.published_last_24h}/${status.limits.max_publishes_per_day} today`}
                </span>
              </li>
            ))}
          </ul>
          <div className="flex gap-2">
            <Button disabled={refresh.isPending} onClick={() => refresh.mutate()} size="sm" variant="outline">
              {M.connect.refresh}
            </Button>
            {confirmDisconnect ? (
              <Button onClick={() => disconnect.mutate()} size="sm" variant="destructive">
                {M.connect.disconnect}?
              </Button>
            ) : (
              <Button onClick={() => setConfirmDisconnect(true)} size="sm" variant="ghost">
                {M.connect.disconnect}
              </Button>
            )}
          </div>
        </div>
      )}

      <p className="text-xs text-(--ui-text-tertiary)">{M.connect.docs}</p>
    </section>
  )
}
