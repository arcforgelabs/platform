import { type Claw } from '@/lib/api'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { ClawActions, ClawStatus } from './claw-card'

// The list view: one row per agent, the address in mono to read or copy.
export function ClawTable({ claws }: { claws: Claw[] }) {
  return (
    <div className='rounded-xl border bg-card'>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className='ps-4'>Agent</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className='max-sm:hidden'>Version</TableHead>
            <TableHead className='pe-4 text-end'>
              <span className='sr-only'>Actions</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {claws.map((c) => (
            <TableRow key={c.name}>
              <TableCell className='ps-4'>
                <div className='font-medium'>{c.label}</div>
                <div className='font-mono text-xs text-muted-foreground'>
                  {new URL(c.url).host}
                </div>
              </TableCell>
              <TableCell>
                <ClawStatus claw={c} />
              </TableCell>
              <TableCell className='text-muted-foreground max-sm:hidden'>
                {c.version ?? '—'}
              </TableCell>
              <TableCell className='pe-4'>
                <div className='flex justify-end gap-2'>
                  <ClawActions claw={c} grow={false} />
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
