import { useState } from 'react'
import {
  HIGH_OUTCOME_UNKNOWN,
  useSetSupport,
  useSupportList,
} from '@/lib/staff-api'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { QueryView } from '@/components/page'
import { ActionError } from './accounts'

// Staff admins only: who on the staff roster is Support. Support may read
// accounts and invite people; it gets no box of ours (worker/staff.ts).
export function SupportPeople() {
  const list = useSupportList()
  const set = useSetSupport()
  const [error, setError] = useState('')
  return (
    <section className='space-y-2'>
      <h2 className='text-lg font-semibold'>Support people</h2>
      <QueryView query={list} what='The staff list'>
        {(staff) => (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Email</TableHead>
                <TableHead>Role</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {staff.map((p) => (
                <TableRow key={p.uid}>
                  <TableCell>{p.name}</TableCell>
                  <TableCell>{p.email}</TableCell>
                  <TableCell>
                    {p.admin ? 'Admin' : p.support ? 'Support' : 'No role'}
                  </TableCell>
                  <TableCell>
                    {!p.admin && (
                      <Button
                        size='sm'
                        variant='outline'
                        disabled={
                          set.isPending || error === HIGH_OUTCOME_UNKNOWN
                        }
                        onClick={() => {
                          setError('')
                          set.mutate(
                            { uid: p.uid, on: !p.support },
                            { onError: (e) => setError(e.message) }
                          )
                        }}
                      >
                        {p.support ? 'Take Support' : 'Make Support'}
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </QueryView>
      <ActionError error={error} />
    </section>
  )
}
