import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { extname, resolve, sep } from 'node:path'
import { chromium } from '@playwright/test'
import { Miniflare, Response, convertV4MiniflareOptions } from 'miniflare'

const consoleOrigin = 'http://127.0.0.1:4173'
const identityOrigin = 'http://127.0.0.1:8089'
const owner = 'release-test@example.test'
const outsider = 'other-test@example.test'
const password = 'release-only-local-password'
const account = { id: 'c7k2mq', name: 'Staging test account', role: 'owner' }
const inventory = consoleOrigin + '/api/accounts/' + account.id + '/boxes'
const bundle = process.argv[2]
assert.ok(bundle, 'Pass the extracted Console release bundle')
const boxId = process.env.STAGING_BOX_ID
assert.match(boxId ?? '', /^[a-f0-9]{64}$/, 'Pass the running Ubuntu container ID')
const boxHostname = `staging-${boxId.slice(0, 12)}.example.test`

const assetRoot = resolve(bundle, 'dist')
const contentTypes = {
  '.css': 'text/css',
  '.html': 'text/html',
  '.js': 'text/javascript',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.webmanifest': 'application/manifest+json',
  '.woff2': 'font/woff2',
}

async function serveAsset(request) {
  const path = decodeURIComponent(new URL(request.url).pathname)
  const file = resolve(assetRoot, extname(path) ? '.' + path : 'index.html')
  if (!file.startsWith(assetRoot + sep)) return new Response(null, { status: 404 })
  try {
    return new Response(await readFile(file), {
      headers: { 'content-type': contentTypes[extname(file)] || 'application/octet-stream' },
    })
  } catch (error) {
    if (error.code !== 'ENOENT') throw error
    return new Response(null, { status: 404 })
  }
}

const worker = new Miniflare(
  convertV4MiniflareOptions({
    host: '127.0.0.1',
    port: 4173,
    workers: [
      {
        name: 'release-staging',
        modules: [
          { type: 'ESModule', path: resolve(bundle, 'dist-worker/index.js') },
        ],
        modulesRoot: resolve(bundle, 'dist-worker'),
        compatibilityDate: '2026-10-01',
        compatibilityFlags: ['nodejs_compat'],
        serviceBindings: { ASSETS: serveAsset },
        kvNamespaces: ['CLAWS'],
        bindings: {
          CONSOLE_SIGNIN: 'on',
          CONSOLE_ORIGIN: consoleOrigin,
          KEYCLOAK_ISSUER: identityOrigin + '/realms/arcforge',
          KEYCLOAK_ADMIN_ORIGIN: identityOrigin,
          KEYCLOAK_CLIENT_ID: 'console-accounts',
          KEYCLOAK_CLIENT_SECRET: 'local-test-only-console-accounts',
          // Local Keycloak accepts the service account directly, without Access.
          KEYCLOAK_ACCESS_CLIENT_ID: 'local-only',
          KEYCLOAK_ACCESS_CLIENT_SECRET: 'local-only',
        },
        outboundService: async (request) => {
          if (new URL(request.url).origin !== identityOrigin) {
            return new Response('Outside the rehearsal', { status: 502 })
          }
          const response = await fetch(request.url, {
            method: request.method,
            headers: request.headers,
            body: request.body ? await request.arrayBuffer() : undefined,
            redirect: 'error',
          })
          return new Response(response.body, response)
        },
      },
    ],
  })
)

async function signIn(browser, email) {
  const context = await browser.newContext({ serviceWorkers: 'block' })
  await context.route('**/*', (route) => {
    const origin = new URL(route.request().url()).origin
    return origin === consoleOrigin || origin === identityOrigin
      ? route.continue()
      : route.abort()
  })
  assert.equal((await context.request.get(consoleOrigin + '/api/me')).status(), 401)
  const page = await context.newPage()
  page.on('response', (response) => {
    if (response.request().isNavigationRequest()) {
      const { origin, pathname, searchParams } = new URL(response.url())
      console.log(`Browser navigation: ${response.status()} ${origin}${pathname}`)
      const error = searchParams.get('error')
      if (error && /^[a-z_]{1,40}$/.test(error)) console.error(`OpenID Connect error: ${error}`)
    }
  })
  const loginPage = await page.goto(consoleOrigin + '/auth/sign-in?to=/')
  assert.equal(loginPage?.ok(), true, 'The Keycloak sign-in page must load')
  assert.equal(new URL(page.url()).origin, identityOrigin)
  await page.locator('#username').fill(email)
  // With organisations enabled, Keycloak can ask for the email first.
  if (!(await page.locator('#password').isVisible()))
    await page.locator('#kc-login').click()
  await page.locator('#password').fill(password)
  await page.locator('#kc-login').click()
  await page.waitForURL(consoleOrigin + '/')
  const me = await context.request.get(consoleOrigin + '/api/me')
  assert.equal(me.status(), 200)
  const person = await me.json()
  assert.equal(person.email, email)
  assert.equal(person.staff, false)
  const session = await context.request.get(consoleOrigin + '/api/session')
  assert.equal(session.status(), 200)
  const { leftSeconds } = await session.json()
  assert.ok(leftSeconds > 0 && leftSeconds <= 3600)
  return { page, request: context.request, person }
}

try {
  const claws = await worker.getKVNamespace('CLAWS')
  await claws.put(
    'claws',
    JSON.stringify([
      {
        name: 'b5t9k2',
        label: 'Disposable staging box',
        hostname: boxHostname,
        account: account.id,
      },
      {
        name: 'b5t9k3',
        label: 'Another test user’s box',
        hostname: 'another-box.example.test',
        emails: [outsider],
      },
    ])
  )
  const browser = await chromium.launch()
  try {
    const first = await signIn(browser, owner)
    assert.deepEqual(first.person.accounts, [account])
    const assignedBoxes = await first.request.get(inventory)
    assert.equal(assignedBoxes.status(), 200)
    const { boxes } = await assignedBoxes.json()
    assert.deepEqual(boxes.map((box) => box.id), ['b5t9k2'])
    assert.deepEqual(boxes[0].users, [
      { uid: first.person.uid, email: owner, level: 'administer' },
    ])
    const visible = await first.request.get(consoleOrigin + '/api/me/claws')
    assert.equal(visible.status(), 200)
    assert.deepEqual(
      (await visible.json()).claws.map(({ name, url, account }) => ({ name, url, account })),
      [{ name: 'b5t9k2', url: `https://${boxHostname}/`, account: account.id }]
    )
    const { page } = first
    await page.goto(consoleOrigin + '/agents')
    const assigned = page.getByRole('link', { name: 'Open Disposable staging box', exact: true })
    await assigned.waitFor({ timeout: 10000 })
    assert.equal(await assigned.getAttribute('href'), `https://${boxHostname}/`)
    assert.equal(await page.getByText('Another test user’s box', { exact: true }).count(), 0)
    assert.equal(await page.locator('a[href="https://another-box.example.test/"]').count(), 0)
    const other = await signIn(browser, outsider)
    assert.notEqual(first.person.uid, other.person.uid)
    assert.deepEqual(other.person.accounts, [])
    assert.equal((await other.request.get(inventory)).status(), 404)
    const legacy = await other.request.get(consoleOrigin + '/api/me/claws')
    assert.equal(legacy.status(), 200)
    assert.deepEqual((await legacy.json()).claws.map((box) => box.name), ['b5t9k3'])
    // A signed-in person without a membership starts with their organisation.
    const create = other.page.getByRole('button', { name: 'Create organisation', exact: true })
    await create.waitFor({ timeout: 10000 })
    assert.equal(await create.isDisabled(), true)
    await other.page.getByLabel('Organisation name').fill('New staging organisation')
    assert.equal(await create.isEnabled(), true)
    assert.equal(await other.page.getByRole('button', { name: 'Choose a plan' }).count(), 0)

    // Exercise the Worker's final cookie clearing step. Access runs outside this lab.
    await page.close()
    const signedOut = await first.request.get(consoleOrigin + '/auth/signed-out', {
      maxRedirects: 0,
    })
    assert.equal(signedOut.status(), 302)
    assert.equal((await first.request.get(inventory)).status(), 401)
    assert.equal((await other.request.get(consoleOrigin + '/api/session')).status(), 200)
    console.log('Keycloak sign-in, account inventory, cross-user denial and Console sign-out passed.')
  } finally {
    await browser.close()
  }
  if (process.argv.includes('--interactive')) {
    console.log(`Open ${consoleOrigin}/ in a fresh browser profile. Press Ctrl+C to stop.`)
    console.log(`Owner: ${owner} | No account: ${outsider} | Local password: ${password}`)
    await new Promise((resolve) => {
      process.once('SIGINT', resolve)
      process.once('SIGTERM', resolve)
    })
  }
} finally {
  await worker.dispose()
}
