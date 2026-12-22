import { useState, useContext } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import {
  ArrowLeft,
  ChevronDown,
  FileText,
  Package,
  ArrowRight,
  ChevronRight,
  Search,
  LayoutTemplate,
  Plus,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useOrganisation } from '@/components/layout/use-organisation'
import { OpenClawMark } from '@/components/openclaw-mark'
import { Page } from '@/components/page'
import { TemplateContext } from '../onboarding/template-draft'
import './template-browser.css'

type Entry = {
  id: string
  version: string
  name: string
  publisher: string
  downloads?: number
  updatedAt?: number
  summary: string
  icon?: string
  categories: string[]
}
type Release = Entry & {
  usable: boolean
  files?: number
  includes?: string[]
  soul?: string
  dependencies?: { kind: string; label: string; version?: string }[]
}
const categories = [
  'Engineering',
  'Operations',
  'Household',
  'Entertainment',
  'Travel',
  'Productivity',
  'Research',
  'Health',
  'Sales',
  'Product',
  'Other',
]
const endpoint = '/api/preview/clawhub-templates'
async function read<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error('Unavailable')
  return res.json()
}
function Icon({ item }: { item: Entry }) {
  const [failed, fail] = useState(false)
  return (
    <span className='template-icon'>
      {!failed &&
      item.icon?.match(
        /^\/api\/preview\/clawhub-template-icons\/[a-f0-9]{64}$/
      ) ? (
        <img alt='' src={item.icon} onError={() => fail(true)} />
      ) : (
        <LayoutTemplate />
      )}
    </span>
  )
}
export function TemplateBrowser() {
  const { draft, save } = useContext(TemplateContext)
  const { active } = useOrganisation()
  const account =
    active?.role === 'owner' && (!draft || draft.account === active.id)
      ? active
      : undefined
  const navigate = useNavigate()
  const [category, filter] = useState('All')
  const [query, search] = useState('')
  const [item, open] = useState<Entry>()
  const catalog = useQuery({
    queryKey: ['official-templates'],
    queryFn: async () =>
      (await read<{ templates: Entry[] }>(endpoint)).templates,
    retry: false,
    staleTime: 300000,
  })
  const detail = useQuery({
    queryKey: ['official-template', item],
    enabled: !!item,
    retry: false,
    queryFn: async () => {
      if (!item) throw new Error()
      const { template } = await read<{ template: Release }>(
        endpoint +
          '?' +
          new URLSearchParams({ id: item.id, version: item.version })
      )
      if (template.id !== item.id || template.version !== item.version)
        throw new Error()
      return template
    },
  })
  function resume(selected?: Entry, reset = false) {
    if (!account) return
    const identity = draft?.identity ?? { name: '', avatar: '' }
    save({
      account: account.id,
      review: draft?.review,
      identity: selected
        ? {
            name: identity.name.trim() || selected.name.slice(0, 40),
            avatar:
              identity.avatar ||
              (selected.icon?.match(
                /^\/api\/preview\/clawhub-template-icons\/[a-f0-9]{64}$/
              )
                ? selected.icon
                : ''),
            template: selected.name,
          }
        : reset
          ? { ...identity, template: undefined }
          : identity,
    })
    void navigate({
      to: '/create-agent',
      search: { account: account.id },
      replace: true,
    })
  }
  const release = detail.data
  const groups = categories
    .map((label) => ({
      label,
      items: (catalog.data ?? []).filter((t) =>
        label === 'Other'
          ? !t.categories.some((c) =>
              categories.includes(c.charAt(0).toUpperCase() + c.slice(1))
            )
          : t.categories.includes(label.toLowerCase())
      ),
    }))
    .filter((g) => g.items.length)
  const results = groups
    .filter((g) => category === 'All' || category === g.label)
    .map((g) => ({
      ...g,
      items: g.items.filter((t) =>
        [t.name, t.publisher, t.summary, ...t.categories]
          .join(' ')
          .toLowerCase()
          .includes(query.toLowerCase().trim())
      ),
    }))
    .filter((g) => g.items.length)
  return (
    <Page
      title='Customize'
      titleContext={
        <>
          <ChevronRight className='size-4 text-muted-foreground max-md:hidden' />
          {item ? (
            <Button
              variant='ghost'
              size='sm'
              className='px-0 text-muted-foreground hover:bg-transparent'
              onClick={() => open(undefined)}
            >
              <ArrowLeft className='md:hidden' />
              Templates
            </Button>
          ) : (
            <span className='text-sm font-medium'>Templates</span>
          )}
        </>
      }
      actions={
        <div className='flex flex-wrap gap-2'>
          {draft ? (
            <Button
              variant='ghost'
              size='sm'
              disabled={!account}
              onClick={() => resume()}
            >
              <ArrowLeft /> Back to draft
            </Button>
          ) : (
            <Link
              className='self-center text-sm text-muted-foreground hover:text-foreground'
              to='/customize'
            >
              All tools
            </Link>
          )}
          {!item && account && (
            <Button
              variant='outline'
              size='sm'
              onClick={() => resume(undefined, true)}
            >
              <Plus /> Default agent
            </Button>
          )}
        </div>
      }
    >
      <section className='template-setup-page min-w-0'>
        {item ? (
          <article className='template-detail'>
            <header className='flex flex-wrap items-center gap-4 border-b py-5'>
              <Icon item={item} />
              <div className='min-w-0 flex-1 basis-40'>
                <h2 className='text-2xl font-semibold tracking-tight text-strong'>
                  {item.name}
                </h2>
                <div className='mt-1 flex items-center gap-1.5 text-sm text-muted-foreground'>
                  <OpenClawMark outline className='size-4' />
                  {item.publisher}
                </div>
              </div>
              {account && (
                <Button
                  className='max-sm:w-full'
                  disabled={!release?.usable}
                  onClick={() => resume(item)}
                >
                  Use template <ArrowRight />
                </Button>
              )}
            </header>
            <div className='grid items-start gap-7 pt-6 lg:grid-cols-[minmax(0,1fr)_16rem]'>
              <div className='min-w-0 space-y-6'>
                <p className='max-w-prose leading-relaxed'>{item.summary}</p>
                {detail.isError ? (
                  <Button
                    variant='outline'
                    onClick={() => void detail.refetch()}
                  >
                    Retry loading release
                  </Button>
                ) : !release ? (
                  <p role='status'>Loading release details…</p>
                ) : (
                  <>
                    {!release.usable && (
                      <p role='status'>
                        This release is unavailable for setup.
                      </p>
                    )}
                    {release.soul && (
                      <Personality text={release.soul} summary={item.summary} />
                    )}
                    {!!release.dependencies?.length && (
                      <section>
                        <h3 className='mb-3 font-medium'>Included tools</h3>
                        <ul className='divide-y rounded-xl border bg-card'>
                          {release.dependencies.map((tool, i) => (
                            <li
                              key={i}
                              className='flex items-center gap-3 px-4 py-3 text-sm'
                            >
                              <Package className='size-4 shrink-0 text-muted-foreground' />
                              <span className='min-w-0 wrap-anywhere'>
                                {tool.label}
                              </span>
                              <span className='ms-auto text-xs text-muted-foreground capitalize'>
                                {tool.kind} {tool.version}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </section>
                    )}
                  </>
                )}
              </div>
              <aside className='min-w-0 space-y-4'>
                <section className='rounded-xl border bg-card px-4'>
                  <h3 className='pt-4 pb-1 font-medium'>Template details</h3>
                  <dl className='divide-y text-sm'>
                    {[
                      ['Version', item.version],
                      ['Category', item.categories.join(', ')],
                      [
                        'Updated',
                        item.updatedAt
                          ? new Date(item.updatedAt).toLocaleDateString(
                              'en-AU',
                              {
                                day: 'numeric',
                                month: 'short',
                                year: 'numeric',
                              }
                            )
                          : null,
                      ],
                      ['Downloads', item.downloads?.toLocaleString('en-AU')],
                      ['Workspace files', release?.files],
                      ['Includes', release?.includes?.join(' · ')],
                    ].map(([label, value]) =>
                      value != null && value !== '' ? (
                        <div
                          key={label}
                          className='flex justify-between gap-2 py-3'
                        >
                          <dt className='text-muted-foreground'>{label}</dt>
                          <dd className='text-right capitalize tabular-nums'>
                            {value}
                          </dd>
                        </div>
                      ) : null
                    )}
                  </dl>
                </section>
                <p className='px-1 text-xs leading-relaxed text-muted-foreground'>
                  <strong className='font-medium text-foreground'>
                    Preview only.
                  </strong>{' '}
                  Use the template name and artwork in your draft. Files and
                  tools won’t be installed.
                </p>
              </aside>
            </div>
          </article>
        ) : (
          <>
            <label className='relative block'>
              <Search className='absolute start-3 top-2.5 size-4 text-muted-foreground' />
              <Input
                type='search'
                aria-label='Search templates'
                placeholder='Search templates'
                className='ps-9'
                value={query}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <nav
              className='profile-catalog-chips mt-3'
              aria-label='Template categories'
            >
              {['All', ...groups.map((g) => g.label)].map((label) => (
                <button
                  key={label}
                  aria-pressed={category === label}
                  onClick={() => filter(label)}
                >
                  {label}
                </button>
              ))}
            </nav>
            {catalog.isError ? (
              <p role='alert'>
                Could not load templates.{' '}
                <Button variant='ghost' onClick={() => void catalog.refetch()}>
                  Try again
                </Button>
              </p>
            ) : catalog.isPending ? (
              <p role='status'>Loading OpenClaw templates…</p>
            ) : !results.length ? (
              <p role='status'>No matching templates.</p>
            ) : (
              <div className='template-setup-catalog'>
                {results.map((g) => (
                  <section key={g.label} className='template-category'>
                    <h3>{g.label}</h3>
                    <ul className='template-catalog-list'>
                      {g.items.map((t) => (
                        <li key={t.id} className='min-w-0'>
                          <button
                            className='template-catalog-row'
                            onClick={() => open(t)}
                          >
                            <Icon item={t} />
                            <span className='template-row-body'>
                              <strong>{t.name}</strong>
                              <span className='template-byline'>
                                {t.publisher} · v{t.version}
                              </span>
                              <span className='truncate text-xs text-muted-foreground'>
                                {t.summary}
                              </span>
                            </span>
                            <ChevronRight />
                          </button>
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}
              </div>
            )}
          </>
        )}
      </section>
    </Page>
  )
}

function Personality({ text, summary }: { text: string; summary: string }) {
  const [expanded, toggle] = useState(false)
  // Render the document as text. Never load remote images or execute markup.
  const blocks = text
    .trim()
    .split(/\n\s*\n/)
    .filter(
      (b) =>
        !/^#\s/.test(b) && b.trim() !== summary && b.trim() !== '## Purpose'
    )
  const clipped = blocks.length > 3 || text.length > 600
  return (
    <section>
      <div className='mb-3 flex items-center justify-between'>
        <h3 className='font-medium'>Personality</h3>
        <span className='flex items-center gap-1.5 text-xs text-muted-foreground'>
          <FileText className='size-3.5' />
          SOUL.md
        </span>
      </div>
      <div className='overflow-hidden rounded-xl border bg-card'>
        <div
          className={
            clipped && !expanded
              ? 'max-h-56 overflow-hidden [mask-image:linear-gradient(black_75%,transparent)]'
              : ''
          }
        >
          <div className='space-y-3 p-5 text-sm leading-relaxed wrap-anywhere'>
            {blocks.map((b, i) =>
              b.startsWith('##') ? (
                <h4 key={i} className='font-semibold'>
                  {b.replace(/^#+\s*/, '')}
                </h4>
              ) : b.startsWith('- ') ? (
                <ul
                  key={i}
                  className='list-disc space-y-1 ps-5 marker:text-muted-foreground'
                >
                  {b
                    .slice(2)
                    .split(/\n- /)
                    .map((line, j) => (
                      <li key={j}>{line}</li>
                    ))}
                </ul>
              ) : (
                <p key={i} className='whitespace-pre-line'>
                  {b}
                </p>
              )
            )}
          </div>
        </div>
        {clipped && (
          <button
            className='flex w-full items-center justify-center gap-2 border-t p-3 text-sm text-muted-foreground hover:bg-muted hover:text-foreground'
            aria-expanded={expanded}
            onClick={() => toggle(!expanded)}
          >
            {expanded ? 'Show less' : 'Read more'}
            <ChevronDown
              className={expanded ? 'size-4 rotate-180' : 'size-4'}
            />
          </button>
        )}
      </div>
    </section>
  )
}
