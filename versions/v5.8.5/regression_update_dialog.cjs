const assert = require('assert');
const fs = require('fs');
const { chromium } = require(process.env.KESTREL_PLAYWRIGHT || 'playwright');

(async () => {
  const html = fs.readFileSync('update.html', 'utf8')
    .replace(/__KESTREL_TEXT_FONT__/g, '')
    .replace(/__KESTREL_SEMIBOLD_FONT__/g, '');
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    for (const theme of ['light', 'dark']) {
      const page = await browser.newPage({ viewport: { width: 552, height: 270 } });
      page.on('pageerror', e => console.error('PAGEERROR:', e));
      await page.addInitScript((t) => {
        window.pywebview = {
          api: {
            info: async () => ({ version: '5.9.0', theme: t, notesUrl: 'https://github.com/shree23kadam/Kestrel/releases/tag/v5.9.0' }),
            decide: async (action) => {
              window.__lastAction = action;
              return action === 'update' ? 'Simulated error' : '';
            }
          }
        };
      }, theme);
      await page.setContent(html, { waitUntil: 'domcontentloaded' });
      await page.evaluate((t) => {
        window.pywebview = {
          api: {
            info: async () => ({ version: '5.9.0', theme: t, notesUrl: 'https://github.com/shree23kadam/Kestrel/releases/tag/v5.9.0' }),
            decide: async (action) => {
              window.__lastAction = action;
              return action === 'update' ? 'Simulated error' : '';
            }
          }
        };
        window.dispatchEvent(new Event('pywebviewready'));
      }, theme);
      await page.waitForFunction(() => document.body.dataset.ready === 'yes');
      const ok = await page.evaluate(() => {
        const ids = ['close', 'skip', 'remind', 'update'];
        return ids.every(id => {
          const b = document.getElementById(id);
          return b && b.offsetWidth > 0 && b.getBoundingClientRect().right <= window.innerWidth;
        }) && document.getElementById('ver').textContent === '5.9.0';
      });
      assert.strictEqual(ok, true, `update.html layout check failed for ${theme}`);
      await page.click('#update');
      const errText = await page.textContent('#error');
      assert.strictEqual(errText, 'Simulated error');
      await page.keyboard.press('Escape');
      const last = await page.evaluate(() => window.__lastAction);
      assert.strictEqual(last, 'close');
      await page.close();
      console.log(`PASS update.html ${theme} 552x270: 4 buttons, error recovery, Esc->close`);
    }
  } finally {
    await browser.close();
  }
})();
