import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { SidebarProvider } from '@/components/ui/sidebar'
import { $sidebarStudioOpen } from '@/store/studio'

import { STUDIO_PAGES } from '../../studio/pages'

import { SidebarStudioSection } from './studio-section'

const mount = (props: Partial<Parameters<typeof SidebarStudioSection>[0]> = {}) => {
  const onNavigate = vi.fn()

  render(
    <SidebarProvider>
      <SidebarStudioSection currentView="chat" onNavigate={onNavigate} pathname="/" {...props} />
    </SidebarProvider>
  )

  return onNavigate
}

beforeEach(() => $sidebarStudioOpen.set(true))
afterEach(cleanup)

it('lists every Studio entry under a Studio header', () => {
  mount()

  expect(screen.getByRole('button', { name: /Studio/ })).toBeTruthy()

  for (const label of ['YouTube', 'Meta', 'WhatsApp', 'Voice Agents']) {
    expect(screen.getByRole('button', { name: label })).toBeTruthy()
  }
})

it('navigates to the entry route on click', () => {
  const onNavigate = mount()

  fireEvent.click(screen.getByRole('button', { name: 'WhatsApp' }))

  const whatsapp = STUDIO_PAGES.find(page => page.id === 'whatsapp')!

  expect(onNavigate).toHaveBeenCalledWith(expect.objectContaining({ route: whatsapp.path }))
})

it('marks only the entry at the current contributed route', () => {
  mount({ currentView: 'extension', pathname: '/meta-studio' })

  expect(screen.getByRole('button', { name: 'Meta' }).getAttribute('aria-current')).toBe('page')
  expect(screen.getByRole('button', { name: 'YouTube' }).getAttribute('aria-current')).toBeNull()
})

it('collapses and re-expands from the header', () => {
  mount()

  fireEvent.click(screen.getByRole('button', { name: /Studio/ }))

  expect(screen.queryByRole('button', { name: 'YouTube' })).toBeNull()
  expect($sidebarStudioOpen.get()).toBe(false)
})
