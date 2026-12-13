import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { extname, resolve, sep } from 'node:path'
import { chromium } from '@playwright/test'
import { Miniflare, Response, convertV4MiniflareOptions } from 'miniflare'

const consoleOrigin = 'http://127.0.0.1:4173'
const identityOrigin = 'http://127.0.0.1:8089'
const email = 'release-test@example.test'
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
          // The public OIDC client uses PKCE. This binding seals Worker cookies.
          KEYCLOAK_CLIENT_SECRET: randomBytes(32).toString('hex'),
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

try {
  const claws = await worker.getKVNamespace('CLAWS')
  await claws.put(
    'claws',
    JSON.stringify([
      {
        name: 'b5t9k2',
        label: 'Disposable staging box',
        hostname: boxHostname,
        emails: [email],
      },
      {
        name: 'b5t9k3',
        label: 'Another test user’s box',
        hostname: 'another-box.example.test',
        emails: ['other-test@example.test'],
      },
    ])
  )
  const browser = await chromium.launch()
  try {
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
    const signIn = await page.goto(consoleOrigin + '/auth/sign-in?to=/')
    assert.equal(signIn?.ok(), true, 'The Keycloak sign-in page must load')
    assert.equal(new URL(page.url()).origin, identityOrigin)
    await page.locator('#username').fill(email)
    await page.locator('#password').fill('release-only-local-password')
    await page.locator('#kc-login').click()
    await page.waitForURL(consoleOrigin + '/')
    const me = await context.request.get(consoleOrigin + '/api/me')
    assert.equal(me.status(), 200)
    assert.equal((await me.json()).email, email)

    const boxes = await context.request.get(consoleOrigin + '/api/me/claws')
    assert.equal(boxes.status(), 200)
    assert.deepEqual(
      (await boxes.json()).claws.map(({ name, url }) => ({ name, url })),
      [{ name: 'b5t9k2', url: `https://${boxHostname}/` }]
    )
    // The test identity has no paid account, so the UI lands at onboarding.
    await page.getByText('Create an agent', { exact: true }).first().waitFor({ timeout: 10000 })

    // Give the browser a synthetic account to exercise the paid account view.
    // The sign-in and both box records still go through the real Worker.
    await page.route(consoleOrigin + '/api/me', async (route) => {
      const response = await route.fetch()
      const person = await response.json()
      await route.fulfill({
        response,
        json: {
          ...person,
          accounts: [{ id: 'c7k2mq', name: 'Staging test account', role: 'owner' }],
        },
      })
    })
    await page.goto(consoleOrigin + '/agents')
    const assigned = page.getByRole('link', { name: 'Open Disposable staging box', exact: true })
    await assigned.waitFor({ timeout: 10000 })
    assert.equal(await assigned.getAttribute('href'), `https://${boxHostname}/`)
    assert.equal(await page.getByText('Another test user’s box', { exact: true }).count(), 0)
    assert.equal(await page.locator('a[href="https://another-box.example.test/"]').count(), 0)
    console.log('The release bundle signed in through Keycloak and showed only the assigned box.')
  } finally {
    await browser.close()
  }
} finally {
  await worker.dispose()
}
