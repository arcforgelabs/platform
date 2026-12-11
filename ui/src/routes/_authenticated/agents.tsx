import { createFileRoute } from '@tanstack/react-router'
import { Claws } from '@/features/claws'

export const Route = createFileRoute('/_authenticated/agents')({
  validateSearch: (
    s: Record<string, unknown>
  ): { backup?: string; tool?: 'import'; undo?: string } =>
    s.tool === 'import'
      ? { tool: 'import' }
      : typeof s.backup === 'string' && s.backup
        ? { backup: s.backup }
        : typeof s.undo === 'string' &&
            /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(s.undo)
          ? { undo: s.undo }
          : {},
  component: Claws,
})
