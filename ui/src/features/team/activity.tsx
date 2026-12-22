import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useSearch } from '@tanstack/react-router'
import { Activity as Pulse } from 'lucide-react'
import { getJson, useMe } from '@/lib/api'
import { useTeam } from '@/lib/console-api'
import { Input } from '@/components/ui/input'
import { useOrganisation } from '@/components/layout/use-organisation'
import { Page, QueryView } from '@/components/page'
import { accountFeatures } from '../settings/components/account-features'
import { SessionActivity } from './session-activity'

type Event = { by: string; target: string; action: string; at: number }
export function Activity() {
  const { person } = useSearch({ from: '/_authenticated/activity' })
  const me = useMe()
  const { requested: account } = useOrganisation()
  const accounts = me.error ? [] : (me.data?.accounts ?? [])
  const allowed = accounts.filter(
    (a) => a.role === 'owner' || a.role === 'admin'
  )
  const selected =
    account === undefined ? accounts[0] : accounts.find((a) => a.id === account)
  const sessions = accountFeatures(me.data, selected?.id)?.activity
  const audit = allowed.find((a) => a.id === selected?.id)
  if (person)
    return (
      <Page narrow title='Activity' mobileTitle='People' hideHeading>
        <Link
          className='inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground'
          to='/activity'
          search={{ account }}
        >
          &lsaquo; Activity
        </Link>
        {selected && sessions && account === selected.id ? (
          <Sessions
            key={selected.id + person}
            id={selected.id}
            viewer={me.data?.uid}
            agents={sessions.agents}
            person={person}
          />
        ) : (
          <p className='mt-6'>
            {me.isPending
              ? 'Loading activity...'
              : 'Member activity unavailable.'}
          </p>
        )}
      </Page>
    )
  return (
    <Page narrow title='Activity' mobileTitle='People'>
      <QueryView query={me} what='Organisations'>
        {() => (
          <div className='space-y-8'>
            {sessions && selected && (
              <Sessions
                key={'sessions-' + selected.id}
                id={selected.id}
                agents={sessions.agents}
                viewer={me.data?.uid}
              />
            )}
            {audit && sessions ? (
              <details key={'audit-' + audit.id} className='border-t pt-4'>
                <summary className='cursor-pointer text-sm font-medium'>
                  Organisation changes
                </summary>
                <div className='mt-3'>
                  <History id={audit.id} embedded />
                </div>
              </details>
            ) : audit ? (
              <History key={'audit-' + audit.id} id={audit.id} />
            ) : (
              !sessions && (
                <p role='status'>
                  Activity is available to organisation owners and admins.
                </p>
              )
            )}
          </div>
        )}
      </QueryView>
    </Page>
  )
}

function Sessions({
  id,
  agents,
  viewer,
  person,
}: {
  person?: string
  id: string
  agents: { id: string; name: string }[]
  viewer?: string
}) {
  const team = useTeam(id)
  const data = team.data
  if (
    team.error ||
    !data ||
    data.account?.id !== id ||
    !viewer ||
    data.me !== viewer
  )
    return (
      <p role='status'>
        {team.isPending ? 'Loading sessions…' : 'Session history unavailable.'}
      </p>
    )
  if (person) {
    const member = data.members.find((m) => m.uid === person && !m.invited)
    return member ? (
      <SessionActivity
        account={id}
        viewer={viewer}
        agents={agents}
        members={[]}
        profile={{ id: person, name: member.name, role: member.role }}
      />
    ) : (
      <p className='mt-6'>Member activity unavailable.</p>
    )
  }
  return (
    <SessionActivity
      account={id}
      viewer={viewer}
      agents={agents}
      members={data.members.flatMap((m) =>
        m.uid && !m.invited ? [{ id: m.uid, name: m.name }] : []
      )}
    />
  )
}

function History({ id, embedded }: { id: string; embedded?: boolean }) {
  const [search, setSearch] = useState('')
  const query = useQuery({
    queryKey: ['account-activity', id],
    queryFn: () =>
      getJson<{ activity: Event[] }>('/api/accounts/' + id + '/activity'),
    refetchInterval: 60000,
  })
  return (
    <QueryView query={query} what='Activity'>
      {({ activity }) => {
        const shown = activity.filter((e) =>
          [e.by, e.action, e.target]
            .join(' ')
            .toLowerCase()
            .includes(search.trim().toLowerCase())
        )
        return (
          <div className='space-y-4'>
            {!embedded && (
              <h2 className='flex flex-wrap items-center gap-2 text-base font-semibold'>
                <Pulse className='size-4' />
                Organisation changes
                <span className='text-xs text-muted-foreground'>
                  Latest {activity.length}
                </span>
              </h2>
            )}
            <Input
              type='search'
              aria-label='Search activity'
              placeholder='Search activity…'
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {shown.length === 0 ? (
              <p role='status'>
                {activity.length
                  ? 'No matching changes.'
                  : 'No changes recorded.'}
              </p>
            ) : (
              <ol className='divide-y rounded-xl bg-card'>
                {shown.map((e, i) => (
                  <li
                    key={i}
                    className='flex flex-wrap justify-between gap-2 p-4 text-sm'
                  >
                    <div className='min-w-0'>
                      <strong className='font-medium'>{e.by}</strong>
                      <p className='wrap-anywhere text-muted-foreground'>
                        {e.action.replace(/[._]/g, ' ')} · {e.target}
                      </p>
                    </div>
                    <time
                      dateTime={new Date(e.at).toISOString()}
                      className='text-xs text-muted-foreground'
                    >
                      {new Date(e.at).toLocaleString()}
                    </time>
                  </li>
                ))}
              </ol>
            )}
          </div>
        )
      }}
    </QueryView>
  )
}
