import { useState } from 'react'
import { Plus } from 'lucide-react'
import { useClaws } from '@/lib/api'
import { useCreateTicket } from '@/lib/support-api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetTrigger,
} from '@/components/ui/sheet'
import { Textarea } from '@/components/ui/textarea'

export function NewRequest() {
  const [open, setOpen] = useState(false)
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button>
          <Plus /> New request
        </Button>
      </SheetTrigger>
      <SheetContent className='w-full overflow-y-auto sm:max-w-md'>
        <SheetHeader>
          <SheetTitle>New support request</SheetTitle>
          <SheetDescription>
            Arc Forge support reads it and answers here. Do not enter passwords
            or keys.
          </SheetDescription>
        </SheetHeader>
        <div className='px-4 pb-4'>
          {open && <RequestForm done={() => setOpen(false)} />}
        </div>
      </SheetContent>
    </Sheet>
  )
}

function RequestForm({ done }: { done: () => void }) {
  const claws = useClaws()
  const create = useCreateTicket()
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [box, setBox] = useState('')
  const ready = title.trim() && body.trim()
  return (
    <form
      className='space-y-5'
      onSubmit={(e) => {
        e.preventDefault()
        create.mutate(
          { title: title.trim(), body: body.trim(), box: box || null },
          { onSuccess: done }
        )
      }}
    >
      <div className='space-y-2'>
        <Label htmlFor='support-title'>Short title</Label>
        <Input
          id='support-title'
          maxLength={120}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='support-details'>What went wrong?</Label>
        <Textarea
          id='support-details'
          maxLength={4000}
          rows={6}
          value={body}
          onChange={(e) => setBody(e.target.value)}
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='support-claw'>Agent</Label>
        <select
          id='support-claw'
          className='block w-full rounded-md border bg-background p-2'
          value={box}
          onChange={(e) => setBox(e.target.value)}
        >
          <option value=''>Not about one agent</option>
          {(claws.data ?? []).map((c) => (
            <option key={c.name} value={c.name}>
              {c.label}
            </option>
          ))}
        </select>
      </div>
      {create.error && (
        <p role='alert' className='text-sm text-destructive'>
          {create.error.message}
        </p>
      )}
      <Button
        type='submit'
        className='w-full'
        disabled={!ready || create.isPending}
      >
        {create.isPending ? 'Please wait' : 'Send request'}
      </Button>
    </form>
  )
}
