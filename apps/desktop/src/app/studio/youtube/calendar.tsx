import { useState } from 'react'

import { PageLoader } from '@/components/page-loader'
import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/empty-state'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'

import { addCalendarEntry, deleteCalendarEntry, getCalendar, updateCalendarEntry } from './api'
import type { YouTubeText } from './i18n'
import { attempt, ErrorLine, SectionTitle, useInvalidate, useYT } from './shared'
import type { CalendarStatus } from './types'

const STATUSES: readonly CalendarStatus[] = ['idea', 'scripted', 'scheduled', 'published', 'skipped']

export function Calendar({ text: y }: { text: YouTubeText }) {
  const invalidate = useInvalidate()
  const [date, setDate] = useState('')
  const [title, setTitle] = useState('')
  const entries = useYT(['calendar'], getCalendar)

  return (
    <div className="grid gap-3">
      <SectionTitle>{y.tabs.calendar}</SectionTitle>
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={async e => {
          e.preventDefault()

          if (await attempt(() => addCalendarEntry({ date, title: title.trim() }), y.calendar.add)) {
            setTitle('')
            void invalidate('calendar')
          }
        }}
      >
        <Input
          aria-label={y.calendar.date}
          className="w-40"
          onChange={e => setDate(e.target.value)}
          type="date"
          value={date}
        />
        <Input
          aria-label={y.calendar.titleLabel}
          className="min-w-48 flex-1"
          onChange={e => setTitle(e.target.value)}
          placeholder={y.calendar.titleLabel}
          value={title}
        />
        <Button disabled={!date || !title.trim()} size="sm" type="submit">
          {y.calendar.add}
        </Button>
      </form>

      {entries.isPending && <PageLoader className="h-24" />}
      {entries.isError && (
        <ErrorLine error={entries.error} onRetry={() => void entries.refetch()} retryLabel={y.refresh} />
      )}
      {entries.data && entries.data.entries.length === 0 && <EmptyState title={y.calendar.empty} />}

      <ul>
        {entries.data?.entries.map(entry => (
          <li className="flex items-center gap-2 rounded px-2 py-1.5 hover:bg-(--chrome-action-hover)" key={entry.id}>
            <span className="w-24 shrink-0 font-mono text-[0.7rem] text-(--ui-text-tertiary)">
              {entry.date.slice(0, 10)}
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-medium">{entry.title}</div>
              {entry.description && (
                <div className="truncate text-[0.65rem] text-muted-foreground">{entry.description}</div>
              )}
            </div>
            <Select
              onValueChange={async status => {
                await attempt(
                  () => updateCalendarEntry(entry.id, { status: status as CalendarStatus }),
                  y.calendar.status[entry.status]
                )
                void invalidate('calendar')
              }}
              value={entry.status}
            >
              <SelectTrigger className="w-28">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {STATUSES.map(s => (
                  <SelectItem key={s} value={s}>
                    {y.calendar.status[s]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button
              onClick={async () => {
                await attempt(() => deleteCalendarEntry(entry.id), y.delete)
                void invalidate('calendar')
              }}
              size="xs"
              variant="ghost"
            >
              {y.delete}
            </Button>
          </li>
        ))}
      </ul>
    </div>
  )
}
