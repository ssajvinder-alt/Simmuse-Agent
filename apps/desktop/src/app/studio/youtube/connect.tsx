import { useEffect, useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Field, FieldHint } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { notify } from '@/store/notifications'

import { disconnect, getLoginStatus, saveClient, startLogin } from './api'
import type { YouTubeText } from './i18n'
import { attempt } from './shared'
import type { YouTubeStatus } from './types'

const POLL_MS = 1500

/** Credentials form + Google sign-in (browser consent, loopback callback handled by the backend). */
export function ConnectPanel({
  onChanged,
  status,
  text: y
}: {
  onChanged: () => void
  status: YouTubeStatus
  text: YouTubeText
}) {
  const [clientId, setClientId] = useState(status.client_id)
  const [secret, setSecret] = useState('')
  const [waiting, setWaiting] = useState<null | string>(null)
  const timer = useRef<ReturnType<typeof setInterval>>(undefined)

  useEffect(() => () => clearInterval(timer.current), [])

  const save = async () => {
    const next = await attempt(() => saveClient(clientId.trim(), secret.trim()), y.connect.failed)

    if (next) {
      setSecret('')
      onChanged()
    }
  }

  const signIn = async () => {
    const login = await attempt(startLogin, y.connect.failed)

    if (!login) {
      return
    }

    setWaiting(login.state)
    void window.hermesDesktop.openExternal(login.auth_url)
    clearInterval(timer.current)
    timer.current = setInterval(async () => {
      const result = await attempt(() => getLoginStatus(login.state), y.connect.failed)

      if (!result || result.status === 'pending') {
        return
      }

      clearInterval(timer.current)
      setWaiting(null)

      if (result.status === 'done') {
        notify({ kind: 'success', message: y.connect.signedIn })
      } else {
        notify({ kind: 'error', message: `${y.connect.failed}: ${result.error}` })
      }

      onChanged()
    }, POLL_MS)
  }

  return (
    <div className="mx-auto grid max-w-lg gap-4 py-8">
      <div>
        <h2 className="text-sm font-semibold">{y.connect.title}</h2>
        <p className="mt-1 text-xs text-muted-foreground">{y.connect.intro}</p>
      </div>
      {status.error && (
        <p className="text-xs text-destructive" role="alert">
          {status.error}
        </p>
      )}
      <Field htmlFor="yt-client-id" label={y.connect.clientId}>
        <Input id="yt-client-id" onChange={e => setClientId(e.target.value)} value={clientId} />
      </Field>
      <Field htmlFor="yt-client-secret" label={y.connect.clientSecret}>
        <Input
          id="yt-client-secret"
          onChange={e => setSecret(e.target.value)}
          placeholder={status.configured ? '••••••••' : ''}
          type="password"
          value={secret}
        />
        <FieldHint>{y.connect.enablePlugin}</FieldHint>
      </Field>
      <div className="flex items-center gap-2">
        <Button disabled={!clientId.trim() || !secret.trim()} onClick={() => void save()} variant="secondary">
          {y.connect.saveClient}
        </Button>
        <Button disabled={!status.configured || waiting !== null} onClick={() => void signIn()}>
          {waiting ? y.connect.waiting : y.connect.signIn}
        </Button>
      </div>
    </div>
  )
}

export function DisconnectButton({ onChanged, text: y }: { onChanged: () => void; text: YouTubeText }) {
  const [open, setOpen] = useState(false)

  return (
    <>
      <Button onClick={() => setOpen(true)} size="xs" variant="ghost">
        {y.connect.disconnect}
      </Button>
      <ConfirmDialog
        confirmLabel={y.connect.disconnect}
        description={y.connect.disconnectConfirm}
        onConfirm={async () => {
          await disconnect()
          onChanged()
        }}
        destructive
        onClose={() => setOpen(false)}
        open={open}
        title={y.connect.disconnect}
      />
    </>
  )
}
