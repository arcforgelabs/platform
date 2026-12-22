import { createFileRoute } from '@tanstack/react-router'
import { SystemsWorkspace } from '@/features/gateways/inventory'

export const Route = createFileRoute('/_authenticated/systems')({
  component: SystemsWorkspace,
})
