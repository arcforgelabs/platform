import { useState } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { ArrowDownUp, Filter, Info, Search } from 'lucide-react'
import { type TeamMember, type Role, useTeam } from '@/lib/console-api'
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
import { Page, QueryView } from '@/components/page'
import { Invite, InviteActions } from './invite'

const roleLabel = { owner: 'Owner', admin: 'Admin', member: 'Member' }
const route = getRouteApi('/_authenticated/team')
const keyOf = (m: TeamMember) => m.uid ?? m.inviteId ?? m.email

// The Team page, as simple as the Blacksmith team list (Samuel, 24 Nov
// 2026): one card of people with a role chip, a filter, a sort and a
// search. Agent access, blocks, roles and the sign-in rule stay in the
// Worker and keep their settings; they come back to the page later.
export function Team() {
  const { account } = route.useSearch()
  const query = useTeam(account)
  const team = query.data
  return (
    <Page
      title='Team'
      actions={
        team && team.account?.role !== 'member' && <Invite team={team} />
      }
    >
      <QueryView query={query} what='The team list'>
        {(data) => (
          <>
            <People
              members={data.members}
              accountId={data.account?.id}
              manager={data.account?.role !== 'member'}
            />
            <p className='mt-4 flex items-center justify-center gap-2 text-sm text-muted-foreground'>
              <Info className='size-4 shrink-0' />
              Owners and Admins invite people. Agent access keeps its settings.
            </p>
          </>
        )}
      </QueryView>
    </Page>
  )
}

type RoleFilter = 'all' | Role

function People({
  members,
  accountId,
  manager,
}: {
  members: TeamMember[]
  accountId?: string
  manager: boolean
}) {
  const [search, setSearch] = useState('')
  const [role, setRole] = useState<RoleFilter>('all')
  const [desc, setDesc] = useState(false)
  const [openRow, setOpenRow] = useState<string | null>(null)

  const shown = members
    .filter((m) => role === 'all' || m.role === role)
    .filter((m) => matches(search, m.name, m.email))
    .sort((a, b) => a.name.localeCompare(b.name) * (desc ? -1 : 1))

  return (
    <div className='overflow-hidden rounded-xl border bg-card'>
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
            placeholder='Search team members'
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
        <ul>
          {shown.map((m) => {
            const invite = manager && !!m.inviteId && !!accountId
            const open = openRow === keyOf(m)
            const row = (
              <>
                <span className='flex size-6 shrink-0 items-center justify-center rounded-full bg-muted text-[10px] font-semibold'>
                  {initials(m.name)}
                </span>
                <span className='truncate text-sm font-medium text-strong'>
                  {m.name}
                </span>
                {m.role !== 'member' && (
                  <span className='rounded-md bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground'>
                    {roleLabel[m.role]}
                  </span>
                )}
                {m.invited && (
                  <span className='rounded-md border px-1.5 py-0.5 text-[11px] text-muted-foreground'>
                    Invited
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
                    className='flex min-h-12 w-full items-center gap-3 px-4 text-start hover:bg-accent/40'
                  >
                    {row}
                  </button>
                ) : (
                  <div className='flex min-h-12 items-center gap-3 px-4'>
                    {row}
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
      )}
    </div>
  )
}
