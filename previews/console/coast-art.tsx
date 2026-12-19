import { useEffect, useRef } from 'react'
import { cn } from '@/lib/utils'
import {
  COAST_CANVAS_HEIGHT,
  COAST_CANVAS_WIDTH,
  COAST_LOOP_MS,
  createCoastMotion,
} from './coast-motion'
import { type CoastOption } from './coast-plan-art'

export function CoastArt({
  option,
  active,
  label,
  className,
}: {
  option: CoastOption
  active: boolean
  label: string
  className?: string
}) {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    if (!canvas.current) return
    const motion = createCoastMotion(canvas.current, option)
    if (!motion) return
    const { draw, remix } = motion
    let take = 1
    draw(0, take)
    if (!active) return

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    let frame = 0
    let position = 0
    let previous: number | undefined
    let lastStep = -1

    function tick(now: number) {
      if (previous !== undefined) {
        const next = position + now - previous
        if (next >= COAST_LOOP_MS) take = remix(take)
        position = next % COAST_LOOP_MS
      }
      previous = now
      const step = Math.floor(position / 50)
      if (step !== lastStep) {
        lastStep = step
        draw(position, take)
      }
      frame = requestAnimationFrame(tick)
    }

    function resetTime() {
      previous = undefined
    }

    function updateMotionPreference() {
      cancelAnimationFrame(frame)
      resetTime()
      position = 0
      lastStep = -1
      if (reduced.matches) draw(0, take)
      else frame = requestAnimationFrame(tick)
    }

    reduced.addEventListener('change', updateMotionPreference)
    document.addEventListener('visibilitychange', resetTime)
    updateMotionPreference()
    return () => {
      cancelAnimationFrame(frame)
      reduced.removeEventListener('change', updateMotionPreference)
      document.removeEventListener('visibilitychange', resetTime)
    }
  }, [active, option])

  return (
    <canvas
      ref={canvas}
      data-coast-scene={option}
      role='img'
      aria-label={label}
      width={COAST_CANVAS_WIDTH}
      height={COAST_CANVAS_HEIGHT}
      className={cn(
        'block aspect-[12/5] h-auto w-full bg-[radial-gradient(ellipse_at_50%_97%,#2b2021,#191618_72%)] [image-rendering:pixelated]',
        className
      )}
    />
  )
}
