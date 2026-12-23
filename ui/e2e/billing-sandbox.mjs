// Private release staging only. No .env, Vite project config, server listener,
// database, webhook credentials or checkout. Never print provider exceptions.
import { fileURLToPath } from 'node:url'

export async function smoke(args, env) {
  if (args.length !== 1 || args[0] !== '--read-only')
    return 'Usage: node e2e/billing-sandbox.mjs --read-only'
  const { TEST_STRIPE, TEST_METRONOME, BILLING_SANDBOX_ACCOUNT } = env
  if (!TEST_STRIPE || !TEST_METRONOME || !BILLING_SANDBOX_ACCOUNT)
    return 'Missing TEST_STRIPE, TEST_METRONOME or BILLING_SANDBOX_ACCOUNT'
  if (
    env.STRIPE_SECRET_KEY ||
    env.METRONOME_API_KEY ||
    env.CREDITS_MODE === 'live'
  )
    return 'Refusing mixed provider bindings'

  try {
    const { createServer } = await import('vite')
    const server = await createServer({
      root: fileURLToPath(new URL('../', import.meta.url)),
      configFile: false,
      envDir: false,
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, ws: false, watch: null },
      optimizeDeps: { noDiscovery: true },
    })
    try {
      const { readSandboxProviders } = await server.ssrLoadModule(
        '/worker/billing/credit-sandbox.ts'
      )
      await readSandboxProviders({
        stripeAccount: BILLING_SANDBOX_ACCOUNT,
        stripeKey: TEST_STRIPE,
        metronomeSandboxKey: TEST_METRONOME,
      })
    } finally {
      await server.close()
    }
  } catch {
    return 'Sandbox provider verification failed'
  }
}

if (import.meta.main) {
  const failure = await smoke(process.argv.slice(2), process.env)
  if (failure) {
    console.error(failure)
    process.exitCode = 1
  } else {
    console.log(
      'Verified Stripe test account and active Metronome sandbox rate card'
    )
  }
}
