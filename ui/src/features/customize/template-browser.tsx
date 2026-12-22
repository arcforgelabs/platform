import { useState, useContext } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import {
  ArrowLeft,
  ArrowRight,
  ChevronRight,
  Search,
  LayoutTemplate,
  Plus,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useOrganisation } from '@/components/layout/use-organisation'
import { TemplateContext } from '../onboarding/template-draft'
import './template-browser.css'

type Entry = {
  id: string
  version: string
  name: string
  publisher: string
  summary: string
  icon?: string
  categories: string[]
}
type Release = Entry & {
  usable: boolean
  files?: number
  includes?: string[]
  soul?: string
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
    <section className='template-setup-page min-w-0'>
      <div className='mb-4 flex flex-wrap items-center gap-2'>
        {item ? (
          <Button variant='ghost' size='sm' onClick={() => open(undefined)}>
            <ArrowLeft /> Templates
          </Button>
        ) : (
          <h2 className='font-semibold'>Templates</h2>
        )}
        <div className='ms-auto flex flex-wrap gap-2'>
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
      </div>
      {item ? (
        <article className='space-y-5'>
          <div className='flex flex-wrap items-center gap-3'>
            <Icon item={item} />
            <div className='min-w-0'>
              <h2 className='text-xl font-semibold'>{item.name}</h2>
              <p className='text-sm text-muted-foreground'>
                {item.publisher} · v{item.version}
              </p>
            </div>
            {account && (
              <Button
                className='ms-auto'
                disabled={!release?.usable}
                onClick={() => resume(item)}
              >
                Use template <ArrowRight />
              </Button>
            )}
          </div>
          <p>{item.summary}</p>
          {detail.isError ? (
            <Button variant='outline' onClick={() => void detail.refetch()}>
              Retry loading release
            </Button>
          ) : !release ? (
            <p role='status'>Loading release details…</p>
          ) : (
            <>
              {!release.usable && (
                <p role='status'>This release is unavailable for setup.</p>
              )}
              {release.files !== undefined && (
                <p className='text-sm text-muted-foreground'>
                  {release.files} workspace files{' '}
                  {release.includes?.join(' · ')}
                </p>
              )}
              {release.soul && (
                <details className='rounded-xl border bg-card p-4'>
                  <summary className='cursor-pointer font-medium'>
                    Personality · SOUL.md
                  </summary>
                  <pre className='mt-4 text-sm wrap-anywhere whitespace-pre-wrap'>
                    {release.soul}
                  </pre>
                </details>
              )}
              <p className='text-sm text-muted-foreground'>
                Preview only. Your draft keeps the template name and artwork. No
                files or tools are installed.
              </p>
            </>
          )}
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
  )
}
