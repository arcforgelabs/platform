import { useEffect, useState } from 'react'
import { useLocation, createFileRoute } from '@tanstack/react-router'
import { useMe } from '@/lib/api'
import { OrganisationContext } from '@/lib/organisation-context'
import { AuthenticatedLayout } from '@/components/layout/authenticated-layout'
import { useOrganisation } from '@/components/layout/use-organisation'
import { LegalReview } from '@/features/legal-review'
import {
  TemplateContext,
  type TemplateDraft,
} from '@/features/onboarding/template-draft'

export const Route = createFileRoute('/_authenticated')({
  component: function Authenticated() {
    const { data: viewer, refetch } = useMe()
    useEffect(() => {
      if (viewer?.legal) return
      const refresh = () => void refetch({ cancelRefetch: false })
      window.addEventListener('arc-forge-review-terms', refresh)
      return () => window.removeEventListener('arc-forge-review-terms', refresh)
    }, [viewer?.legal, refetch])
    const { active, accounts, requested } = useOrganisation()
    const inFlow = useLocation({
      select: (l) =>
        l.pathname === '/create-agent' ||
        (l.pathname === '/customize' && l.search.section === 'templates'),
    })
    const [draft, save] = useState<TemplateDraft>()
    const key = viewer?.uid ?? viewer?.email
    const [previous, setPrevious] = useState(key)
    if (
      previous !== key ||
      (draft && (!inFlow || active?.id !== draft.account))
    ) {
      setPrevious(key)
      save(undefined)
    }
    if (viewer?.legal)
      return (
        <LegalReview
          key={JSON.stringify(viewer.legal)}
          review={viewer.legal}
          email={viewer.email}
        />
      )
    return (
      <TemplateContext.Provider value={{ draft, save }}>
        <OrganisationContext.Provider
          value={{
            id: active?.id,
            multiple: accounts.length > 1,
            blocked:
              !viewer ||
              (!active &&
                (requested !== undefined || !!viewer.accounts?.length)),
          }}
        >
          <AuthenticatedLayout />
        </OrganisationContext.Provider>
      </TemplateContext.Provider>
    )
  },
})
