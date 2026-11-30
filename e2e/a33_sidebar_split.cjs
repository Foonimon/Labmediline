// A33 §10 좌측 메뉴↔대화 목록 경계 세로 조절 E2E (로컬 next start:3000 + API:8000)
const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage(); const o = {};
  await p.goto('http://127.0.0.1:3000/login'); await p.fill('#email', 'staff.a@demo.local'); await p.fill('#password', 'Demo!2026');
  await p.click('button[type=submit]'); await p.waitForURL(u => !u.toString().includes('/login'));
  await p.goto('http://127.0.0.1:3000/chat'); await p.waitForSelector('.side-slot button'); await p.waitForTimeout(600);
  const h = () => p.evaluate(() => Math.round(document.querySelector('.side-slot').getBoundingClientRect().height));
  const sp = p.locator('nav.side > .splitter.inflow'); o.visible = await sp.isVisible(); o.h0 = await h();
  const bb = await sp.boundingBox(); await p.mouse.move(bb.x + 40, bb.y + 4); await p.mouse.down(); await p.mouse.move(bb.x + 40, bb.y - 120, { steps: 8 }); await p.mouse.up(); await p.waitForTimeout(200);
  o.h1 = await h(); o.menu_links_visible = await p.locator('nav.side a', { hasText: 'AI 업무 채팅' }).isVisible();
  await p.reload(); await p.waitForSelector('.side-slot button'); await p.waitForTimeout(500); o.after_reload = await h();
  await p.click('button:has-text("기본 배치")'); await p.waitForTimeout(300); o.after_reset = await h();
  await p.goto('http://127.0.0.1:3000/reports'); await p.waitForTimeout(800); o.hidden_when_no_list = !(await p.locator('nav.side > .splitter.inflow').isVisible());
  await p.goto('http://127.0.0.1:3000/chat'); await p.waitForSelector('.side-slot button'); await p.screenshot({ path: '/tmp/a33_slot.png' });
  console.log(JSON.stringify(o)); await b.close(); })().catch(e => { console.error('E2E_ERROR', e.message); process.exit(1); });
