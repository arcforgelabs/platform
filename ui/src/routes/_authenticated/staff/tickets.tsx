import { createFileRoute } from '@tanstack/react-router'
import { StaffTicketsComingSoon } from '@/features/staff/tickets'

export const Route = createFileRoute('/_authenticated/staff/tickets')({
  component: StaffTicketsComingSoon,
})
