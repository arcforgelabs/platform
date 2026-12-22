import { createFileRoute } from '@tanstack/react-router'
import { CustomizeWorkspace } from '@/features/gateways/workspaces'

export const Route = createFileRoute('/_authenticated/customize')({
  component: CustomizeWorkspace,
})
