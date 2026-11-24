import { useEffect } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { Unlink } from 'lucide-react'
import { toast } from 'sonner'
import { ApiError } from '@/lib/api'
import {
  type MeAccount,
  actionUrl,
  useMeAccount,
  connectMeAccount,
  useSignOutDevice,
  useUnlink,
} from '@/lib/me-account-api'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { ContentSection } from '../components/content-section'

const route = getRouteApi('/_authenticated/settings/security')

// Everything the stock Keycloak account page had, in the console (Samuel,
// 16 Nov 2026). The Worker reads and changes it as the person; a change
// that needs a fresh sign-in runs on the Arc Forge sign-in pages and comes
// back here.

const shown = {
  success: 'Saved.',
  cancelled: 'Nothing was changed.',
  error: 'That did not work. Try again.',
  'other-person':
    'That sign-in was another person. To use another account, sign out first.',
}

function when(ms: number | null): string {
  if (!ms) return ''
  return new Date(ms).toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

function Row({
  title,
  detail,
  children,
}: {
  title: string
  detail?: string
  children?: React.ReactNode
}) {
  return (
    <div className='flex items-center justify-between gap-4 py-2'>
      <div className='min-w-0'>
        <p className='truncate text-sm font-medium'>{title}</p>
        {detail && (
          <p className='truncate text-xs text-muted-foreground'>{detail}</p>
        )}
      </div>
      <div className='flex shrink-0 gap-2'>{children}</div>
    </div>
  )
}

function Go({
  href,
  children,
  variant = 'outline',
}: {
  href: string
  children: React.ReactNode
  variant?: 'outline' | 'destructive'
}) {
  return (
    <Button asChild size='sm' variant={variant}>
      <a href={href}>{children}</a>
    </Button>
  )
}

function Part({
  title,
  desc,
  children,
}: {
  title: string
  desc: string
  children: React.ReactNode
}) {
  return (
    <section className='space-y-1'>
      <h4 className='text-sm font-semibold'>{title}</h4>
      <p className='text-xs text-muted-foreground'>{desc}</p>
      <div className='divide-y'>{children}</div>
    </section>
  )
}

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
  const name = `${a.profile.firstName} ${a.profile.lastName}`.trim()

  return (
    <div className='space-y-6'>
      <Part
        title='Your details'
        desc='Your name and the email you sign in with.'
      >
        <Row title={name || 'No name yet'} detail={a.profile.email}>
          <Go href={actionUrl({ add: 'name' })}>Edit name</Go>
        </Row>
      </Part>

      <Separator />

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

      <Separator />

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

      <Separator />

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

      <Separator />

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

      <Separator />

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
  const { data, error, isError, isPending } = useMeAccount()
  const signIn = error instanceof ApiError && error.status === 401

  useEffect(() => {
    if (!done) return
    if (done === 'success') toast.success(shown.success)
    else if (done === 'cancelled') toast(shown.cancelled)
    else if (done !== 'sign-in') toast.error(shown[done])
    void navigate({ search: {}, replace: true })
  }, [done, navigate])

  return (
    <ContentSection
      title='Sign-in and security'
      desc='Your details, password, passkeys, two-step sign-in and devices.'
    >
      {data ? (
        <Account a={data} />
      ) : signIn ? (
        <div className='space-y-3'>
          <p className='text-sm text-muted-foreground'>
            To see your sign-in settings, confirm it is you.
          </p>
          <Button size='sm' onClick={() => connectMeAccount({ ask: true })}>
            Confirm it is you
          </Button>
        </div>
      ) : isError ? (
        <div className='space-y-3'>
          <p className='text-sm text-muted-foreground'>
            Your sign-in settings are not available right now.
          </p>
          <Button
            variant='outline'
            size='sm'
            onClick={() => connectMeAccount()}
          >
            Try again
          </Button>
        </div>
      ) : isPending ? (
        <p className='text-sm text-muted-foreground'>Loading…</p>
      ) : (
        <></>
      )}
    </ContentSection>
  )
}
