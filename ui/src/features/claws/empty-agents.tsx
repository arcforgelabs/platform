import { EmptyState } from '@/components/empty-state'

export function EmptyAgents() {
  return (
    <EmptyState shape='cards' title='No agents yet'>
      Create one, or ask your Arc Forge contact to add you.
    </EmptyState>
  )
}
