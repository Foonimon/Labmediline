// A33 §15 거래처·장비 검색형 선택 E2E (합성 계정, 로컬 next start:3000 + API:8000)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  for (const [label, vp] of [['pc', { width: 1366, height: 860 }], ['mobile', { width: 390, height: 800 }]]) {
    const p = await (await b.newContext({ viewport: vp })).newPage(); const r = {}; const reqs = [];
    p.on('request', (q) => { const u = q.url(); if (u.includes('/api/customers') || u.includes('/api/devices')) reqs.push(u); });
    await p.goto('http://127.0.0.1:3000/login'); await p.fill('#email', 'staff.a@demo.local'); await p.fill('#password', 'Demo!2026');
    await p.click('button[type=submit]'); await p.waitForURL(u => !u.toString().includes('/login'));
    await p.goto('http://127.0.0.1:3000/reports'); await p.waitForSelector('[aria-label="거래처"]');
    const total0 = await p.locator('.panel').first().innerText();
    await p.fill('[aria-label="거래처"]', '다온'); await p.waitForSelector('.combo-list li[role=option]');
    r.customer_options = await p.locator('.combo-list li[role=option]').allInnerTexts();
    await p.keyboard.press('ArrowDown'); await p.keyboard.press('ArrowUp'); await p.keyboard.press('Enter');
    await p.waitForTimeout(800);
    await p.click('[aria-label="장비"]'); await p.waitForSelector('.combo-list li[role=option]');
    r.device_options_first = (await p.locator('.combo-list li[role=option]').first().innerText()).replace(/\n/g, ' ');
    await p.locator('.combo-list li[role=option]').first().click(); await p.waitForTimeout(800);
    r.url_or_rows_after = (await p.locator('table tbody tr').count());
    // 거래처 변경 → 장비 선택 초기화
    await p.click('[aria-label="거래처 선택 초기화"]'); await p.fill('[aria-label="거래처"]', '가람'); await p.waitForSelector('.combo-list li[role=option]');
    await p.keyboard.press('Enter'); await p.waitForTimeout(600);
    await p.click('h1'); await p.waitForTimeout(300); r.vals = await p.locator('.combo-val').allInnerTexts();
    r.device_cleared_on_customer_change = (await p.locator('[aria-label="장비 선택 초기화"]').count()) === 0;
    r.full_list_requests = reqs.filter(u => /\/api\/(customers|devices)(\?|$)/.test(new URL(u).pathname + (new URL(u).search ? '?' : ''))).length;
    r.hscroll = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    await p.screenshot({ path: `/tmp/a33_picker_${label}.png` });
    out[label] = r; await p.close();
  }
  console.log(JSON.stringify(out, null, 1)); await b.close();
})().catch(e => { console.error('E2E_ERROR', e.message); process.exit(1); });
