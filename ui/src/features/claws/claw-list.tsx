import { type Claw } from '@/lib/api'
import { ClawCard } from './claw-card'

export function ClawList({ claws }: { claws: Claw[] }) {
  return (
    <ul aria-label='Agents' className='space-y-3'>
      {claws.map((claw) => (
        <li key={claw.name}>
          <ClawCard claw={claw} layout='row' />
        </li>
      ))}
    </ul>
  )
}
