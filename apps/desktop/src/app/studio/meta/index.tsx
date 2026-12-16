import { useEffect, useState } from 'react'

import { Loader } from '@/components/ui/loader'
import { SegmentedControl } from '@/components/ui/segmented-control'

import { metaApi } from './api'
import { CalendarPanel } from './calendar-panel'
import { ConnectPanel } from './connect-panel'
import { InboxPanel } from './inbox-panel'
import { InsightsPanel } from './insights-panel'
import { MediaPanel } from './media-panel'
import { M } from './messages'
import { formatCooldown } from './model'
import { useMetaKeys, useStatusQuery } from './use-meta'

type Tab = 'account' | 'calendar' | 'inbox' | 'insights' | 'media'

const TABS = (Object.keys(M.tabs) as Tab[]).map(id => ({ id, label: M.tabs[id] }))
const RUN_DUE_EVERY_MS = 60_000

const PANELS: Record<Exclude<Tab, 'account'>, () => React.JSX.Element> = {
  calendar: CalendarPanel,
  inbox: InboxPanel,
  insights: InsightsPanel,
  media: MediaPanel
}

/**
 * While the page is open, publish approved posts whose time has come. Only posts a person (or the
 * human-created schedule) already cleared are eligible server-side, and the server stops at the
 * first Meta rate limit; this loop never approves or sends anything itself.
 */
function useDuePublisher(enabled: boolean) {
  const { invalidate } = useMetaKeys()

  useEffect(() => {
    if (!enabled) {
      return
    }

    const timer = setInterval(() => {
      void metaApi
        .runDue()
        .then(() => invalidate())
        .catch(() => undefined)
    }, RUN_DUE_EVERY_MS)

    return () => clearInterval(timer)
  }, [enabled, invalidate])
}

export function MetaStudioPage() {
  const status = useStatusQuery()
  const [tab, setTab] = useState<Tab>('calendar')
  const connected = Boolean(status.data?.connected)
  useDuePublisher(connected)

  const pending = status.data?.pending
  const waiting = (pending?.posts ?? 0) + (pending?.replies ?? 0)
  const Panel = tab === 'account' ? null : PANELS[tab]

  return (
    <div className="flex h-full flex-col overflow-hidden bg-(--ui-surface-background)">
      <header className="flex shrink-0 flex-wrap items-center gap-3 px-4 py-2">
        <h1 className="text-sm font-semibold text-foreground">{M.title}</h1>
        <span className="text-xs text-(--ui-text-tertiary)">{M.subtitle}</span>
        {connected && <SegmentedControl onChange={setTab} options={TABS} sizing="content" value={tab} />}
      </header>

      {connected && status.data && status.data.cooldown_seconds > 0 && (
        <p
          className="mx-4 rounded-sm bg-amber-500/15 px-3 py-1.5 text-xs text-amber-700 dark:text-amber-300"
          role="status"
        >
          {M.cooldown(formatCooldown(status.data.cooldown_seconds))}
        </p>
      )}
      {connected && waiting > 0 && (
        <p className="mx-4 mt-2 rounded-sm bg-(--ui-bg-quaternary) px-3 py-1.5 text-xs text-foreground" role="status">
          {M.approvalBanner(pending?.posts ?? 0, pending?.replies ?? 0)}
        </p>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto">
        {status.isLoading ? (
          <div className="grid h-full place-items-center">
            <Loader type="lemniscate-bloom" />
          </div>
        ) : status.isError ? (
          <p className="p-4 text-xs text-destructive">{(status.error as Error).message}</p>
        ) : !connected || tab === 'account' || !Panel ? (
          status.data && <ConnectPanel status={status.data} />
        ) : (
          <Panel />
        )}
      </div>
    </div>
  )
}
