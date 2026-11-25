import { EmptyState } from '@/components/empty-state'

// The Agents page with no agents: faded shapes of the cards to come, with no borders, each
// with a faint pixel item, and a pixel OpenClaw lobster asleep in the middle (Samuel,
// 24 Nov 2026: faded, playful, no engine noise). Decoration is hidden from
// screen readers; the words carry it.
// The OpenClaw lobster in our pixel style: raised claws, eyes, legs, tail.
const lobster = [
  '.##......##.',
  '#..#....#..#',
  '#.##....##.#',
  '.##......##.',
  '..#.#..#.#..',
  '...######...',
  '..#.####.#..',
  '...######...',
  '..#.####.#..',
  '....####....',
  '....####....',
  '...##..##...',
]

export function EmptyAgents() {
  return (
    <EmptyState art={lobster} shape='cards' title='No agents yet'>
      Create one, or ask your Arc Forge contact to add you.
    </EmptyState>
  )
}
