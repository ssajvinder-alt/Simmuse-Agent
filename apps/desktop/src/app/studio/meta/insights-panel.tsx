import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { SegmentedControl } from '@/components/ui/segmented-control'

import { metaApi } from './api'
import { M } from './messages'
import type { MetaPlatform } from './types'
import { useMetaKeys } from './use-meta'

const DAYS = ['7', '14', '30'] as const

export function InsightsPanel() {
  const { key } = useMetaKeys()
  const [platform, setPlatform] = useState<MetaPlatform>('instagram')
  const [days, setDays] = useState<(typeof DAYS)[number]>('7')

  const insights = useQuery({
    queryFn: () => metaApi.insights(platform, Number(days)),
    queryKey: key('insights', platform, days),
    // Insights rarely change within minutes and every call spends rate-limit budget.
    staleTime: 5 * 60_000,
    retry: false
  })

  return (
    <section className="flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center gap-3 text-xs text-(--ui-text-secondary)">
        <SegmentedControl
          onChange={setPlatform}
          options={[
            { id: 'instagram', label: 'Instagram' },
            { id: 'facebook', label: 'Facebook' }
          ]}
          value={platform}
        />
        {M.insights.days}
        <SegmentedControl
          onChange={setDays}
          options={DAYS.map(d => ({ id: d, label: `${d} d` }))}
          sizing="content"
          value={days}
        />
      </div>
      {insights.isError && <p className="text-xs text-destructive">{(insights.error as Error).message}</p>}
      {insights.data && (
        <dl className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-2">
          {Object.entries(insights.data.metrics).map(([name, value]) => (
            <div className="rounded-sm bg-(--ui-bg-quaternary) p-3" key={name}>
              <dt className="text-xs text-(--ui-text-tertiary)">{name.replaceAll('_', ' ')}</dt>
              <dd className="text-lg font-semibold tabular-nums text-foreground">{value ?? '-'}</dd>
            </div>
          ))}
          {Object.keys(insights.data.unavailable).map(name => (
            <div
              className="rounded-sm bg-(--ui-bg-quaternary) p-3 opacity-60"
              key={name}
              title={insights.data.unavailable[name]}
            >
              <dt className="text-xs text-(--ui-text-tertiary)">{name.replaceAll('_', ' ')}</dt>
              <dd className="text-xs text-(--ui-text-tertiary)">{M.insights.unavailable}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  )
}
