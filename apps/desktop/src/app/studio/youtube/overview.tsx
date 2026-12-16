import { useMemo, useState } from 'react'

import { PageLoader } from '@/components/page-loader'
import { SegmentedControl } from '@/components/ui/segmented-control'

import { getAnalytics } from './api'
import { formatCount, lastDays, sumColumns } from './format'
import { fill, type YouTubeText } from './i18n'
import { ErrorLine, SectionTitle, Stat, useYT } from './shared'
import type { YouTubeChannel } from './types'

const RANGES = ['7', '28', '90'] as const

export function Overview({ channel, text: y }: { channel: YouTubeChannel; text: YouTubeText }) {
  const [days, setDays] = useState<(typeof RANGES)[number]>('28')
  const range = useMemo(() => lastDays(Number(days)), [days])

  const totals = useYT(['analytics', 'totals', days], () =>
    getAnalytics({
      end_date: range.end,
      metrics: 'views,estimatedMinutesWatched,subscribersGained,subscribersLost,likes,comments',
      start_date: range.start
    })
  )

  const top = useYT(['analytics', 'top', days], () =>
    getAnalytics({
      dimensions: 'video',
      end_date: range.end,
      max_results: 8,
      metrics: 'views,likes',
      sort: '-views',
      start_date: range.start
    })
  )

  const sums = totals.data ? sumColumns(totals.data) : {}
  const hasData = (totals.data?.records.length ?? 0) > 0
  const subs = channel.stats.subscribers_hidden ? y.overview.hidden : formatCount(channel.stats.subscribers)

  return (
    <div className="grid gap-5">
      <div className="grid grid-cols-3 gap-2">
        <Stat label={y.overview.subscribers} value={subs} />
        <Stat label={y.overview.views} value={formatCount(channel.stats.views)} />
        <Stat label={y.overview.videos} value={formatCount(channel.stats.videos)} />
      </div>

      <section>
        <SectionTitle
          actions={
            <SegmentedControl
              onChange={setDays}
              options={RANGES.map(id => ({ id, label: fill(y.overview.range, id) }))}
              sizing="content"
              value={days}
            />
          }
        >
          {fill(y.overview.range, days)}
        </SectionTitle>
        {totals.isPending && <PageLoader className="h-24" />}
        {totals.isError && (
          <ErrorLine error={totals.error} onRetry={() => void totals.refetch()} retryLabel={y.refresh} />
        )}
        {totals.data && !hasData && <p className="py-3 text-xs text-muted-foreground">{y.overview.noAnalytics}</p>}
        {hasData && (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Stat label={y.overview.viewsInRange} value={formatCount(sums.views ?? 0)} />
            <Stat label={y.overview.watchMinutes} value={formatCount(sums.estimatedMinutesWatched ?? 0)} />
            <Stat label={y.overview.gained} value={formatCount(sums.subscribersGained ?? 0)} />
            <Stat label={y.overview.lost} value={formatCount(sums.subscribersLost ?? 0)} />
            <Stat label={y.overview.likes} value={formatCount(sums.likes ?? 0)} />
            <Stat label={y.overview.comments} value={formatCount(sums.comments ?? 0)} />
          </div>
        )}
      </section>

      {top.data && top.data.records.length > 0 && (
        <section>
          <SectionTitle>{y.overview.topVideos}</SectionTitle>
          <ol className="grid gap-1 text-xs">
            {top.data.records.map(r => (
              <li
                className="flex items-center gap-2 rounded px-2 py-1 hover:bg-(--chrome-action-hover)"
                key={String(r.video)}
              >
                <span className="min-w-0 flex-1 truncate font-mono text-(--ui-text-secondary)">{String(r.video)}</span>
                <span className="tabular-nums">{formatCount(Number(r.views))}</span>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  )
}
