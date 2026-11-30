// Owner 2026-11-30 요청 5종 E2E: 캘린더 명칭·메뉴 스크롤·일정 다중 등록·대화 삭제·업무 현황 D-1/D/D+1
const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const o = {};
  const p = await (await b.newContext({ viewport: { width: 1366, height: 640 } })).newPage();
  p.on('dialog', d => d.accept());
  await p.goto('http://127.0.0.1:3000/login'); await p.fill('#email', 'staff.a@demo.local'); await p.fill('#password', 'Demo!2026');
  await p.click('button[type=submit]'); await p.waitForURL(u => !u.toString().includes('/login'));
  await p.goto('http://127.0.0.1:3000/chat'); await p.waitForSelector('textarea'); await p.waitForTimeout(800);
  o.menu_label_calendar = await p.locator('nav.side a', { hasText: '캘린더' }).count() === 1 && await p.locator('nav.side a', { hasText: '대시보드' }).count() === 0;
  o.nav_links_scrollable = await p.evaluate(() => { const e = document.querySelector('.nav-links'); return getComputedStyle(e).overflowY === 'auto' && e.scrollHeight > e.clientHeight; });
  o.session_list_visible = await p.locator('.side-slot .sess-row').first().isVisible();
  // 일정 다중 등록
  await p.locator('button.newbtn').first().click({ force: true }); await p.waitForTimeout(800);
  await p.fill('textarea', '오늘 내 일정에 다온의원, 가람내과의원 등록해줘'); await p.keyboard.press('Enter');
  await p.waitForSelector('.msg.a >> text=2건 등록', { timeout: 20000 }).then(() => o.multi_schedule_answer = true).catch(() => o.multi_schedule_answer = false);
  // 세션 삭제
  const before = await p.locator('.side-slot .sess-row').count();
  const title = await p.locator('.side-slot .sess-row button.on span').first().innerText();
  await p.locator('.side-slot .sess-row button.on + .sess-del').click(); await p.waitForTimeout(1200);
  o.session_deleted = (await p.locator('.side-slot .sess-row').count()) === before - 1;
  o.deleted_title_gone = (await p.locator('.side-slot .sess-row button span', { hasText: title }).count()) === 0 || title.length < 3;
  // 업무 현황
  await p.goto('http://127.0.0.1:3000/practical-team'); await p.waitForSelector('.teamdays table');
  o.headers = (await p.locator('.teamdays thead th').allInnerTexts()).map(s => s.split('\n')[0].split(' ')[0]);
  o.member_rows = await p.locator('.teamdays tbody tr').count();
  o.today_has_new_events = (await p.locator('.teamdays tbody td:nth-child(3)', { hasText: '다온의원' }).count()) > 0;
  await p.setViewportSize({ width: 390, height: 800 }); await p.waitForTimeout(400);
  o.mobile_no_page_hscroll = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
  await p.screenshot({ path: '/tmp/owner_teamdays.png', fullPage: false });
  console.log(JSON.stringify(o)); await b.close(); })().catch(e => { console.error('E2E_ERROR', e.message); process.exit(1); });
