// The staff step-up (staff.ts). A staff admin opens
//   GET /api/staff/high/ready?to=/staff
// in the browser. The step-up Access app in front of /api/staff/high asks
// for a fresh sign-in with a security key; then this route sends the person
// back to the console page. For 15 minutes after that, the page's big
// actions (POST and DELETE under /api/staff/high/) carry that app's token.
import { authorizeStaff } from '../staff'
import { json, type Route } from './context'

// A console page path only: never another site.
const BACK = /^\/[a-z0-9/-]{0,80}$/

export const handleStepUp: Route = async (request, ctx) => {
  if (ctx.url.pathname !== '/api/staff/high/ready') return null
  if (request.method !== 'GET') return json({ error: 'not found' }, 404)
  await authorizeStaff(
    ctx.dir,
    ctx.staffAccount,
    ctx.identity,
    'staff.boxes.build'
  )
  const to = ctx.url.searchParams.get('to') ?? ''
  return new Response(null, {
    status: 302,
    headers: {
      location: BACK.test(to) && !to.startsWith('//') ? to : '/staff',
      'cache-control': 'no-store',
    },
  })
}
