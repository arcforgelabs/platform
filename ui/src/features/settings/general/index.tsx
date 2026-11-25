import { useCallback } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { actionUrl } from '@/lib/me-account-api'
import { AccountPage, Go, Part, Row } from '../components/account'
import { OrgName } from './org-name'

const route = getRouteApi('/_authenticated/settings/general')

// The settings that are about the person, not about signing in, at the top
// of Settings (Samuel, 25 Nov 2026).
export function SettingsGeneral() {
  const { done } = route.useSearch()
  const navigate = route.useNavigate()
  const clearDone = useCallback(
    () => void navigate({ search: {}, replace: true }),
    [navigate]
  )
  return (
    <AccountPage title='General' done={done} clearDone={clearDone}>
      {(a) => {
        const name = `${a.profile.firstName} ${a.profile.lastName}`.trim()
        return (
          <div className='divide-y overflow-hidden rounded-lg border bg-card'>
            <OrgName />
            <Part
              title='Your details'
              desc='Your name and the email you sign in with.'
            >
              <Row title={name || 'No name yet'} detail={a.profile.email}>
                <Go href={actionUrl({ add: 'name' })}>Edit name</Go>
              </Row>
            </Part>
          </div>
        )
      }}
    </AccountPage>
  )
}
