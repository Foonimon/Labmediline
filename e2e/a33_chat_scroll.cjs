// A33 §9 채팅 자동 스크롤 E2E (합성 계정, 로컬 next start:3000 + API:8000). 실행: node e2e/a33_chat_scroll.cjs
const { chromium } = require('playwright');
(async () => {
  const out = {}; const b = await chromium.launch();
  for (const [label, vp] of [['pc', { width: 1366, height: 800 }], ['mobile', { width: 390, height: 780 }]]) {
    const p = await (await b.newContext({ viewport: vp })).newPage();
    await p.goto('http://127.0.0.1:3000/login');
    await p.fill('#email', 'staff.a@demo.local'); await p.fill('#password', 'Demo!2026');
    await p.click('button[type=submit]'); await p.waitForURL(u => !u.toString().includes('/login'), { timeout: 20000 });
    await p.goto('http://127.0.0.1:3000/chat'); await p.waitForSelector('textarea', { timeout: 20000 });
    const newBtn = p.locator('button.newbtn'); if (await newBtn.count()) await newBtn.first().click({ force: true }).catch(()=>{});
    await p.waitForTimeout(800);
    const dist = () => p.evaluate(() => { const e = document.querySelector('.msgs'); return e ? Math.round(e.scrollHeight - e.scrollTop - e.clientHeight) : -1; });
    // fill history so it scrolls
    for (let i = 0; i < 6; i++) { await p.fill('textarea', `다온의원 장비 모델 알려줘 ${i}`); await p.keyboard.press('Enter'); await p.waitForTimeout(1500); }
    await p.waitForTimeout(2500);
    const r = {};
    // 1) send -> user msg visible immediately at bottom
    await p.fill('textarea', '가람내과의원 QC 이력 보여줘 즉시표시');
    await p.keyboard.press('Enter');
    await p.waitForTimeout(150);
    r.user_msg_immediately_in_dom = await p.locator('.msg.u', { hasText: '즉시표시' }).count() > 0;
    r.dist_right_after_send = await dist();
    await p.waitForTimeout(3000);
    r.dist_after_answer = await dist();
    // 2) 전송 직후 사용자가 위로 올려 읽는 중 답변 도착 → 강제 이동 없음 + 새 메시지 버튼
    await p.fill('textarea', '나래병원 장비 모델 알려줘 읽는중');
    await p.keyboard.press('Enter');
    await p.waitForTimeout(60);
    await p.evaluate(() => { const e = document.querySelector('.msgs'); e.scrollTop = 0; e.dispatchEvent(new Event('scroll')); });
    await p.waitForSelector('.msg.a >> nth=-1', { timeout: 15000 });
    await p.waitForTimeout(3500);
    r.scrollTop_kept_while_reading = await p.evaluate(() => document.querySelector('.msgs').scrollTop) < 50;
    r.jump_button_visible = await p.locator('.jump-new').isVisible().catch(() => false);
    if (r.jump_button_visible) { await p.click('.jump-new'); await p.waitForTimeout(400); r.dist_after_jump = await dist(); }
    await p.evaluate(() => { const e = document.querySelector('.msgs'); e.scrollTop = 0; e.dispatchEvent(new Event('scroll')); });
    // 3) jump button behaviour: send new message from same page forces bottom
    await p.fill('textarea', '다온의원 장비 알려줘 재전송');
    await p.keyboard.press('Enter'); await p.waitForTimeout(200);
    r.dist_after_send_from_top = await dist();
    await p.waitForTimeout(3000); await p.screenshot({ path: `/tmp/a33_scroll_${label}.png` }); r.stale_plan_lines = await p.locator('.progress >> text=식별·계획').count();
    out[label] = r; await p.close();
  }
  console.log(JSON.stringify(out, null, 1)); await b.close();
})().catch(e => { console.error('E2E_ERROR', e.message); process.exit(1); });
