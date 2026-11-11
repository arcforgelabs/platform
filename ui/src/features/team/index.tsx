import { Fragment, useState } from 'react'
import { toast } from 'sonner'
import {
  type Team as TeamData,
  type TeamMember,
  useTeam,
} from '@/lib/console-api'
import { initials, since } from '@/lib/format'
import { matches } from '@/lib/search'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { CollectionToolbar, NoMatch } from '@/components/collection-toolbar'
import { Page, QueryView } from '@/components/page'
import { Invite } from './invite'

<<<<<<< HEAD
const roleLabel = { owner: 'Owner', admin: 'Admin', member: 'Member' }
=======
const roleLabel = { owner: 'Owner', admin: 'Admin', member: '' }
const roleText = { owner: 'Owner', admin: 'Admin', member: 'User' }
>>>>>>> 0d152ea (feat(console): team route and live Team page (#821, 2.4))

export function Team() {
  const query = useTeam()
  const team = query.data
  const [search, setSearch] = useState('')
  return (
    <Page
      title='Team'
      description={
        team &&
        (team.seatsIncluded === null
          ? `${team.members.length} ${team.members.length === 1 ? 'person' : 'people'}.`
          : `${team.members.length} of ${team.seatsIncluded} seats used.`)
      }
    >
      <CollectionToolbar
        search={search}
        onSearch={setSearch}
        label='Search people by name or email'
        action={team && <Invite team={team} />}
      />
      <QueryView query={query} what='The team list'>
        {(data) => (
          <People key={data.members.length} team={data} search={search} />
        )}
      </QueryView>
    </Page>
  )
}

<<<<<<< HEAD
// One row per person. A tap on the name shows which agents they can open.
function People({ team, search }: { team: TeamData; search: string }) {
=======
// One line per person. A tap shows which claws they can open. No role opens
// a claw by itself, not even Owner: each person is on a claw's list or not.
const keyOf = (m: TeamMember) => m.uid ?? m.inviteId ?? m.email
function People({ team }: { team: TeamData }) {
>>>>>>> 0d152ea (feat(console): team route and live Team page (#821, 2.4))
  const [members, setMembers] = useState(team.members)
  const [openRow, setOpenRow] = useState<string | null>(null)

  function toggle(member: TeamMember, claw: string, on: boolean) {
    setMembers((all) =>
      all.map((m) =>
        keyOf(m) !== keyOf(member)
          ? m
          : {
              ...m,
              claws: on
                ? [...m.claws, claw]
                : m.claws.filter((c) => c !== claw),
            }
      )
    )
    toast(`${member.name}: access ${on ? 'added' : 'removed'} (not saved yet)`)
  }

  const shown = members.filter((m) => matches(search, m.name, m.email))
  if (shown.length === 0) return <NoMatch search={search} />

  return (
<<<<<<< HEAD
    <div className='rounded-xl border bg-card'>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className='ps-4'>Person</TableHead>
            <TableHead>Role</TableHead>
            <TableHead>Agents</TableHead>
            <TableHead className='pe-4 max-sm:hidden'>Last sign-in</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.map((m) => {
            const open = openRow === m.email
            return (
              <Fragment key={m.email}>
                <TableRow className={cn(open && 'border-b-0')}>
                  <TableCell className='ps-4'>
                    <button
                      type='button'
                      aria-expanded={open}
                      onClick={() => setOpenRow(open ? null : m.email)}
                      className='flex min-h-11 cursor-pointer items-center gap-3 rounded-sm text-start outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50'
                    >
                      <span className='flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold'>
                        {initials(m.name)}
                      </span>
                      <span className='min-w-0'>
                        <span className='block truncate font-medium'>
                          {m.name}
                        </span>
                        <span className='block truncate text-xs text-muted-foreground'>
                          {m.invited ? 'Invited' : m.email}
                        </span>
                      </span>
                    </button>
                  </TableCell>
                  <TableCell>
                    <Badge variant='secondary'>{roleLabel[m.role]}</Badge>
                  </TableCell>
                  <TableCell className='text-muted-foreground'>
                    {m.claws.length} of {team.claws.length}
                  </TableCell>
                  <TableCell className='pe-4 text-muted-foreground max-sm:hidden'>
                    {m.lastSignIn ? since(m.lastSignIn) : '—'}
                  </TableCell>
                </TableRow>
                {open && (
                  <TableRow className='hover:bg-transparent'>
                    <TableCell colSpan={4} className='px-4 ps-15 pb-4'>
                      <div className='max-w-md space-y-2 whitespace-normal'>
                        {team.claws.map((c) => (
                          <label
                            key={c.name}
                            className='flex items-center justify-between gap-3 text-sm'
                          >
                            {c.label}
                            <Switch
                              aria-label={`${m.name} can open ${c.label}`}
                              checked={m.claws.includes(c.name)}
                              disabled={m.role === 'owner'}
                              onCheckedChange={(v) => toggle(m, c.name, v)}
                            />
                          </label>
                        ))}
                      </div>
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            )
          })}
        </TableBody>
      </Table>
    </div>
=======
    <ul className='max-w-3xl divide-y rounded-xl border'>
      {members.map((m) => (
        <li key={keyOf(m)}>
          <Collapsible>
            <CollapsibleTrigger className='flex w-full cursor-pointer items-center gap-3 px-4 py-3 text-start outline-none hover:bg-muted/50 focus-visible:ring-[3px] focus-visible:ring-ring/50'>
              <div className='flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold'>
                {initials(m.name)}
              </div>
              <div className='min-w-0 flex-1'>
                <div className='truncate font-medium'>{m.name}</div>
                <div className='truncate text-xs text-muted-foreground'>
                  {m.invited ? 'Invited' : m.email || roleText[m.role]}
                </div>
              </div>
              {roleLabel[m.role] && (
                <Badge variant='secondary' className='shrink-0'>
                  {roleLabel[m.role]}
                </Badge>
              )}
            </CollapsibleTrigger>
            <CollapsibleContent className='space-y-2 px-4 ps-15 pb-4'>
              {team.claws.map((c) => (
                <label
                  key={c.name}
                  className='flex items-center justify-between gap-3 text-sm'
                >
                  {c.label}
                  <Switch
                    aria-label={`${m.name} can open ${c.label}`}
                    checked={m.claws.includes(c.name)}
                    onCheckedChange={(v) => toggle(m, c.name, v)}
                  />
                </label>
              ))}
              {m.lastSignIn && (
                <p className='text-xs text-muted-foreground'>
                  Last sign-in {since(m.lastSignIn)}
                </p>
              )}
            </CollapsibleContent>
          </Collapsible>
        </li>
      ))}
    </ul>
>>>>>>> 0d152ea (feat(console): team route and live Team page (#821, 2.4))
  )
}
