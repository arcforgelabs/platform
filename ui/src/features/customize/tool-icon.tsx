import { useState } from 'react'
import { CalendarDays, Sheet } from 'lucide-react'

const bundled: Record<string, string> = {
  GitHub: '/plugin-github.svg',
  Slack:
    '/api/preview/clawhub-tool-icons/9b924b2e23b26c76d90840eaa0cc856ccb79ccf486026fb882320e66de5adb4e',
}
export function ToolIcon({
  id,
  label,
  icon,
  large = false,
}: {
  id: string
  label: string
  icon?: string
  large?: boolean
}) {
  const src = icon ?? bundled[id]
  const [failed, setFailed] = useState<string>()
  const tile = large ? 'size-8 rounded-lg' : 'size-[18px] rounded-[5px]'
  const color =
    id === 'Sheets'
      ? 'bg-emerald-600 text-white'
      : id === 'Calendar'
        ? 'bg-blue-500 text-white'
        : 'bg-foreground/10 text-foreground'
  return (
    <span
      aria-hidden
      className={
        'grid shrink-0 place-items-center overflow-hidden ' + tile + ' ' + color
      }
    >
      {src && src !== failed ? (
        <img
          alt=''
          loading='lazy'
          className={
            'size-full object-contain ' +
            (id === 'GitHub' || id === 'Slack' ? 'bg-white p-[8%]' : '')
          }
          src={src}
          onError={() => setFailed(src)}
        />
      ) : id === 'Calendar' ? (
        <CalendarDays className='size-3/4' />
      ) : id === 'Sheets' ? (
        <Sheet className='size-3/4' />
      ) : id === 'Google Drive' ? (
        <svg viewBox='0 0 24 24' className='size-full bg-white p-[8%]'>
          <path fill='#0F9D58' d='M0 15 8 1h8L4 22z' />
          <path fill='#FFBA00' d='M8 1h8l8 14h-8z' />
          <path fill='#4285F4' d='M4 22l4-7h16l-4 7z' />
        </svg>
      ) : (
        <span className={large ? 'text-sm' : 'text-[11px]'}>
          {label.charAt(0).toUpperCase()}
        </span>
      )}
    </span>
  )
}
