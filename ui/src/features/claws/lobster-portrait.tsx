import { useEffect, useRef } from 'react'
import palettes from '../../../vendor/openclaw-lobsterdex/shell-colors.json'
import './lobster-portrait.css'

// One pattern and clock per grid. Only the visible rain needs to animate.
const rainStarts = new WeakMap<Element, number>()
const rain = Array.from({ length: 32 }, (_, i) => {
  const height = [4, 16, 27].includes(i) ? 104 : 35 + ((i * 43 + 17) % 66)
  return (
    <i
      key={i}
      style={
        {
          left: ((i + 0.5) / 32) * 100 + '%',
          '--rise': -height + '%',
          '--delay': ((i * 37) % 97) * 13 + 'ms',
          '--duration':
            Math.round(height * 1.18 * (12 + ((i * 7 + 1) % 13))) + 'ms',
          '--steps': Math.round(height / 4),
          '--trail': 20 + ((i * 17) % 31) + 'px',
          '--brightness': 0.32 + ((i * 13) % 40) / 100,
        } as React.CSSProperties
      }
    />
  )
})

function portraitStyle(key: string) {
  const motion: Record<string, string> = {
    balloon: 'balloon-float 2s alternate',
    ghost: 'balloon-float 2s alternate',
    cryptid: 'cryptid-sway 2.5s alternate',
    rubberduck: 'duck-bob 1.6s',
    plush: 'breathe 2s',
    selene: 'breathe 2s',
  }
  return {
    '--dex-shell':
      key === 'mood' ? '#7f77dd' : palettes[key as keyof typeof palettes],
    '--dex-motion': 'lobster-pet-' + (motion[key] ?? 'waddle 1.15s'),
  } as React.CSSProperties
}

export function LobsterPortrait({
  palette,
  small,
}: {
  palette: string
  small: boolean
}) {
  const portrait = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const stage = portrait.current!
    const card = stage.closest('[data-slot="card"]') ?? stage
    const grid = card.parentElement ?? card
    function syncRain() {
      const now = Number(document.timeline.currentTime ?? performance.now())
      const start = rainStarts.get(grid) ?? now
      rainStarts.set(grid, start)
      stage.style.setProperty('--rain-elapsed', now - start + 'ms')
    }
    card.addEventListener('pointerenter', syncRain)
    stage.addEventListener('focusin', syncRain)
    return () => {
      card.removeEventListener('pointerenter', syncRain)
      stage.removeEventListener('focusin', syncRain)
    }
  }, [])
  return (
    <div
      className='dex-stage'
      ref={portrait}
      style={portraitStyle(palette)}
      onPointerMove={(event) => {
        if (event.pointerType === 'touch') return
        const stage = event.currentTarget
        const bounds = stage.getBoundingClientRect()
        const x = (event.clientX - bounds.left) / bounds.width
        stage.style.setProperty('--dex-shift', (x - 0.5) * 24 + 'px')
      }}
      onPointerLeave={(event) =>
        event.currentTarget.style.removeProperty('--dex-shift')
      }
    >
      <div className='dex-rain' aria-hidden>
        {rain}
      </div>
      <span className={small ? 'dex-portrait size-14' : 'dex-portrait size-24'}>
        <img
          src={'/lobsterdex/' + palette + '.svg'}
          className='size-full object-contain'
          alt=''
        />
      </span>
    </div>
  )
}
