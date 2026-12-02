import { useState } from 'react'

import { PageLoader } from '@/components/page-loader'
import { Button } from '@/components/ui/button'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { RefreshCw } from '@/lib/icons'

import { getStatus } from './api'
import { Calendar } from './calendar'
import { Comments } from './comments'
import { ConnectPanel, DisconnectButton } from './connect'
import { useYouTubeText } from './i18n'
import { Overview } from './overview'
import { Playlists } from './playlists'
import { ErrorLine, useInvalidate, useYT } from './shared'
import { Videos } from './videos'

type Tab = 'calendar' | 'comments' | 'overview' | 'playlists' | 'videos'

const TABS: readonly Tab[] = ['overview', 'videos', 'playlists', 'comments', 'calendar']

export const YOUTUBE_STUDIO_PATH = '/studio/youtube'

/** The YouTube Studio route page: connect flow until signed in, then the five working tabs. */
export function YouTubeStudioPage() {
  const y = useYouTubeText()
  const invalidate = useInvalidate()
  const [tab, setTab] = useState<Tab>('overview')
  const status = useYT(['status'], getStatus)
  const channel = status.data?.channel
  const refresh = () => void invalidate()

  return (
    <div className="flex h-full flex-col overflow-hidden bg-(--ui-surface-background)">
      <header className="flex shrink-0 flex-wrap items-center gap-2 px-4 py-2">
        <h1 className="text-sm font-semibold text-foreground">{channel?.title || y.title}</h1>
        {status.data?.connected && (
          <SegmentedControl
            onChange={setTab}
            options={TABS.map(id => ({ id, label: y.tabs[id] }))}
            sizing="content"
            value={tab}
          />
        )}
        <div className="ml-auto flex items-center gap-1">
          <Button aria-label={y.refresh} onClick={refresh} size="icon-xs" variant="ghost">
            <RefreshCw className="size-3.5" />
          </Button>
          {status.data?.connected && <DisconnectButton onChanged={refresh} text={y} />}
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-6">
        {status.isPending && <PageLoader label={y.loading} />}
        {status.isError && (
          <ErrorLine error={status.error} onRetry={() => void status.refetch()} retryLabel={y.refresh} />
        )}
        {status.data && (!status.data.connected || !channel) && (
          <ConnectPanel onChanged={refresh} status={status.data} text={y} />
        )}
        {status.data?.connected && channel && (
          <div className="mx-auto max-w-4xl pt-2">
            {tab === 'overview' && <Overview channel={channel} text={y} />}
            {tab === 'videos' && <Videos text={y} />}
            {tab === 'playlists' && <Playlists text={y} />}
            {tab === 'comments' && <Comments text={y} />}
            {tab === 'calendar' && <Calendar text={y} />}
          </div>
        )}
      </div>
    </div>
  )
}
