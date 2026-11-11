import { createFileRoute } from '@tanstack/react-router'
import { BackupPassphrase } from '@/features/backup'

export const Route = createFileRoute('/_authenticated/backup/$claw')({
  component: BackupPassphrase,
})
