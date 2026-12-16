import { useStore } from '@nanostores/react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { getApiRequestConnection } from '@/api/client'
import { Button } from '@/components/ui/button'
import { notifyError } from '@/store/notifications'
import { $activeGatewayProfile } from '@/store/profile'

import { YOUTUBE_KEY } from './api'
import { parseError } from './format'

/** Cache scope: one gateway connection and profile own one channel connection, so keys carry both. */
export function useScope(): readonly [string, string] {
  const profile = useStore($activeGatewayProfile)

  return [getApiRequestConnection() ?? 'local', profile] as const
}

/** `useQuery` under the plugin's scoped key root. */
export function useYT<T>(key: readonly unknown[], queryFn: () => Promise<T>, opts: { refetchInterval?: number } = {}) {
  const scope = useScope()

  return useQuery({ queryFn, queryKey: [...YOUTUBE_KEY, ...scope, ...key], ...opts })
}

export function useInvalidate() {
  const qc = useQueryClient()
  const scope = useScope()

  return (...key: unknown[]) => qc.invalidateQueries({ queryKey: [...YOUTUBE_KEY, ...scope, ...key] })
}

/** Run a mutation-like action; a failure becomes a toast carrying the router's own message. */
export async function attempt<T>(action: () => Promise<T>, fallback: string): Promise<null | T> {
  try {
    return await action()
  } catch (error) {
    notifyError(error, parseError(error).message || fallback)

    return null
  }
}

export function SectionTitle({ children, actions }: { actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mb-2 flex items-center gap-2">
      <h2 className="text-xs font-semibold text-foreground">{children}</h2>
      <div className="ml-auto flex items-center gap-1">{actions}</div>
    </div>
  )
}

export function ErrorLine({
  error,
  onRetry,
  retryLabel
}: {
  error: unknown
  onRetry?: () => void
  retryLabel: string
}) {
  return (
    <div className="flex items-center gap-2 py-3 text-xs text-destructive" role="alert">
      <span className="min-w-0 flex-1">{parseError(error).message}</span>
      {onRetry && (
        <Button onClick={onRetry} size="xs" variant="outline">
          {retryLabel}
        </Button>
      )}
    </div>
  )
}

export function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded bg-(--ui-bg-quaternary) px-3 py-2">
      <div className="text-[0.65rem] text-(--ui-text-tertiary)">{label}</div>
      <div className="text-lg font-semibold tabular-nums text-foreground">{value}</div>
    </div>
  )
}

export function Pill({ children, tone = 'muted' }: { children: ReactNode; tone?: 'ok' | 'muted' | 'warn' }) {
  const color = tone === 'ok' ? 'text-emerald-500' : tone === 'warn' ? 'text-amber-500' : 'text-(--ui-text-tertiary)'

  return (
    <span className={`rounded-full bg-(--ui-bg-quaternary) px-1.5 py-px text-[0.625rem] ${color}`}>{children}</span>
  )
}
