import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';

// Supply an installed module; nothing is installed or resolved implicitly:
// PLAYWRIGHT_MODULE=/absolute/path/to/playwright/index.mjs node --test tests/theme.test.mjs
const modulePath = process.env.PLAYWRIGHT_MODULE;
const css = await readFile(new URL('../assets/theme.css', import.meta.url), 'utf8');
const js = await readFile(new URL('../assets/theme.js', import.meta.url), 'utf8');
const picker = id => '<label>Theme <select id="' + id + '" data-explainer-theme-picker>' +
  ['inherit', 'paper', 'night', 'sepia'].map(v => '<option>' + v + '</option>').join('') +
  '</select></label>';

function contrast(a, b) {
  const luminance = hex => {
    const c = hex.replace('#', '').match(/../g).map(v => parseInt(v, 16) / 255)
      .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return c[0] * 0.2126 + c[1] * 0.7152 + c[2] * 0.0722;
  };
  const values = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

test('rendered themes: host inheritance, isolation, lifecycle, contrast and no-JS fallback', {
  skip: !modulePath && 'Supply PLAYWRIGHT_MODULE to run real-browser proof'
}, async () => {
  const { chromium } = await import(pathToFileURL(modulePath).href);
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    const errors = [], requests = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => requests.push(request.url()));
    await page.setContent('<style id="engine">' + css + '</style>' +
      '<style>body { --text:#123456; --muted:#345678; --surface:#efffff;' +
      '--card:#deeeee; --border:#556677; --accent:#345699; }</style>' +
      '<header id="chrome">Host chrome</header>' + picker('outside') +
      '<section id="a" data-explainer-root>' + picker('a1') + picker('a2') + '</section>' +
      '<section id="b" data-explainer-root data-explainer-theme="night">' + picker('b1') +
      '<div id="nested" data-explainer-root>' + picker('n1') + '</div></section>');
    const color = selector => page.locator(selector).evaluate(el => getComputedStyle(el).color);
    const attributes = () => page.evaluate(() => [document.documentElement, document.body,
      document.querySelector('#chrome')].map(el => el.outerHTML.split('>')[0]));
    const before = await attributes();
    const chromeBefore = await page.locator('#chrome').boundingBox();
    // CSS works without the script, including explicit theme and native host colors.
    assert.equal(await color('#a'), 'rgb(18, 52, 86)');
    assert.equal(await color('#b'), 'rgb(241, 245, 249)');
    assert.equal(await color('#nested'), 'rgb(18, 52, 86)');
    assert.equal(await page.locator('#a').evaluate(el => getComputedStyle(el).backgroundColor), 'rgba(0, 0, 0, 0)');
    const selectors = await page.evaluate(() => Array.from(document.querySelector('#engine').sheet.cssRules,
      rule => rule.selectorText));
    assert.ok(selectors.length > 0);
    for (const selector of selectors) assert.ok(selector.startsWith('[data-explainer-root]'), selector);
    await page.evaluate(() => {
      window.themeEvents = [];
      document.addEventListener('explainer:themechange', e => {
        window.themeEvents.push({ root: e.target.id, theme: e.detail.theme, bubbles: e.bubbles });
      });
      window.fetch = () => { throw new Error('Unexpected network'); };
      for (const key of ['localStorage', 'sessionStorage']) {
        Object.defineProperty(window, key, { get() { throw new Error('Unexpected storage'); } });
      }
    });
    await page.addScriptTag({ content: js });
    await page.addScriptTag({ content: js });
    assert.equal(await page.locator('#b1').inputValue(), 'night');
    assert.equal(await page.locator('#n1').inputValue(), 'inherit');
    for (const theme of ['paper', 'night', 'sepia']) {
      await page.selectOption('#a1', theme);
      assert.equal(await page.locator('#a2').inputValue(), theme);
      assert.equal(await page.locator('#b').getAttribute('data-explainer-theme'), 'night');
      const tokens = await page.locator('#a').evaluate(el => {
        const style = getComputedStyle(el);
        return Object.fromEntries(['text', 'muted', 'surface', 'card', 'border', 'accent']
          .map(key => [key, style.getPropertyValue('--ex-' + key).trim()]));
      });
      for (const surface of ['surface', 'card']) {
        for (const text of ['text', 'muted', 'accent']) {
          const ratio = contrast(tokens[text], tokens[surface]);
          assert.ok(ratio >= 4.5, theme + ': ' + text + '/' + surface + ' = ' + ratio);
        }
        assert.ok(contrast(tokens.border, tokens[surface]) >= 3, theme + ': border/' + surface);
      }
      const rendered = await page.locator('#a1').evaluate(el => {
        const s = getComputedStyle(el);
        return { color: s.color, border: s.borderTopColor, background: s.backgroundColor };
      });
      assert.equal(rendered.color, await color('#a'));
      assert.notEqual(rendered.border, 'rgba(0, 0, 0, 0)');
      assert.notEqual(rendered.background, 'rgba(0, 0, 0, 0)');
    }
    await page.selectOption('#a1', 'inherit');
    assert.equal(await page.locator('#a').getAttribute('data-explainer-theme'), null);
    assert.equal(await color('#a'), 'rgb(18, 52, 86)');
    await page.evaluate(() => document.styleSheets[1].cssRules[0].style.setProperty('--text', '#654321'));
    assert.equal(await color('#a'), 'rgb(101, 67, 33)');
    await page.evaluate(() => document.styleSheets[1].cssRules[0].style.setProperty('--text', '#123456'));
    await page.selectOption('#outside', 'night');
    assert.deepEqual(await page.evaluate(() => window.themeEvents),
      ['paper', 'night', 'sepia', 'inherit'].map(theme => ({ root: 'a', theme, bubbles: true })));
    await page.locator('#nested').evaluate((el, html) => {
      el.insertAdjacentHTML('afterend', '<section id="dynamic" data-explainer-root>' + html + '</section>');
    }, picker('d1'));
    await page.selectOption('#d1', 'sepia');
    assert.equal(await page.locator('#dynamic').getAttribute('data-explainer-theme'), 'sepia');
    assert.equal(await page.locator('#b').getAttribute('data-explainer-theme'), 'night');
    assert.deepEqual(await attributes(), before);
    assert.deepEqual(await page.locator('#chrome').boundingBox(), chromeBefore);
    // Standalone defaults resolve to usable system colors without host tokens.
    await page.locator('style').last().evaluate(el => el.remove());
    assert.notEqual(await color('#a'), 'rgba(0, 0, 0, 0)');
    assert.deepEqual(errors, []);
    assert.deepEqual(requests, []);
  } finally {
    await browser.close();
  }
});
