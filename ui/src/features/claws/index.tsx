import { useState } from 'react'
import { Link } from '@tanstack/react-router'
import { LayoutGrid, List, Plus } from 'lucide-react'
import { type Claw, useClaws } from '@/lib/api'
import { matches } from '@/lib/search'
import { Button } from '@/components/ui/button'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { CollectionToolbar, NoMatch } from '@/components/collection-toolbar'
import { Page, QueryView } from '@/components/page'
import { ClawCard } from './claw-card'
import { ClawTable } from './claw-table'
import { TwoStepNudge } from './two-step-nudge'

type View = 'cards' | 'list'
const VIEW_KEY = 'agents-view'

function savedView(): View {
  try {
    return localStorage.getItem(VIEW_KEY) === 'list' ? 'list' : 'cards'
  } catch {
    return 'cards'
  }
}

// The code keeps the word claw; people see Agents, the OpenClaw word.
export function Claws() {
  const query = useClaws()
  const [search, setSearch] = useState('')
  const [view, setView] = useState<View>(savedView)

  function pick(v: string) {
    if (v !== 'cards' && v !== 'list') return
    setView(v)
    try {
      localStorage.setItem(VIEW_KEY, v)
    } catch {
      // The choice then lasts for this visit only.
    }
  }

  return (
    <Page title='Agents' description='Open an agent to start. No new password.'>
      <TwoStepNudge />
      <CollectionToolbar
        search={search}
        onSearch={setSearch}
        label='Search agents by name or address'
        action={
          <Button asChild>
            <Link to='/create-agent'>
              <Plus /> Create agent
            </Link>
          </Button>
        }
      >
        <Tabs value={view} onValueChange={pick}>
          <TabsList aria-label='View'>
            <TabsTrigger value='cards' aria-label='Cards' title='Cards'>
              <LayoutGrid />
            </TabsTrigger>
            <TabsTrigger value='list' aria-label='List' title='List'>
              <List />
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </CollectionToolbar>
      <QueryView query={query} what='The agent list'>
        {(claws) => <Agents claws={claws} search={search} view={view} />}
      </QueryView>
    </Page>
  )
}

function Agents({
  claws,
  search,
  view,
}: {
  claws: Claw[]
  search: string
  view: View
}) {
  if (claws.length === 0)
    return (
      <div className='rounded-xl border border-dashed p-8 text-center text-muted-foreground'>
        No agents yet. Create one, or ask your Arc Forge contact to add you.
      </div>
    )
  const shown = claws.filter((c) =>
    matches(search, c.label, c.name, new URL(c.url).host)
  )
  if (shown.length === 0) return <NoMatch search={search} />
  if (view === 'list') return <ClawTable claws={shown} />
  return (
    <div className='grid gap-4 sm:grid-cols-2 lg:grid-cols-3'>
      {shown.map((claw) => (
        <ClawCard key={claw.name} claw={claw} />
      ))}
    </div>
  )
}
