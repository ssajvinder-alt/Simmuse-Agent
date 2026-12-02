import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { PageLoader } from '@/components/page-loader'
import { Button } from '@/components/ui/button'
import { ErrorState } from '@/components/ui/error-state'
import { cn } from '@/lib/utils'

import { getOverview, keys } from './api'
import { CampaignsTab } from './campaigns-tab'
import { ContactsTab } from './contacts-tab'
import { InboxTab } from './inbox-tab'
import { OverviewTab } from './overview-tab'
import { Notice } from './shared'
import { S } from './strings'
import { TemplatesTab } from './templates-tab'

const TABS = ['overview', 'contacts', 'templates', 'campaigns', 'inbox'] as const

type TabId = (typeof TABS)[number]

export function WhatsAppStudioPage() {
  const [tab, setTab] = useState<TabId>('overview')
  const overview = useQuery({ queryFn: getOverview, queryKey: keys.overview, refetchInterval: 15_000 })

  if (overview.isPending) {
    return <PageLoader label={S.loading} />
  }

  if (overview.isError) {
    return (
      <ErrorState description={S.loadFailedHint} title={S.loadFailed}>
        <Button onClick={() => void overview.refetch()} size="sm" variant="outline">
          {S.retry}
        </Button>
      </ErrorState>
    )
  }

  const data = overview.data

  return (
    <div className="mx-auto flex h-full w-full max-w-5xl flex-col gap-3 overflow-y-auto px-5 py-4">
      <header>
        <h1 className="text-sm font-semibold text-foreground">{S.title}</h1>
        <p className="text-xs text-muted-foreground">{S.subtitle}</p>
      </header>
      {!data.configured ? (
        <Notice tone="warn">
          <strong>{S.notConfiguredTitle}.</strong> {S.notConfiguredBody}
        </Notice>
      ) : null}
      <nav aria-label={S.title} className="flex gap-1" role="tablist">
        {TABS.map(id => (
          <button
            aria-selected={tab === id}
            className={cn(
              'rounded px-2.5 py-1 text-xs text-muted-foreground hover:bg-(--chrome-action-hover) hover:text-foreground',
              tab === id && 'bg-(--chrome-action-hover) font-medium text-foreground'
            )}
            key={id}
            onClick={() => setTab(id)}
            role="tab"
            type="button"
          >
            {S.tabs[id]}
            {id === 'inbox' && data.unread_replies ? ` (${data.unread_replies})` : ''}
          </button>
        ))}
      </nav>
      <section role="tabpanel">
        {tab === 'overview' ? <OverviewTab overview={data} /> : null}
        {tab === 'contacts' ? <ContactsTab /> : null}
        {tab === 'templates' ? <TemplatesTab /> : null}
        {tab === 'campaigns' ? <CampaignsTab /> : null}
        {tab === 'inbox' ? <InboxTab /> : null}
      </section>
    </div>
  )
}
