import { useState } from 'react'
import { Link } from '@tanstack/react-router'
import { ArrowDownUp, Filter, Search } from 'lucide-react'
import { ApiError, useMe } from '@/lib/api'
import {
  type Team as TeamData,
  type TeamMember,
  type Role,
  useTeam,
} from '@/lib/console-api'
import { initials } from '@/lib/format'
import { matches } from '@/lib/search'
import { cn } from '@/lib/utils'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { NoMatch } from '@/components/collection-toolbar'
import { useOrganisation } from '@/components/layout/use-organisation'
import { Page, QueryView } from '@/components/page'
import { accountFeatures } from '../settings/components/account-features'
import { Invite, InviteActions } from './invite'
import { ManageAccess } from './manage-access'

const roleLabel = { owner: 'Owner', admin: 'Admin', member: 'Member' }
const keyOf = (m: TeamMember) => m.uid ?? m.inviteId ?? m.email

export function Team() {
  const { requested: account } = useOrganisation()
  const query = useTeam(account)
  const team = query.error ? undefined : query.data
  return (
    <Page
      title='Members'
      mobileTitle='People'
      phoneAction
      actions={
        <>
          {team &&
            !team.account?.staffRoster &&
            team.account?.role !== 'member' && (
              <Invite key={team.account?.id} team={team} />
            )}
        </>
      }
    >
      {account &&
      query.error instanceof ApiError &&
      query.error.status === 404 ? (
        <p role='alert'>This organisation is unavailable.</p>
      ) : (
        <QueryView query={query} what='The team list'>
          {(data) => <People key={data.account?.id} team={data} />}
        </QueryView>
      )}
    </Page>
  )
}

type RoleFilter = 'all' | Role

function People({ team }: { team: TeamData }) {
  const { members, account, me } = team
  const accountId = account?.id
  const activity = accountFeatures(useMe().data, accountId)?.activity
  const manager = account?.role === 'owner' || account?.role === 'admin'
  const [search, setSearch] = useState('')
  const [role, setRole] = useState<RoleFilter>('all')
  const [desc, setDesc] = useState(false)
  const [openRow, setOpenRow] = useState<string | null>(null)

  const shown = members
    .filter((m) => role === 'all' || m.role === role)
    .filter((m) => matches(search, m.name, m.email))
    .sort((a, b) => a.name.localeCompare(b.name) * (desc ? -1 : 1))

  const columns = manager
    ? '@2xl:grid-cols-[minmax(0,1.4fr)_6rem_minmax(0,1fr)_9rem]'
    : '@2xl:grid-cols-[minmax(0,1fr)_6rem]'
  const layout = cn(
    'grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 px-4 py-4 text-start',
    columns
  )
  return (
    <div className='@container overflow-hidden rounded-lg border bg-card'>
      <div className='flex items-center gap-1 border-b p-2'>
        <DropdownMenu>
          <DropdownMenuTrigger
            aria-label='Filter by role'
            className={cn(
              'flex size-8 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground',
              role !== 'all' && 'text-primary'
            )}
          >
            <Filter className='size-4' />
          </DropdownMenuTrigger>
          <DropdownMenuContent align='start'>
            <DropdownMenuRadioGroup
              value={role}
              onValueChange={(v) => setRole(v as RoleFilter)}
            >
              <DropdownMenuRadioItem value='all'>
                Everyone
              </DropdownMenuRadioItem>
              <DropdownMenuRadioItem value='owner'>
                Owners
              </DropdownMenuRadioItem>
              <DropdownMenuRadioItem value='admin'>
                Admins
              </DropdownMenuRadioItem>
              <DropdownMenuRadioItem value='member'>
                Members
              </DropdownMenuRadioItem>
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>
        <button
          type='button'
          aria-label={desc ? 'Sort A to Z' : 'Sort Z to A'}
          onClick={() => setDesc(!desc)}
          className='flex size-8 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground'
        >
          <ArrowDownUp className='size-4' />
        </button>
        <div className='relative ms-auto w-full max-w-64'>
          <Search
            aria-hidden
            className='pointer-events-none absolute inset-s-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground'
          />
          <Input
            type='search'
            aria-label='Search team members'
            placeholder='Search members'
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className='h-8 ps-9'
          />
        </div>
      </div>
      {shown.length === 0 ? (
        <div className='p-4'>
          <NoMatch search={search} />
        </div>
      ) : (
        <>
          {manager && (
            <div
              className={cn(
                layout,
                'hidden border-b py-3 text-xs text-muted-foreground @2xl:grid'
              )}
            >
              <span>Member</span>
              <span>Role</span>
              <span>Computer access</span>
              <span className='text-end'>Permissions</span>
            </div>
          )}
          <ul>
            {shown.map((m) => {
              const invite = manager && !!m.inviteId && !!accountId
              const open = openRow === keyOf(m)
              const editable =
                manager &&
                !m.invited &&
                m.uid &&
                me &&
                m.uid !== me &&
                m.role !== 'owner' &&
                (account.role === 'owner' || m.role === 'member')
              const computers = team.claws.filter(
                (c) => m.claws.includes(c.name) && !m.blocked?.includes(c.name)
              )
              const row = (
                <>
                  <span className='flex min-w-0 items-center gap-3'>
                    <span className='flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold'>
                      {initials(m.name)}
                    </span>
                    <span className='min-w-0 flex-1'>
                      <span className='block truncate text-sm font-medium text-strong'>
                        {activity && accountId && m.uid && !m.invited ? (
                          <Link
                            className='hover:underline'
                            to='/activity'
                            search={{ account: accountId, person: m.uid }}
                          >
                            {m.name}
                          </Link>
                        ) : (
                          m.name
                        )}
                      </span>
                      {m.email && m.email !== m.name && (
                        <span className='block truncate text-xs text-muted-foreground'>
                          {m.email}
                        </span>
                      )}
                    </span>
                  </span>
                  <span className='text-sm'>
                    {m.invited ? 'Invited' : roleLabel[m.role]}
                  </span>
                  {manager && (
                    <span
                      className='min-w-0 truncate ps-11 text-sm text-muted-foreground @2xl:ps-0'
                      title={computers.map((c) => c.label).join(', ')}
                    >
                      {!m.invited &&
                        (computers.map((c) => c.label).join(', ') ||
                          'No assignments')}
                    </span>
                  )}
                  {manager && !editable && (
                    <span className='justify-self-end text-xs text-muted-foreground'>
                      {invite
                        ? open
                          ? 'Hide invite'
                          : 'View invite'
                        : m.uid && m.uid === me
                          ? 'Your account'
                          : m.role === 'owner'
                            ? 'Protected owner'
                            : 'Read only'}
                    </span>
                  )}
                </>
              )
              return (
                <li key={keyOf(m)} className='border-b last:border-b-0'>
                  {invite ? (
                    <button
                      type='button'
                      aria-expanded={open}
                      onClick={() => setOpenRow(open ? null : keyOf(m))}
                      className={cn(layout, 'hover:bg-accent/40')}
                    >
                      {row}
                    </button>
                  ) : (
                    <div className={layout}>
                      {row}
                      {editable && m.uid && (
                        <ManageAccess
                          account={account}
                          member={m}
                          uid={m.uid}
                        />
                      )}
                    </div>
                  )}
                  {invite && open && (
                    <div className='px-4 ps-13 pb-4'>
                      <InviteActions
                        accountId={accountId}
                        inviteId={m.inviteId!}
                        email={m.email}
                      />
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </>
      )}
    </div>
  )
}
