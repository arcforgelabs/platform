import { createContext, useContext } from 'react'

// A page that is not connected yet tells its Page (set), so the Page and
// its toolbar fade their buttons and make them inert (soon) (Samuel, 24 Nov
// 2026: they cannot do anything yet).
export const SoonContext = createContext<{
  soon: boolean
  set: (soon: boolean) => void
}>({ soon: false, set: () => {} })

export const useSoon = () => useContext(SoonContext).soon

// The classes and props for a faded, inert group of controls.
export const soonProps = (soon: boolean) =>
  soon
    ? {
        inert: true,
        'aria-disabled': true,
        className: 'pointer-events-none opacity-40 select-none',
      }
    : { className: '' }
