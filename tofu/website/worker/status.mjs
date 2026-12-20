// Standalone public Worker. Only fixed public panels, no private Grafana access.
const host = 'status.arcforge.au'
const dashboard = 'https://arcforgelabs.grafana.net/api/public/dashboards/6e282bac1a9344dfb6b831403c29ad79'
const day = 86400000
const services = [
  ['Website', 2, 3],
  ['Domain nameservers', 4, 5],
  ['Console', 7, 8],
  ['Sign-in', 9, 10],
]

async function panel(id, now, history) {
  const response = await fetch(`${dashboard}/panels/${id}/query`, {
    method: 'POST',
    // Workers supports manual redirects at this compatibility date. Reject
    // the returned 3xx below without forwarding requests to another host.
    redirect: 'manual',
    signal: AbortSignal.timeout(6000),
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      timeRange: { from: String(now - (history ? 31 * day : 900000)), to: String(now) },
      intervalMs: history ? day : 60000,
      maxDataPoints: 32,
    }),
  })
  if (!response.ok) throw Error('Grafana unavailable')
  const result = (await response.json()).results.A
  if (result.error || result.frames.length !== 1) throw Error('Unexpected panel')
  const [times, values] = result.frames[0].data.values
  if (!Array.isArray(values) || !Array.isArray(times) || times.length !== values.length) throw Error('Invalid frame')
  if (!history) {
    // Grafana applies a 12-minute freshness limit to the underlying probe.
    if (times.length !== 1 || !Number.isFinite(times[0]) || Math.abs(times[0] - now) > 120000) return -1
    return [0, 1].includes(values[0]) ? values[0] : -1
  }
  // Only samples ending at UTC midnight represent completed calendar days.
  const end = Math.floor(now / day) * day
  return Array.from({ length: 30 }, (_, i) => {
    const v = values[times.indexOf(end - (29 - i) * day)]
    return Number.isFinite(v) && v >= 0 && v <= 100 ? v : -1
  })
}

async function readings(history, now, ctx) {
  const key = new Request(`https://${host}/_cache/${history ? Math.floor(now / day) : 'current'}`)
  const cache = caches.default
  const hit = await cache.match(key).catch(() => null)
  if (hit) return hit.json()
  const results = await Promise.allSettled(services.map(s => panel(s[history ? 2 : 1], now, history)))
  const data = results.map(r => r.status === 'fulfilled' ? r.value : history ? Array(30).fill(-1) : -1)
  // Cloudflare caches per location. Retry upstream errors sooner.
  const ttl = results.some(r => r.status === 'rejected') ? 60 : history ? 3600 : 300
  ctx.waitUntil(cache.put(key, Response.json({ now, data }, {
    headers: { 'Cache-Control': 'public, max-age=' + ttl },
  })).catch(() => {}))
  return { now, data }
}

// Outlined Arc Forge wordmark from ui/src/components/arc-forge-wordmark.tsx.
const logo = `<svg width="98" height="30" viewBox="0 0 2004 621" fill="currentColor" role="img" aria-label="Arc Forge">
<path d="M 302.5 0 L 325 37.5 L 329 42.5 L 342 65.5 L 346 70.5 L 356 88.5 L 360 93.5 L 373 116.5 L 377 121.5 L 390 144.5 L 394 149.5 L 407 172.5 L 411 177.5 L 420 192.5 L 422 198 L 326.5 198 L 325 196.5 L 306.5 172 L 266 239.5 L 264 244.5 L 256 256.5 L 254 261.5 L 243 278.5 L 241 283.5 L 233 295.5 L 231 300.5 L 223 312.5 L 221 317.5 L 213 329.5 L 211 334.5 L 200 351.5 L 198 356.5 L 190 368.5 L 188 373.5 L 180 385.5 L 178 390.5 L 167 407.5 L 165 412.5 L 147 441.5 L 135 463.5 L 124 480.5 L 122 485.5 L 104 514.5 L 102 519.5 L 96.5 527 L 0 526.5 L 9 512.5 L 35 465.5 L 40 458.5 L 66 411.5 L 71 404.5 L 97 357.5 L 102 350.5 L 128 303.5 L 133 296.5 L 159 249.5 L 164 242.5 L 166 237.5 L 168 235.5 L 170 230.5 L 172 228.5 L 174 223.5 L 192 193.5 L 194 188.5 L 199 181.5 L 201 176.5 L 203 174.5 L 205 169.5 L 207 167.5 L 209 162.5 L 230 127.5 L 232 122.5 L 234 120.5 L 236 115.5 L 238 113.5 L 240 108.5 L 242 106.5 L 244 101.5 L 261 73.5 L 263 68.5 L 265 66.5 L 267 61.5 L 269 59.5 L 271 54.5 L 273 52.5 L 275 47.5 L 277 45.5 L 279 40.5 L 281 38.5 L 283 33.5 L 292 19.5 L 302.5 0 Z"/>
<path d="M 321.5 247 L 596.5 247 Q 597.3 246.8 597 249.5 L 570 290.5 L 562 304.5 L 554 315.5 L 553 318.5 L 548.5 324 L 295.5 324 L 294.5 325 L 276 325 L 276 322.5 L 321.5 247 Z"/>
<path d="M 246.5 375 L 492 375.5 L 436.5 448 L 400.5 448 L 399.5 447 L 375.5 447 L 374 448.5 L 374 522.5 L 373 525.5 L 300 618.5 L 300 620 L 298 619.5 L 298 477.5 Q 300 476.5 298 475.5 L 298 466.5 Q 296.3 465.8 297 462.5 L 290 446.5 L 267 410.5 L 252 384.5 L 248 379.5 L 246 375.5 L 246.5 375 Z"/>
<path d="M609 132.4V198H570.5V148.5L553.5 122.2H491.9V198H453.4V0H577.6L607.8 46.7V90.5L588.6 110ZM491.9 90.5H560L569.9 75.2V47.5L560 32.2H491.9ZM647.1 147.7V50.3L679.7 0H776.4L808.4 49.5V62.2H769.9V53.5L756.6 32.8H700L685.6 55.2V142.8L700 165.2H756.6L769.9 144.5V135.8H808.4V148.5L776.4 198H679.7Z"/>
<path d="M604.3 525.2V341.8L665.6 247H857.4L918.7 341.8V525.2L857.4 620H665.6ZM819 558.2 846.2 516.1V350.9L819 308.8H704L676.8 350.9V516.1L704 558.2ZM1286.4 496.4V620H1213.9V526.8L1181.9 477.2H1065.8V620H993.3V247H1227.2L1284.2 334.9V417.5L1248 454.3ZM1065.8 417.5H1194.2L1212.8 388.7V336.5L1194.2 307.7H1065.8ZM1358.3 525.2V341.8L1419.6 247H1605L1665.2 340.2V364.2H1592.8V347.7L1567.7 308.8H1457.9L1430.8 350.9V516.1L1457.9 558.2H1568.8L1594.9 517.7V474H1515V412.2H1665.2V525.2L1603.9 620H1419.6ZM1734.5 247H2004.1V308.3H1807V402.6H1988.7V462.8H1807V558.7H2004.1V620H1734.5Z"/>
</svg>`

function render({ now, data }, history) {
  const overall = data.includes(0) ? 0 : data.includes(-1) ? -1 : 1
  const headline = { 1: 'All monitored services are up', 0: 'Some services are unavailable', '-1': 'Some checks are unavailable' }
  const state = v => v === 1 ? 'up' : v === 0 ? 'down' : 'unknown'
  const rows = services.map(([name], index) => {
    const bars = history.data[index].map((v, i) => {
      const date = new Date((Math.floor(history.now / day) - 30 + i) * day).toISOString().slice(0, 10)
      const [color, text] = v === 100 ? ['up', 'Passed'] : v === 0 ? ['down', 'Failed'] :
        v > 0 ? ['partial', 'Some failures'] : ['unknown', 'No data']
      return `<li class="${color}" title="${date} · ${text}" aria-label="${date} · ${text}"></li>`
    }).join('')
    const current = state(data[index])
    return `<section><h2><i class="${current}" aria-label="${current}" role="img"></i>${name}</h2><ol aria-label="${name}, last 30 days">${bars}</ol></section>`
  }).join('')
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="300"><title>Service status · Arc Forge</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#27272f;background:#fff;font:15px/1.5 system-ui,sans-serif}
main{max-width:700px;margin:clamp(24px,6vw,64px) auto;padding:0 20px}
header,h1,h2,footer,span{display:flex;align-items:center;gap:10px}
header,footer{justify-content:space-between;color:#61616c;font-size:13px}
svg{color:#292931}header span{border-left:3px solid #c84123;padding-left:10px}
h1{font-size:clamp(17px,4vw,21px);font-weight:600;border-radius:10px;padding:18px;margin:32px 0 20px;background:color-mix(in srgb,var(--c) 10%,white)}
.up{--c:#11ad80}.partial{--c:#efb216}.down{--c:#dc4343}.unknown{--c:#d9dbe2}
i,li{background:var(--c)}i{display:inline-block;width:10px;height:10px;border-radius:50%;flex:none}
article{border:1px solid #e4e4e9;border-radius:12px;overflow:hidden}
section,footer{padding:18px}section{border-bottom:1px solid #ededf1}
h2{margin:0;font-size:15px;font-weight:550}ol{display:flex;gap:clamp(2px,.6vw,4px);padding:0;list-style:none;margin:12px 0 0}
li{height:22px;flex:1;border-radius:2px}li:hover{outline:1px solid #333;outline-offset:1px}
footer{padding-block:12px}p,details{font-size:13px;color:#62626c}summary{cursor:pointer;color:#b3381d}
</style></head><body><main><header>${logo}<span>Service status</span></header>
<h1 class="${state(overall)}"><i></i>${headline[overall]}</h1>
<article>${rows}<footer>30 days ago<span>Yesterday · UTC</span></footer></article>
<p>Checked from Sydney every five minutes · Updated ${new Date(now).toISOString().slice(11,16)} UTC</p>
<details><summary>About these checks</summary><p>Green means all checks passed, yellow means some failed and red means all failed. Grey means too few results. Each bar covers one complete UTC day.</p><p>We check the website, domain nameservers, Console access screen and sign-in service. These checks don’t log in or test individual customer servers.</p></details></main></body></html>`
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url)
    if (url.host !== host || url.pathname !== '/') return new Response(null, { status: 404 })
    if (!['GET', 'HEAD'].includes(request.method)) return new Response(null, { status: 405, headers: { Allow: 'GET, HEAD' } })
    const headers = {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store',
      'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
      'Referrer-Policy': 'no-referrer',
      'X-Content-Type-Options': 'nosniff',
    }
    if (request.method === 'HEAD') return new Response(null, { headers })
    const now = Date.now()
    const [current, history] = await Promise.all([readings(false, now, ctx), readings(true, now, ctx)])
    return new Response(render(current, history), { headers })
  },
}
