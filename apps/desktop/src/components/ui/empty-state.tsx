import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

// Canonical centered empty state (title + description, optionally a glyph and
// one action). The default for "no results / nothing here yet" page bodies. For
// richer master-detail lists that want an icon + action, use PanelEmpty
// (overlays/panel); the file-tree's inline uppercase error state is its own
// deliberately-distinct treatment. Entrance is opacity/transform only
// (`motion-pop`), so it costs no layout and collapses under reduced motion.
export function EmptyState({
  title,
  description,
  icon,
  action,
  className
}: {
  title: string
  description?: string
  /** A glyph rendered in a soft tile above the title. */
  icon?: ReactNode
  /** One primary next step (a `Button`), below the copy. */
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('grid min-h-48 place-items-center px-4 text-center', className)}>
      <div className="motion-pop flex max-w-sm flex-col items-center">
        {icon && (
          <div
            aria-hidden
            className="mb-3 grid size-10 place-items-center rounded-xl bg-(--ui-control-hover-background) text-(--ui-text-secondary) shadow-(--elev-1)"
          >
            {icon}
          </div>
        )}
        <div className="text-sm font-medium">{title}</div>
        {description && <div className="mt-1 text-xs text-pretty text-muted-foreground">{description}</div>}
        {action && <div className="mt-4">{action}</div>}
      </div>
    </div>
  )
}
