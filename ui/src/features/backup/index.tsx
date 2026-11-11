import { useEffect, useState } from 'react'
import { Link, useParams } from '@tanstack/react-router'
import { Check, Copy, Download, ExternalLink, KeyRound } from 'lucide-react'
import { toast } from 'sonner'
import { type Claw, useClaws } from '@/lib/api'
import {
  makePassphrase,
  recoverySheet,
  secretsPageUrl,
  storeName,
} from '@/lib/backup-passphrase'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Page, QueryView } from '@/components/page'

// The customer holds the backup passphrase (Samuel, 11 Nov 2026). This page
// makes it in the browser and helps the customer keep it and put it in their
// claw. It never sends it anywhere and never stores it: it lives only in this
// page's memory and is gone when the page closes.
export function BackupPassphrase() {
  const { claw: name } = useParams({ from: '/_authenticated/backup/$claw' })
  const query = useClaws()
  return (
    <Page
      title='Backup passphrase'
      description='You keep it. Arc Forge does not keep a copy.'
    >
      <QueryView query={query} what='The claw list'>
        {(claws) => {
          const claw = claws.find((c) => c.name === name)
          return claw ? (
            <Steps claw={claw} />
          ) : (
            <div className='rounded-xl border border-dashed p-8 text-center text-muted-foreground'>
              No claw with this name. <Link to='/'>Go to your claws</Link>.
            </div>
          )
        }}
      </QueryView>
    </Page>
  )
}

function copy(text: string, what: string) {
  navigator.clipboard.writeText(text).then(
    () => toast.success(`${what} copied`),
    () =>
      toast.error(
        `Could not copy. Select the ${what.toLowerCase()} and copy it.`
      )
  )
}

function Steps({ claw }: { claw: Claw }) {
  const host = new URL(claw.url).host
  const [passphrase, setPassphrase] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [check, setCheck] = useState('')
  useEffect(() => () => setPassphrase(null), [])

  const lastGroup = passphrase?.split('-').slice(-1)[0] ?? ''
  const checked =
    passphrase !== null && saved && check.trim().toUpperCase() === lastGroup

  function make() {
    setPassphrase(makePassphrase())
    setSaved(false)
    setCheck('')
  }

  function download() {
    if (!passphrase) return
    const date = new Date().toISOString().slice(0, 10)
    const blob = new Blob(
      [recoverySheet({ label: claw.label, host, passphrase, date })],
      { type: 'text/plain' }
    )
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${claw.name}-backup-passphrase.txt`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className='grid max-w-3xl gap-4'>
      <Alert>
        <KeyRound />
        <AlertTitle>Why you need it</AlertTitle>
        <AlertDescription>
          Your claw {claw.label} saves an encrypted backup every 6 hours. Only
          this passphrase opens the backups. If the claw is rebuilt, you give it
          the same passphrase, and your data comes back. If you lose it, nobody
          can open the backups, and Arc Forge cannot help.
        </AlertDescription>
      </Alert>

      <Card>
        <CardHeader>
          <CardTitle>1. Make the passphrase</CardTitle>
          <CardDescription>
            Your browser makes it. It does not go to Arc Forge. Already have one
            for this claw? Go to step 4 and use that one.
          </CardDescription>
        </CardHeader>
        <CardContent className='grid gap-3'>
          {passphrase ? (
            <output
              aria-label='Your backup passphrase'
              className='rounded-md border bg-muted px-3 py-2 font-mono text-base break-all select-all'
            >
              {passphrase}
            </output>
          ) : null}
          <div className='flex flex-wrap gap-2'>
            <Button variant={passphrase ? 'outline' : 'default'} onClick={make}>
              {passphrase ? 'Make a new one' : 'Make a passphrase'}
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card aria-disabled={!passphrase}>
        <CardHeader>
          <CardTitle>2. Save it</CardTitle>
          <CardDescription>
            Put it in your password manager, or print the sheet and keep it in a
            safe place.
          </CardDescription>
        </CardHeader>
        <CardContent className='grid gap-3'>
          <div className='flex flex-wrap gap-2'>
            <Button
              variant='outline'
              disabled={!passphrase}
              onClick={() => passphrase && copy(passphrase, 'Passphrase')}
            >
              <Copy /> Copy passphrase
            </Button>
            <Button variant='outline' disabled={!passphrase} onClick={download}>
              <Download /> Download sheet
            </Button>
          </div>
          <div className='flex items-center gap-2'>
            <Checkbox
              id='saved'
              disabled={!passphrase}
              checked={saved}
              onCheckedChange={(v) => setSaved(v === true)}
            />
            <Label htmlFor='saved'>I saved it in a safe place</Label>
          </div>
        </CardContent>
      </Card>

      <Card aria-disabled={!saved}>
        <CardHeader>
          <CardTitle>3. Check it</CardTitle>
          <CardDescription>
            Type the last 5 characters from your saved copy, not from this page.
          </CardDescription>
        </CardHeader>
        <CardContent className='grid max-w-xs gap-2'>
          <Label htmlFor='check'>Last 5 characters</Label>
          <Input
            id='check'
            autoComplete='off'
            spellCheck={false}
            disabled={!saved}
            value={check}
            onChange={(e) => setCheck(e.target.value)}
            className='font-mono uppercase'
          />
          {checked && (
            <p className='flex items-center gap-1 text-sm text-emerald-600'>
              <Check className='size-4' /> Correct
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>4. Put it in your claw</CardTitle>
          <CardDescription>
            A claw admin does this once. Do it again with the same passphrase
            after a rebuild.
          </CardDescription>
        </CardHeader>
        <CardContent className='grid gap-3'>
          <ol className='list-decimal space-y-1 ps-5 text-sm'>
            <li>Open Secrets in your claw (button below).</li>
            <li>
              Add a secret with the name{' '}
              <code className='font-mono'>{storeName}</code>.
            </li>
            <li>
              Set the kind to protected secret. Paste the passphrase. Save.
            </li>
          </ol>
          <p className='text-sm text-muted-foreground'>
            The claw cannot show it again, and its agent cannot read it. Backups
            start by themselves within 5 minutes.
          </p>
          <div className='flex flex-wrap gap-2'>
            <Button variant='outline' onClick={() => copy(storeName, 'Name')}>
              <Copy /> Copy name
            </Button>
            {passphrase && (
              <Button
                variant='outline'
                disabled={!checked}
                onClick={() => copy(passphrase, 'Passphrase')}
              >
                <Copy /> Copy passphrase
              </Button>
            )}
            <Button asChild>
              <a
                href={secretsPageUrl(claw.url)}
                target='_blank'
                rel='noopener noreferrer'
              >
                Open Secrets in {claw.label} <ExternalLink />
              </a>
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
