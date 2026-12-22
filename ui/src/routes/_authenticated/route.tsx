import { useState } from 'react'
import { useLocation, createFileRoute } from '@tanstack/react-router'
import { useMe } from '@/lib/api'
import { AuthenticatedLayout } from '@/components/layout/authenticated-layout'
import {
  TemplateContext,
  type TemplateDraft,
} from '@/features/onboarding/template-draft'

export const Route = createFileRoute('/_authenticated')({
  component: function Authenticated() {
    const viewer = useMe().data
    const inFlow = useLocation({
      select: (l) =>
        l.pathname === '/create-agent' ||
        (l.pathname === '/customize' && l.search.section === 'templates'),
    })
    const [draft, save] = useState<TemplateDraft>()
    const key = viewer?.uid ?? viewer?.email
    const [previous, setPrevious] = useState(key)
    if (previous !== key || (!inFlow && draft)) {
      setPrevious(key)
      save(undefined)
    }
    return (
      <TemplateContext.Provider value={{ draft, save }}>
        <AuthenticatedLayout />
      </TemplateContext.Provider>
    )
  },
})
