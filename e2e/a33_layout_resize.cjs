// A33 §10 패널 크기 조절 E2E (합성 계정, 로컬 next start:3000 + API:8000)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  const ctx = await b.newContext({ viewport: { width: 1440, height: 860 } }); const p = await ctx.newPage();
  await p.goto('http://127.0.0.1:3000/login'); await p.fill('#email', 'staff.a@demo.local'); await p.fill('#password', 'Demo!2026');
  await p.click('button[type=submit]'); await p.waitForURL(u => !u.toString().includes('/login'));
  await p.goto('http://127.0.0.1:3000/chat'); await p.waitForSelector('textarea'); await p.waitForTimeout(800);
  const w = (sel) => p.evaluate((s) => Math.round(document.querySelector(s)?.getBoundingClientRect().width || 0), sel);
  const h = (sel) => p.evaluate((s) => Math.round(document.querySelector(s)?.getBoundingClientRect().height || 0), sel);
  const drag = async (sel, dx, dy) => { const bb = await p.locator(sel).first().boundingBox(); const x = bb.x + bb.width / 2, y = bb.y + bb.height / 2;
    await p.mouse.move(x, y); await p.mouse.down(); await p.mouse.move(x + dx, y + dy, { steps: 6 }); await p.mouse.up(); await p.waitForTimeout(200); };
  out.side0 = await w('nav.side'); await drag('nav.side > .splitter.x', 80, 0); out.side1 = await w('nav.side');
  out.panel0 = await w('.sidepanel'); await drag('.chat > .splitter', -120, 0); out.panel1 = await w('.sidepanel');
  out.ta0 = await h('.composer textarea'); await drag('.composer-wrap > .splitter', 0, -100); out.ta1 = await h('.composer textarea');
  await p.reload(); await p.waitForSelector('textarea'); await p.waitForTimeout(800);
  out.after_reload = { side: await w('nav.side'), panel: await w('.sidepanel'), ta: await h('.composer textarea') };
  await p.click('button:has-text("◨ 패널")'); await p.waitForTimeout(200); out.panel_collapsed_visible = await p.locator('.sidepanel').isVisible();
  await p.click('button:has-text("◧ 메뉴")'); await p.waitForTimeout(200); out.menu_collapsed_visible = await p.locator('nav.side').isVisible();
  out.convo_w_collapsed = await w('.convo');
  await p.screenshot({ path: '/tmp/a33_layout_collapsed.png' });
  await p.click('button:has-text("기본 배치")'); await p.waitForTimeout(300);
  out.after_reset = { side: await w('nav.side'), panel: await w('.sidepanel'), ta: await h('.composer textarea') };
  // 다른 계정은 별도 저장
  const p2 = await (await b.newContext({ viewport: { width: 1440, height: 860 } })).newPage();
  await p2.goto('http://127.0.0.1:3000/login'); await p2.fill('#email', 'staff.b@demo.local'); await p2.fill('#password', 'Demo!2026');
  await p2.click('button[type=submit]'); await p2.waitForURL(u => !u.toString().includes('/login'));
  // 모바일: 분할 핸들 숨김·기존 반응형
  const m = await (await b.newContext({ viewport: { width: 390, height: 780 } })).newPage();
  await m.goto('http://127.0.0.1:3000/login'); await m.fill('#email', 'staff.a@demo.local'); await m.fill('#password', 'Demo!2026');
  await m.click('button[type=submit]'); await m.waitForURL(u => !u.toString().includes('/login'));
  await m.goto('http://127.0.0.1:3000/chat'); await m.waitForSelector('textarea'); await m.waitForTimeout(600);
  out.mobile = { splitters_visible: await m.locator('.splitter:visible').count(), hscroll: await m.evaluate(() => document.documentElement.scrollWidth > innerWidth) };
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error('E2E_ERROR', e.message); process.exit(1); });
