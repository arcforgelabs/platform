import { useEffect, useState } from 'react'
import { Link, useParams } from '@tanstack/react-router'
import { Copy, Download, ExternalLink, KeyRound } from 'lucide-react'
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
  useEffect(() => () => setPassphrase(null), [])

  function make() {
    setPassphrase(makePassphrase())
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
            for this claw? Go to step 3 and use that one.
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
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>3. Put it in your claw</CardTitle>
          <CardDescription>
            A claw admin does this once. Do it again with the same passphrase
            after a rebuild. The claw tests the passphrase itself and starts
            backups only when it works.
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
