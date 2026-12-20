import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { Activity as Pulse } from 'lucide-react'
import { getJson, useMe } from '@/lib/api'
import { Input } from '@/components/ui/input'
import { Page, QueryView } from '@/components/page'

type Event = { by: string; target: string; action: string; at: number }
const route = getRouteApi('/_authenticated/activity')
export function Activity() {
  const me = useMe()
  const { account } = route.useSearch()
  const navigate = route.useNavigate()
  const allowed =
    me.data?.accounts?.filter(
      (a) => a.role === 'owner' || a.role === 'admin'
    ) ?? []
  const active =
    account === undefined ? allowed[0] : allowed.find((a) => a.id === account)
  return (
    <Page
      title='Activity'
      description='Recent organisation changes'
      actions={
        allowed.length > 1 && (
          <select
            aria-label='Organisation'
            className='rounded-md border bg-background p-2 text-sm'
            value={active?.id ?? ''}
            onChange={(e) =>
              void navigate({ search: { account: e.target.value } })
            }
          >
            {!active && <option value=''>Select organisation</option>}
            {allowed.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        )
      }
    >
      <QueryView query={me} what='Organisations'>
        {() =>
          active ? (
            <History key={active.id} id={active.id} name={active.name} />
          ) : (
            <p role='status'>
              Activity is available to organisation owners and admins.
            </p>
          )
        }
      </QueryView>
    </Page>
  )
}
function History({ id, name }: { id: string; name: string }) {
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
            <Input
              type='search'
              aria-label='Search activity'
              placeholder='Search activity…'
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <h2 className='flex items-center gap-2 text-sm font-medium'>
              <Pulse className='size-4' />
              {name}
              <span className='text-xs text-muted-foreground'>
                Latest {activity.length}
              </span>
            </h2>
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
