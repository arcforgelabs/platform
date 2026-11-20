import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
const { chromium } = await import(pathToFileURL(process.env.PLAYWRIGHT_MODULE).href);
const document = await readFile(new URL('../proof/session-map.html', import.meta.url), 'utf8');
const fragment = await readFile(new URL('../proof/session-map.fragment.html', import.meta.url), 'utf8');
const root = '#explainer-session-map';

test('exact packaged page: responsive views, themes, keyboard and portable fallback', async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    const errors = [], network = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', req => { if (/^https?:/.test(req.url())) network.push(req.url()); });
    await page.goto(new URL('../proof/session-map.html', import.meta.url).href);
    for (const width of [320,390,768,1280]) {
      await page.setViewportSize({ width, height:900 });
      for (const theme of ['inherit','paper','night','sepia']) {
        await page.selectOption('#session-map-theme', theme);
        for (const view of ['native','portable','evidence']) {
          await page.locator('[data-view="' + view + '"]').click();
          assert.equal(await page.locator('[data-panel]:visible').count(), 1);
          assert.equal(await page.locator('[data-view="' + view + '"]').getAttribute('aria-pressed'), 'true');
          const overflow = await page.locator(root).evaluate(el => [...el.querySelectorAll('*')].filter(n => n.clientWidth > 0 && n.scrollWidth > n.clientWidth + 1).map(n => n.tagName + ':' + n.textContent.slice(0,60)));
          assert.deepEqual(overflow, [], width + '/' + theme + '/' + view);
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
        }
      }
    }
    await page.locator('[data-view="native"]').focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('#session-native').isVisible(), true);
    await page.locator('summary').focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('details').getAttribute('open'), '');
    for (const link of await page.locator('details a').all()) {
      assert.ok((await link.getAttribute('href')).startsWith('https://docs.openclaw.ai/'));
      assert.equal(await link.getAttribute('rel'), 'noopener noreferrer');
    }
    await page.setViewportSize({width:1280,height:1000});
    await page.locator(root).evaluate(el => {el.style.width='320px';});
    assert.ok(await page.locator('.path li').first().evaluate(el => el.getBoundingClientRect().width > 200));
    await page.locator(root).evaluate(el => {el.style.width='';});
    for (const [width,theme] of [[390,'night'],[1280,'paper']]) {
      await page.setViewportSize({width,height:1000});
      await page.selectOption('#session-map-theme',theme);
      await page.screenshot({path:'proof/session-'+width+'-'+theme+'.png',fullPage:true});
    }
    await page.emulateMedia({reducedMotion:'reduce'});
    assert.equal(await page.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches),true);
    assert.equal(await page.locator('[data-follow-up]').isVisible(),false);
    assert.deepEqual(errors,[]);
    assert.deepEqual(network,[]);
    const nojs = await browser.newContext({javaScriptEnabled:false});
    const plain = await nojs.newPage();
    await plain.goto(new URL('../proof/session-map.html', import.meta.url).href);
    assert.equal(await plain.locator('[data-panel]:visible').count(),3);
    assert.equal(await plain.locator('[data-view-controls]').isVisible(),false);
    assert.equal(await plain.locator('[data-theme-controls]').isVisible(),false);
    await nojs.close();
  } finally { await browser.close(); }
});

test('synthetic host: token updates and accepted/rejected user-clicked follow-up', async () => {
  const browser=await chromium.launch({headless:true});
  try {
    const page=await browser.newPage();
    await page.evaluate(() => {
      globalThis.calls=[];
      globalThis.openclaw={prompt:{send:async text => {globalThis.calls.push(text);}}};
    });
    await page.setContent('<style>:root{--text:#123456;--muted:#345678;--accent:#124f88;--border:#607080;--card:white;--surface:white}</style>' + fragment);
    assert.equal(await page.locator(root).evaluate(el=>getComputedStyle(el).color),'rgb(18, 52, 86)');
    assert.equal(await page.locator('#session-map-theme').inputValue(),'inherit');
    assert.equal(await page.locator('#session-map-theme option:checked').textContent(),'Use OpenClaw theme');
    assert.equal(await page.locator(root).getAttribute('data-explainer-theme'),null);
    for (const text of ['#e1d8f3','#1b314f']) {
      await page.evaluate(value=>document.documentElement.style.setProperty('--text',value),text);
      const expected=text==='#e1d8f3'?'rgb(225, 216, 243)':'rgb(27, 49, 79)';
      assert.equal(await page.locator(root).evaluate(el=>getComputedStyle(el).color),expected);
    }
    await page.selectOption('#session-map-theme','night');
    await page.evaluate(()=>document.documentElement.style.setProperty('--text','#334455'));
    assert.equal(await page.locator(root).evaluate(el=>getComputedStyle(el).color),'rgb(241, 245, 249)');
    await page.selectOption('#session-map-theme','inherit');
    assert.equal(await page.locator(root).evaluate(el=>getComputedStyle(el).color),'rgb(51, 68, 85)');
    await page.evaluate(()=>document.documentElement.style.setProperty('--text','#123456'));

    await page.evaluate(()=>document.documentElement.style.setProperty('--text','#654321'));
    assert.equal(await page.locator(root).evaluate(el=>getComputedStyle(el).color),'rgb(101, 67, 33)');
    await page.locator('[data-view="evidence"]').click();
    assert.deepEqual(await page.evaluate(()=>globalThis.calls),[]);
    await page.addStyleTag({content:'h2,h3{color:var(--text-strong)}'});
    for (const host of ['#f4f4f5','#17212b']) {
      await page.evaluate(color=>document.documentElement.style.setProperty('--text-strong',color),host);
      for (const theme of ['paper','night','sepia']) {
        await page.selectOption('#session-map-theme',theme);
        const heading=await page.locator(root+' h2').evaluate(el=>getComputedStyle(el).color);
        const rootColor=await page.locator(root).evaluate(el=>getComputedStyle(el).color);
        assert.equal(heading,rootColor,host+'/'+theme);
      }
    }
    await page.selectOption('#session-map-theme','inherit');
    await page.locator('[data-follow-up]').click();
    const calls=await page.evaluate(()=>globalThis.calls);
    assert.equal(calls.length,1);
    assert.ok(calls[0].includes('evidence'));
    assert.equal(await page.locator('[data-follow-up-status]').textContent(),'Question submitted. Check the conversation.');
    await page.evaluate(()=>{globalThis.openclaw.prompt.send=async()=>false;});
    await page.locator('[data-follow-up]').click();
    assert.ok((await page.locator('[data-follow-up-status]').textContent()).includes('not accepted'));
    await page.evaluate(()=>{globalThis.openclaw.prompt.send=async()=>{throw new Error('Denied');};});
    await page.locator('[data-follow-up]').click();
    assert.ok((await page.locator('[data-follow-up-status]').textContent()).includes('not accepted'));
  } finally { await browser.close(); }
});
