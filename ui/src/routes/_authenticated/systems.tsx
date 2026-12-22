import { createFileRoute } from '@tanstack/react-router'
import { SystemsWorkspace } from '@/features/gateways/workspaces'

export const Route = createFileRoute('/_authenticated/systems')({
  component: SystemsWorkspace,
})
