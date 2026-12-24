// Opt-in local gateway transport. Production authorisation, wanted state,
// report validation and persistence run against the preview database.
import { createConnection } from 'node:net'
import { execFile } from 'node:child_process'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import seeds from './agent-avatars.json' with { type: 'json' }
import colors from '../../vendor/openclaw-lobsterdex/shell-colors.json' with { type: 'json' }
import { signedLab } from './agent-lab-signed.mjs'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const ownerOf = id => id === 'bst234' ? 'c235hc' : 'c7k2mq'
const hosts = new Map([
  ['bst234', 'bst234'],
  ['bbc123', 'bbc123'],
  ['bef456', 'bef456'],
  ['bnv789', 'bef456'],
])

// The combined Linux console runs unprivileged. Only the gateway bridge
// can launch the fixed, isolated OpenClaw clients.
function localBridge(input) {
  return new Promise((resolve, reject) => {
    const socket = createConnection('/run/arc-support-lab/agents.sock')
    let out = ''
    socket.setTimeout(30000, () => socket.destroy(new Error('Agent timeout')))
    socket.setEncoding('utf8')
    socket.on('error', reject)
    socket.on('data', (part) => {
      out += part
      if (out.length > 65536) socket.destroy(new Error('Oversized agent reply'))
    })
    socket.on('end', () => {
      try {
        resolve(JSON.parse(out))
      } catch {
        reject(new Error('Invalid gateway response'))
      }
    })
    socket.end(JSON.stringify(input))
  })
}

function gateway(input) {
  if (process.argv.includes('--full-lab')) return localBridge(input)
  return new Promise((resolve, reject) => {
    const windows = process.platform === 'win32'
    const child = execFile(
      windows ? 'wsl.exe' : 'bash',
      [
        ...(windows ? ['-d', 'Ubuntu', '--', 'bash'] : []),
        'scripts/agent-lab/client',
      ],
      { cwd: root, windowsHide: true, timeout: 30000, maxBuffer: 65536 },
      (error, out) => {
        if (error) return reject(new Error('Local gateway unavailable'))
        try {
          resolve(JSON.parse(out))
        } catch {
          reject(new Error('Invalid gateway response'))
        }
      }
    )
    child.stdin.on('error', reject)
    child.stdin.end(JSON.stringify(input) + '\n')
  })
}

function verified(id, row) {
  if (!row || !row.revision || typeof row.name !== 'string' || !row.name.trim())
    return false
  const port = id === 'bst234' ? 18953 : hosts.get(id) === 'bbc123' ? 18951 : 18952
  return (
    row.url ===
    'http://127.0.0.1:' + port + '/chat/' + (id === 'bnv789' ? id : 'main')
  )
}

export async function createAgentLab({
  load,
  data,
  pg,
  system,
  client = gateway,
}) {
  await pg.exec(
    'CREATE SCHEMA IF NOT EXISTS fixture; CREATE TABLE IF NOT EXISTS fixture.agent_avatar(agent text primary key, digest text not null, palette text)'
  )
  const { handleAppearance } = await load('routes/appearance')
  const { authorizeBox, HttpError } = await load('authz')
  const { readWanted, keepReport } = await load('connector/store')
  const { parseReport } = await load('connector/contract')
  // The real connector has one agent.name per box. Use a separate
  // synthetic slot for the linked agent while enforcing its host's grants.
  for (const id of hosts.keys()) {
    await pg.query(
      'INSERT INTO console.box_connectors(client_id,box_id,created_at) VALUES ($1,$2,$3) ON CONFLICT(box_id) DO NOTHING',
      ['agent-lab-' + id, id, Date.now()]
    )
  }
  function report(db, id, row, wanted) {
    const now = Date.now()
    const result =
      wanted?.fields['agent.name'] === row.name ? 'applied' : 'kept'
    return keepReport(
      db,
      id,
      parseReport({
        contract: 1,
        applied_version: wanted?.version ?? 0,
        fields: { 'agent.name': row.name },
        results: { 'agent.name': result },
        status: { openclaw: 'local', connector: 'lab', observed_at: now },
      }),
      now
    )
  }
  let busy = false
  return {
    async launch(id, all) {
      if (
        !hosts.has(id) ||
        !all.some(
          (a) =>
            a.id === id && a.account === ownerOf(id) && a.host === hosts.get(id)
        )
      )
        return new Response(null, { status: 404 })
      try {
        const target = new URL((await client({ agent: id, launch: true })).url)
        const params = new URLSearchParams(target.hash.slice(1))
        const port = id === 'bst234' ? 18953 : hosts.get(id) === 'bbc123' ? 18951 : 18952
        const upstream = id === 'bnv789' ? id : 'main'
        if (
          !params.get('bootstrapToken') ||
          params.get('gatewayUrl') !== 'ws://127.0.0.1:' + port ||
          target.href.split('#')[0] !==
            'http://127.0.0.1:' +
              port +
              '/chat?session=agent:' +
              upstream +
              ':main'
        )
          throw Error()
        return new Response(null, {
          status: 303,
          headers: {
            location: target.href,
            'cache-control': 'no-store',
            'referrer-policy': 'no-referrer',
          },
        })
      } catch {
        return new Response('Local gateway unavailable.', { status: 503 })
      }
    },
    async list(claws) {
      const rows = await client({}).catch(() => ({}))
      const avatars = (await pg.query('SELECT * FROM fixture.agent_avatar'))
        .rows
      return claws.map((c) => {
        if (c.account !== ownerOf(c.name) || !hosts.has(c.name)) return c
        const row = rows?.[c.name]
        const avatar = row?.avatar
        const saved =
          avatar &&
          avatars.find(
            (a) =>
              a.agent === c.name &&
              a.digest === createHash('sha256').update(avatar).digest('hex')
          )
        const illustration = saved ? saved.palette : Object.keys(seeds).find(key => seeds[key] === avatar)
        return verified(c.name, row)
          ? {
              ...c,
              label: row.name,
              appearance: {
                ...c.appearance,
                syncAvatar: true,
                ...(illustration
                  ? {
                      palette: illustration,
                      avatar: undefined,
                      illustration,
                    }
                  : avatar
                    ? { avatar }
                    : {}),
              },
              url: row.url,
              connection: 'connected',
              status: 'online',
              checks: [{ at: new Date().toISOString(), state: 'ok' }],
            }
          : { ...c, connection: 'stale', status: 'offline', checks: [] }
      })
    },
    async rename(request, ctx, all) {
      const id = /^\/api\/claws\/([a-z0-9]{6})\/(?:label|avatar)$/.exec(
        ctx.url.pathname
      )?.[1]
      const account = ownerOf(id)
      const agent = all.find(
        (a) =>
          a.id === id &&
          a.account === account &&
          hosts.has(id) &&
          hosts.get(id) === a.host
      )
      if (!agent)
        return Response.json({ error: 'Agent unavailable.' }, { status: 404 })
      if (busy)
        return Response.json(
          { error: 'Another profile change is in progress.' },
          { status: 409 }
        )
      busy = true
      try {
        const db = await data.forAccount(account)
        const connect = await signedLab({ load, system, client, accountId: account })
        const authorize = () =>
          authorizeBox(
            ctx.dir,
            ctx.identity,
            account,
            agent.host,
            'boxes.appearance.manage'
          )
        const session = await connect({
          id,
          host: agent.host,
          actorId: ctx.identity.uid,
          authorize,
          signal: request.signal,
        })
        const pending = await pg.query(
          `SELECT 1 FROM console.customize_operations
          WHERE account_id=$1 AND computer_id=$2 AND agent_id=$3
          AND stage IN ('queued','claimed','dispatched') LIMIT 1`,
          [account, agent.host, id]
        )
        if (pending.rows.length)
          return Response.json(
            { error: 'A previous profile change needs verification.' },
            { status: 409 }
          )
        if (ctx.url.pathname.endsWith('/avatar')) {
          const body = await request.json().catch(() => null)
          const { avatar, palette = null } = body ?? {}
          if (
            typeof avatar !== 'string' ||
            avatar.length > 16000 ||
            !/^data:image\/(png|webp|jpeg);base64,[A-Za-z0-9+/]+={0,2}$/.test(
              avatar
            ) ||
            (palette !== null &&
              (typeof palette !== 'string' ||
                !Object.hasOwn(colors, palette) ||
                ['ascii', 'pixel'].includes(palette)))
          )
            return Response.json(
              { error: 'Choose a valid avatar.' },
              { status: 400 }
            )
          const raw = avatar.split(',')[1],
            bytes = Buffer.from(raw, 'base64')
          if (
            bytes.length < 12 ||
            bytes.toString('base64') !== raw ||
            (avatar.startsWith('data:image/webp')
              ? bytes.toString('ascii', 0, 4) !== 'RIFF' ||
                bytes.toString('ascii', 8, 12) !== 'WEBP'
              : avatar.startsWith('data:image/png')
                ? !raw.startsWith('iVBORw0KGgo')
                : !raw.startsWith('/9j/'))
          )
            return Response.json({ error: 'Invalid image.' }, { status: 400 })
          await session.updateProfile(session.before.name, avatar)
          await pg.query(
            'INSERT INTO fixture.agent_avatar VALUES ($1,$2,$3) ON CONFLICT(agent) DO UPDATE SET digest=excluded.digest,palette=excluded.palette',
            [id, createHash('sha256').update(avatar).digest('hex'), palette]
          )
          return Response.json({ avatar, palette })
        }
        const before = session.before
        await report(db, id, before, await readWanted(db, id))
        const record = {
          name: id,
          account,
          hostname: id + '.example.test',
          label: agent.label,
        }
        const result = await handleAppearance(request, {
          ...ctx,
          connectorEnabled: true,
          claws: {
            get: async (key) =>
              key === 'claws' ? JSON.stringify([record]) : null,
          },
        })
        if (!result.ok) return result
        const saved = await result.json()
        const wanted = await readWanted(db, id)
        if (!saved.pending || wanted?.fields['agent.name'] !== saved.label)
          throw Error()
        const after = await session.updateProfile(saved.label)
        await report(db, id, after, wanted)
        return Response.json({ label: after.name, pending: false })
      } catch (e) {
        if (process.env.AGENT_LAB_DEBUG) console.error(e)
        if (e instanceof HttpError)
          return Response.json({ error: e.message }, { status: e.status })
        return Response.json(
          {
            error:
              'Could not confirm the profile change in OpenClaw. Refresh and try again.',
          },
          { status: 503 }
        )
      } finally {
        busy = false
      }
    },
  }
}
