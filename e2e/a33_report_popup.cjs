// A33 §5 채팅 내 서비스리포트 원본 팝업 E2E (합성 계정, 로컬 next start:3000 + API:8000)
const { chromium } = require('playwright');
(async () => {
  const out = {}; const b = await chromium.launch();
  for (const [label, vp] of [['pc', { width: 1366, height: 800 }], ['mobile', { width: 390, height: 780 }]]) {
    const p = await (await b.newContext({ viewport: vp })).newPage(); const r = {};
    await p.goto('http://127.0.0.1:3000/login');
    await p.fill('#email', 'staff.a@demo.local'); await p.fill('#password', 'Demo!2026');
    await p.click('button[type=submit]'); await p.waitForURL(u => !u.toString().includes('/login'));
    await p.goto('http://127.0.0.1:3000/chat'); await p.waitForSelector('textarea');
    await p.locator('button.newbtn').first().click({ force: true }).catch(() => {}); await p.waitForTimeout(800);
    await p.fill('textarea', '다온의원 LX-7180 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?');
    await p.keyboard.press('Enter');
    await p.waitForTimeout(6000);
    const tab = p.locator('button', { hasText: '사례 분석' }).first();
    if (await tab.count()) await tab.click();
    await p.waitForTimeout(800);
    const refs = p.locator('button.tag.linkish');
    r.report_buttons = await refs.count();
    r.report_links_navigating = await p.locator('a[href^="/reports/"]').count();
    await p.fill('textarea', '작성 중인 문장 보존 확인');
    const before = await p.evaluate(() => document.querySelector('.msgs')?.scrollTop);
    if (r.report_buttons) {
      await refs.first().click({ force: true });
      await p.waitForSelector('.modal', { timeout: 8000 });
      await p.waitForTimeout(800);
      const txt = await p.locator('.modal').last().innerText();
      r.modal_has_db_record = txt.includes('원본 DB 기록') && txt.includes('조치');
      r.modal_shows_source_or_unregistered = /원본 파일 미등록|쪽|행/.test(txt);
      r.url_still_chat = p.url().includes('/chat');
      await p.screenshot({ path: `/tmp/a33_popup_${label}.png` });
      await p.keyboard.press('Escape'); await p.waitForTimeout(300);
      if (await p.locator('.modal').count()) { await p.keyboard.press('Escape'); await p.waitForTimeout(300); }
      r.input_preserved = (await p.inputValue('textarea')) === '작성 중인 문장 보존 확인';
      r.scroll_preserved = (await p.evaluate(() => document.querySelector('.msgs')?.scrollTop)) === before;
      if (r.report_buttons > 1) { await refs.nth(1).click({ force: true }); await p.waitForSelector('.modal'); r.second_opens = true; await p.keyboard.press('Escape'); }
    }
    out[label] = r; await p.close();
  }
  // 서버 ACL: 범위 제한 직원은 권한 밖 리포트 팝업 조회 불가
  const p = await (await b.newContext()).newPage();
  await p.goto('http://127.0.0.1:3000/login'); await p.fill('#email', 'staff.b@demo.local'); await p.fill('#password', 'Demo!2026');
  await p.click('button[type=submit]'); await p.waitForURL(u => !u.toString().includes('/login'));
  out.acl = await p.evaluate(async () => {
    const h = { 'X-Requested-With': 'labmediline' };
    const all = await (await fetch('/api/reports?page_size=100', { headers: h })).json();
    return { visible_reports: all.total ?? all.items?.length };
  });
  console.log(JSON.stringify(out, null, 1)); await b.close();
})().catch(e => { console.error('E2E_ERROR', e.message); process.exit(1); });
