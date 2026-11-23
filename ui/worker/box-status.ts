// The online light for each box (docs/handover/box-telemetry.md). Every
// managed box (unless box_status: false) runs Alloy with status.alloy, which
// sends two series to our Grafana stack each minute: up (Alloy reports) and probe_success
// (the Gateway answers /healthz), both with collector="alloy-status" and the
// box id as label box. BOX_STATUS_READ holds a read token whose label policy
// shows only those series (tofu/grafana alloy.tf), placed by
// `platform-console box-status-values`.
//
// A box that reported in the last day and is quiet now is offline. A box that
// never reported has no status: the console shows it as unknown. Any error,
// or no token, gives no status at all, never a false offline.

export type BoxStatusEnv = {
  // JSON {"url","user","token"}: the stack's Prometheus query base.
  BOX_STATUS_READ?: string
}

type Read = { url: string; user: string; token: string }

// Now: the newest point in the last 3 minutes (status.alloy sends every
// 60 s). Seen: any point in the last day.
const NOW =
  'max by (box) (last_over_time(probe_success{collector="alloy-status"}[3m]))'
const SEEN = 'max by (box) (last_over_time(up{collector="alloy-status"}[1d]))'

function parseRead(raw: string | undefined): Read | null {
  if (!raw) return null
  try {
    const v = JSON.parse(raw) as Partial<Read>
    if (
      typeof v.url === 'string' &&
      /^https:\/\/[a-z0-9.-]+\/api\/prom$/.test(v.url) &&
      typeof v.user === 'string' &&
      typeof v.token === 'string'
    )
      return v as Read
  } catch {
    // A bad value gives no status, as no value does.
  }
  return null
}

async function query(
  read: Read,
  promql: string,
  fetcher: typeof fetch
): Promise<Map<string, number>> {
  const res = await fetcher(
    `${read.url}/api/v1/query?query=${encodeURIComponent(promql)}`,
    {
      headers: {
        authorization: `Basic ${btoa(`${read.user}:${read.token}`)}`,
        accept: 'application/json',
      },
      signal: AbortSignal.timeout(3000),
    }
  )
  if (!res.ok) throw new Error(`grafana ${res.status}`)
  const body = (await res.json()) as {
    data?: {
      result?: { metric?: { box?: string }; value?: [number, string] }[]
    }
  }
  const out = new Map<string, number>()
  for (const r of body.data?.result ?? []) {
    const box = r.metric?.box
    const value = Number(r.value?.[1])
    if (box && Number.isFinite(value)) out.set(box, value)
  }
  return out
}

// Box id -> 'online' | 'offline'. A box with no entry has no status.
export async function boxStatuses(
  env: BoxStatusEnv,
  boxes: string[],
  fetcher: typeof fetch = fetch
): Promise<Map<string, 'online' | 'offline'>> {
  const out = new Map<string, 'online' | 'offline'>()
  const read = parseRead(env.BOX_STATUS_READ)
  if (!read || boxes.length === 0) return out
  try {
    const [now, seen] = await Promise.all([
      query(read, NOW, fetcher),
      query(read, SEEN, fetcher),
    ])
    for (const box of boxes) {
      if (now.get(box) === 1) out.set(box, 'online')
      else if (now.has(box) || seen.has(box)) out.set(box, 'offline')
    }
  } catch {
    return new Map()
  }
  return out
}
