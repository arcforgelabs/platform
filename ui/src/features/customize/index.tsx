import { useState } from 'react'
import { Link } from '@tanstack/react-router'
import {
  Plug,
  Sparkles,
  WandSparkles,
  LayoutTemplate,
  Settings2,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { FutureAction } from '@/components/future-action'
import type { readCustomize } from '../../../worker/customize/inventory'
import type { previewTemplate } from '../../../worker/customize/templates'
import './customize.css'

type Inventory = Extract<ReturnType<typeof readCustomize>, { ok: true }>
type Plan = Extract<Awaited<ReturnType<typeof previewTemplate>>, { ok: true }>
type Props = {
  accountId: string
  actorId: string
  grantRevision: string
  view: Inventory
  agentLabel: string
  computerLabel: string
  picker: React.ReactNode
  preview: (
    target: Inventory['target'],
    revision: string,
    file: File
  ) => Promise<Plan | null>
}
const sections = [
  ['Plugins', Plug],
  ['Skills', Sparkles],
  ['Skill workshop', WandSparkles],
  ['Templates', LayoutTemplate],
  ['Agent settings', Settings2],
] as const

// The shell unmounts this component while resolving a selection or on grant
// loss. Never carry pending previews or notes into a sibling or new revision.
export function CustomizePage(props: Props) {
  const { accountId, actorId, grantRevision, view } = props
  return (
    <Workspace
      key={JSON.stringify([
        accountId,
        actorId,
        grantRevision,
        view.target,
        view.profile?.revision,
      ])}
      {...props}
    />
  )
}

function Workspace({
  view,
  agentLabel,
  computerLabel,
  picker,
  preview,
  actorId,
  accountId,
}: Props) {
  const [section, select] = useState<string>('Plugins')
  const [notes, setNotes] = useState('')
  const [versions, save] = useState<string[]>([])
  const [plan, setPlan] = useState<Plan | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const [name, setName] = useState(view.profile?.data.name ?? '')
  const profile = view.profile
  const list = section === 'Plugins' ? view.plugins : view.skills
  async function inspect(file: File) {
    setPlan(null)
    setBusy(true)
    setError(false)
    try {
      if (
        !profile ||
        !view.canDraftName ||
        file.size > 16384 ||
        file.type !== 'application/json'
      )
        throw new Error()
      const result = await preview(view.target, profile.revision, file)
      if (
        !result ||
        result.accountId !== accountId ||
        result.actorId !== actorId ||
        result.expectedRevision !== profile.revision ||
        JSON.stringify(result.target) !== JSON.stringify(view.target)
      )
        throw new Error()
      setPlan(result)
    } catch {
      setError(true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className='customize-page mx-auto w-full max-w-5xl space-y-6 p-4'>
      <header className='flex items-center justify-between gap-4'>
        <div>
          <h1 className='text-2xl font-semibold'>Customize</h1>
          <p className='text-sm text-muted-foreground'>
            {agentLabel} · {computerLabel}
          </p>
        </div>
        {picker}
      </header>
      <div className='customize-layout grid gap-6'>
        <nav
          aria-label='Customize'
          className='flex gap-1 overflow-auto md:flex-col'
        >
          {sections.map(([label, Icon]) => (
            <Button
              key={label}
              variant={label === section ? 'secondary' : 'ghost'}
              aria-pressed={label === section}
              className='justify-start'
              onClick={() => select(label)}
            >
              <Icon />
              {label}
            </Button>
          ))}
        </nav>
        <section className='min-w-0 space-y-4'>
          <h2 className='text-lg font-semibold'>{section}</h2>
          {(section === 'Plugins' || section === 'Skills') && (
            <>
              <p>
                {section === 'Plugins'
                  ? 'Shared by all agents on this computer.'
                  : 'Available to the selected agent.'}
              </p>
              {!list ? (
                <p role='status'>
                  Inventory unavailable. Try again after the next sync.
                </p>
              ) : (
                <>
                  <p className='text-sm text-muted-foreground'>
                    {list.stale ? 'Out of date · ' : ''}Last sync{' '}
                    {new Date(list.observedAt).toLocaleString()}
                  </p>
                  {view.canDraftName && !list.stale && section === 'Skills' && (
                    <FutureAction>Manage skills</FutureAction>
                  )}
                  {list.data.length === 0 ? (
                    <p>
                      {list.stale
                        ? 'No entries in the last report.'
                        : 'No entries reported.'}
                    </p>
                  ) : (
                    <ul className='divide-y rounded-lg border'>
                      {list.data.map((item) => (
                        <li
                          key={item.id}
                          className='flex flex-wrap items-center justify-between gap-2 p-4'
                        >
                          <strong>{item.id}</strong>
                          <span>
                            {'eligible' in item
                              ? item.origin +
                                ' · ' +
                                (item.eligible ? 'Eligible' : 'Unavailable') +
                                ' · ' +
                                item.missingRequirements +
                                ' missing requirements'
                              : (item.bundled ? 'Bundled' : 'Installed') +
                                ' · ' +
                                item.status +
                                (item.restartRequired
                                  ? ' · Restart required'
                                  : '')}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </>
              )}
            </>
          )}
          {section === 'Skill workshop' && (
            <>
              <p>
                Private working notes for {agentLabel}. Versions stay in this
                tab until you leave, switch agents or reload. Keep credentials
                out of notes.
              </p>
              <textarea
                aria-label='Skill draft'
                className='customize-notes w-full rounded-lg border p-3'
                maxLength={8192}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
              <Button
                disabled={
                  !view.canDraftName ||
                  !notes.trim() ||
                  versions.length >= 20 ||
                  notes === versions[versions.length - 1]
                }
                onClick={() => save([...versions, notes])}
              >
                Save local version
              </Button>
              <div className='flex flex-wrap gap-2'>
                {versions.map((v, i) => (
                  <Button key={i} variant='outline' onClick={() => setNotes(v)}>
                    Restore version {i + 1}
                  </Button>
                ))}
              </div>
              {view.canDraftName && <FutureAction>Publish skill</FutureAction>}
            </>
          )}
          {section === 'Templates' && (
            <>
              <Button asChild variant='outline'>
                <Link to='/customize' search={{ section: 'templates' }}>
                  <LayoutTemplate />
                  Browse templates
                </Link>
              </Button>
              <label className='grid gap-2'>
                Preview profile for {agentLabel} (JSON, up to 16 KiB)
                <Input
                  type='file'
                  accept='application/json'
                  disabled={busy || !view.canDraftName}
                  onChange={(e) => {
                    const file = e.target.files?.[0]
                    e.target.value = ''
                    if (file) void inspect(file)
                  }}
                />
              </label>
              {busy && <p role='status'>Checking profile…</p>}
              {error && (
                <p role='alert'>
                  Could not validate this profile. Check the file and reload the
                  current agent.
                </p>
              )}
              {plan && view.canDraftName && (
                <>
                  <p>
                    Changes for {agentLabel} · revision {plan.expectedRevision}
                  </p>
                  <ul>
                    {plan.changes.map((c) => (
                      <li key={c.field}>
                        {c.field} · {JSON.stringify(c.before)} →{' '}
                        {JSON.stringify(c.after)}
                      </li>
                    ))}
                  </ul>
                  {plan.requiredPlugins.length > 0 && (
                    <p>
                      Shared plugins to review on {computerLabel} ·{' '}
                      {plan.requiredPlugins.join(', ')}. This could affect all
                      resident agents.
                    </p>
                  )}
                  {plan.unavailableSkills.length > 0 && (
                    <p>
                      Unavailable skills · {plan.unavailableSkills.join(', ')}
                    </p>
                  )}
                  {view.canDraftName && (
                    <FutureAction>Apply template</FutureAction>
                  )}
                </>
              )}
            </>
          )}
          {section === 'Agent settings' &&
            (!profile ? (
              <p>Profile unavailable.</p>
            ) : (
              <>
                <label className='grid gap-2'>
                  Agent name
                  <Input
                    value={name}
                    maxLength={64}
                    disabled={!view.canDraftName}
                    onChange={(e) => setName(e.target.value)}
                  />
                </label>
                {name !== profile.data.name && (
                  <p>
                    Unsaved draft · {profile.data.name} → {name}
                  </p>
                )}
                {view.canDraftName && (
                  <FutureAction>Publish changes</FutureAction>
                )}
                <h3>Inherited defaults</h3>
                <pre className='overflow-auto'>
                  {JSON.stringify(profile.data.defaults, null, 2) ??
                    'Unavailable'}
                </pre>
                <h3>Agent overrides</h3>
                <pre className='overflow-auto'>
                  {JSON.stringify(profile.data.overrides, null, 2) ??
                    'Unavailable'}
                </pre>
              </>
            ))}
        </section>
      </div>
    </main>
  )
}
