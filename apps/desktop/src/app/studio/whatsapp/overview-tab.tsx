import { percent } from './model'
import { Notice, Stat } from './shared'
import { S } from './strings'
import type { Overview } from './types'

const O = S.overview

export function OverviewTab({ overview }: { overview: Overview }) {
  const { contacts, limits, messages } = overview

  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap gap-6">
        <Stat label={O.contacts} value={contacts.total} />
        <Stat label={O.optedIn} value={contacts.opted_in} />
        <Stat label={O.noConsent} value={contacts.none} />
        <Stat label={O.optedOut} value={contacts.opted_out} />
      </div>
      <div className="flex flex-wrap gap-6">
        <Stat label={O.sent} value={messages.sent} />
        <Stat hint={percent(overview.delivery_rate)} label={O.delivered} value={messages.delivered} />
        <Stat hint={percent(overview.read_rate)} label={O.read} value={messages.read} />
        <Stat hint={percent(overview.reply_rate)} label={O.replied} value={messages.replied} />
        <Stat label={O.failed} value={messages.failed} />
        <Stat label={O.unread} value={overview.unread_replies} />
        <Stat label={O.active} value={overview.active_campaigns} />
      </div>
      <Notice>{O.limits(limits.daily_cap, limits.rate_limit_per_second, limits.min_hours_between_marketing)}</Notice>
      <Notice>{O.rules}</Notice>
    </div>
  )
}
