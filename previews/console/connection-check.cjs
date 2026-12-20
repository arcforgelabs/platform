const assert = require('node:assert/strict')
const { resolve } = require('node:path')
const { chromium } = require(require.resolve('playwright', { paths: [resolve(__dirname, '../../ui')] }))

async function check() {
  const browser = await chromium.launch().catch(() => chromium.launch({channel:'msedge'}))
  try {
    const context = await browser.newContext({baseURL:'http://127.0.0.1:31875'})
    context.setDefaultTimeout(5000)
    const systems = await context.newPage()
    const customize = await context.newPage()
    const click = name => systems.getByRole('button',{name,exact:true}).click()
    const controls = '.catalog-sheet .oc-settings-controls'
    const locked = value => customize.waitForFunction(({controls,value}) =>
      document.querySelector(controls)?.inert === value, {controls,value})
    await systems.goto('/systems?system=example-barnacle&agent=example-puddle&details=1')
    await systems.getByText('Preview connection states').click()
    async function settings(agent) {
      await customize.goto('/customize?agent=example-'+agent)
      await customize.getByRole('button',{name:'Plugins settings'}).click()
      await customize.locator(controls).waitFor()
    }
    await settings('puddle')
    await locked(false)
    await click('Puddle updating')
    await locked(true)
    assert.ok(await customize.locator(controls).evaluate(el=>Number(getComputedStyle(el).opacity)<1))
    await systems.locator('.af-inbox-trigger').click()
    await systems.locator('.af-issues').getByText('Puddle').waitFor()
    await click('Dismiss shown')
    await locked(true)
    await click('Close inbox')
    await settings('barnacle')
    await locked(false)
    await click('Gateway offline')
    await locked(true)
    await click('Gateway online')
    await locked(false)
    await click('Puddle online')
    await context.setOffline(true)
    await locked(true)
    await context.setOffline(false)
    await locked(false)
    await settings('zephyr')
    await locked(true)
    await customize.locator('.catalog-sheet summary').click()
    await customize.locator('.catalog-sheet').getByText('Copy prompt').waitFor()
    console.log('Connection checks passed')
  } finally {
    await browser.close()
  }
}
check().catch(error=>{console.error(error);process.exitCode=1})
