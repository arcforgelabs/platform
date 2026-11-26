import { useCallback } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { Unlink } from 'lucide-react'
import { toast } from 'sonner'
import {
  type MeAccount,
  actionUrl,
  useSignOutDevice,
  useUnlink,
} from '@/lib/me-account-api'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { AccountPage, Go, Part, Row, shown, when } from '../components/account'

const route = getRouteApi('/_authenticated/settings/security')

// Everything the stock Keycloak account page had for signing in, in the
// console (Samuel, 16 Nov 2026). Your name and email are under General
// (Samuel, 25 Nov 2026).

function Methods({
  list,
  type,
  added,
  none,
  add,
}: {
  list: MeAccount['methods']
  type: string
  added: string
  none: string
  add: { key: string; label: string }
}) {
  const mine = list.filter((m) => m.type === type)
  return (
    <>
      {mine.length === 0 && <Row title={none} />}
      {mine.map((m) => (
        <Row
          key={m.id}
          title={m.label || added}
          detail={m.created ? `Added ${when(m.created)}` : undefined}
        >
          <Go href={actionUrl({ remove: m.id })} variant='destructive'>
            Remove
          </Go>
        </Row>
      ))}
      {(mine.length === 0 || type.startsWith('webauthn')) && (
        <Row title=''>
          <Go href={actionUrl({ add: add.key })}>{add.label}</Go>
        </Row>
      )}
    </>
  )
}

function Account({ a }: { a: MeAccount }) {
  const signOut = useSignOutDevice()
  const unlink = useUnlink()
  const password = a.methods.find((m) => m.type === 'password')
  const recovery = a.methods.find((m) => m.type === 'recovery-authn-codes')

  return (
    <div className='divide-y overflow-hidden rounded-lg border bg-card'>
      <Part title='Password' desc='Sign in with your email and password.'>
        <Row
          title={password ? 'Password' : 'No password'}
          detail={
            password?.created ? `Set ${when(password.created)}` : undefined
          }
        >
          <Go href={actionUrl({ add: 'password' })}>
            {password ? 'Change password' : 'Set a password'}
          </Go>
        </Row>
      </Part>

      <Part
        title='Passkeys'
        desc='Sign in with your fingerprint, face or device PIN, with no password.'
      >
        <Methods
          list={a.methods}
          type='webauthn-passwordless'
          added='Passkey'
          none='No passkey yet.'
          add={{ key: 'passkey', label: 'Add a passkey' }}
        />
      </Part>

      <Part
        title='Two-step sign-in'
        desc='A second check after your password: a code app or a security key.'
      >
        <Methods
          list={a.methods}
          type='otp'
          added='Code app'
          none='No code app.'
          add={{ key: 'code-app', label: 'Set up a code app' }}
        />
        <Methods
          list={a.methods}
          type='webauthn'
          added='Security key'
          none='No security key.'
          add={{ key: 'security-key', label: 'Add a security key' }}
        />
        <Row
          title='Recovery codes'
          detail={
            recovery
              ? `Made ${when(recovery.created)}. Each code works once.`
              : 'Codes you keep safe, for when your other steps are lost.'
          }
        >
          {recovery && (
            <Go href={actionUrl({ remove: recovery.id })} variant='destructive'>
              Remove
            </Go>
          )}
          <Go href={actionUrl({ add: 'recovery-codes' })}>
            {recovery ? 'New codes' : 'Set up'}
          </Go>
        </Row>
      </Part>

      <Part
        title='Devices'
        desc='Where you are signed in. Sign out a device you do not know.'
      >
        {a.sessions.map((s) => (
          <Row
            key={s.id}
            title={s.device || 'Unknown device'}
            detail={[
              s.ip,
              s.lastAccess ? `Last used ${when(s.lastAccess)}` : '',
            ]
              .filter(Boolean)
              .join(' · ')}
          >
            {s.current ? (
              <Badge variant='secondary'>This device</Badge>
            ) : (
              <Button
                size='sm'
                variant='outline'
                disabled={signOut.isPending}
                onClick={() =>
                  signOut.mutate(s.id, {
                    onSuccess: () => toast.success('Signed out.'),
                    onError: () => toast.error(shown.error),
                  })
                }
              >
                Sign out
              </Button>
            )}
          </Row>
        ))}
      </Part>

      <Part
        title='Linked accounts'
        desc='Sign in with Google or GitHub as well as your email.'
      >
        {a.linked.map((l) => (
          <Row
            key={l.alias}
            title={l.name}
            detail={l.connected ? l.username || 'Linked' : 'Not linked'}
          >
            {l.connected ? (
              <Button
                size='sm'
                variant='outline'
                disabled={unlink.isPending}
                onClick={() =>
                  unlink.mutate(l.alias, {
                    onSuccess: () => toast.success(`${l.name} unlinked.`),
                    onError: () => toast.error(shown.error),
                  })
                }
              >
                <Unlink />
                Unlink
              </Button>
            ) : (
              <Go href={actionUrl({ link: l.alias })}>Link</Go>
            )}
          </Row>
        ))}
      </Part>
    </div>
  )
}

export function SettingsSecurity() {
  const { done } = route.useSearch()
  const navigate = route.useNavigate()
  const clearDone = useCallback(
    () => void navigate({ search: {}, replace: true }),
    [navigate]
  )
  return (
    <AccountPage title='Security' done={done} clearDone={clearDone}>
      {(a) => <Account a={a} />}
    </AccountPage>
  )
}
