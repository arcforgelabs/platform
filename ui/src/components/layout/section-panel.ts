import { createContext, useContext, type RefObject } from 'react'
import type { NavSection } from './types'

export const SectionPanelContext = createContext<{
  section?: NavSection
  open: boolean
  setOpen: (value: boolean) => void
  preview: boolean
  peek: (trigger: HTMLElement, section: NavSection, focus?: boolean) => void
  leave: () => void
  cancel: () => void
  close: () => void
  panel: RefObject<HTMLElement | null>
} | null>(null)
export function useSectionPanel() {
  const context = useContext(SectionPanelContext)
  if (!context) throw Error('Missing SectionPanelProvider')
  return context
}
