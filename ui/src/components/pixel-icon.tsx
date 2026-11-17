import { cn } from '@/lib/utils'

// A pixel-art icon made from a name, as the Blacksmith console's pixel
// tiles: a 5 by 5 grid, mirrored left to right, so each name gets its own
// stable mark. Pure: the same name always draws the same icon.
function hash(text: string) {
  let h = 2166136261
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

export function PixelIcon({
  name,
  className,
}: {
  name: string
  className?: string
}) {
  const bits = hash(name)
  const cells: { x: number; y: number }[] = []
  for (let y = 0; y < 5; y++)
    for (let x = 0; x < 3; x++) {
      if ((bits >>> (y * 3 + x)) & 1) {
        cells.push({ x, y })
        if (x < 2) cells.push({ x: 4 - x, y })
      }
    }
  return (
    <svg
      viewBox='-1 -1 7 7'
      aria-hidden
      className={cn('shrink-0', className)}
      shapeRendering='crispEdges'
    >
      {Array.from({ length: 25 }, (_, i) => (
        <rect
          key={`o${i}`}
          x={(i % 5) + 0.1}
          y={Math.floor(i / 5) + 0.1}
          width={0.8}
          height={0.8}
          className='fill-current opacity-15'
        />
      ))}
      {cells.map((c) => (
        <rect
          key={`${c.x}-${c.y}`}
          x={c.x + 0.1}
          y={c.y + 0.1}
          width={0.8}
          height={0.8}
          className='fill-current'
        />
      ))}
    </svg>
  )
}
