import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

import { PanelPill } from '../../overlays/panel'

import type { Tone } from './model'

export function Pill({ children, tone }: { children: ReactNode; tone: Tone }) {
  return <PanelPill tone={tone}>{children}</PanelPill>
}

export function Stat({ hint, label, value }: { hint?: string; label: string; value: ReactNode }) {
  return (
    <div className="min-w-24">
      <div className="text-lg font-semibold tabular-nums text-foreground">{value}</div>
      <div className="text-[0.7rem] text-muted-foreground">{label}</div>
      {hint ? <div className="text-[0.62rem] text-muted-foreground/70">{hint}</div> : null}
    </div>
  )
}

export function Notice({ children, tone = 'muted' }: { children: ReactNode; tone?: 'bad' | 'muted' | 'warn' }) {
  return (
    <p
      className={cn(
        'rounded px-2.5 py-1.5 text-xs',
        tone === 'bad' && 'bg-destructive/10 text-destructive',
        tone === 'warn' && 'bg-amber-500/10 text-amber-700 dark:text-amber-300',
        tone === 'muted' && 'bg-foreground/5 text-muted-foreground'
      )}
    >
      {children}
    </p>
  )
}

export function formatDate(epochSeconds: null | number | undefined): string {
  return epochSeconds ? new Date(epochSeconds * 1000).toLocaleDateString() : ''
}

export function formatDateTime(epochSeconds: null | number | undefined): string {
  return epochSeconds ? new Date(epochSeconds * 1000).toLocaleString() : ''
}
