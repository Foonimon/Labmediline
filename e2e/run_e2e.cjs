// 실제 브라우저 E2E (Chromium). 사용: node e2e/run_e2e.cjs [BASE_URL]
// 결과: docs/qa/e2e_result.json, 캡처: docs/screenshots/*.png
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.argv[2] || "http://127.0.0.1:3000";
const ROOT = path.resolve(__dirname, "..");
const SHOTS = path.join(ROOT, "docs", "screenshots");
const LIVE_FILE = path.join(ROOT, "fixtures", "synthetic", "scans", "SR-2026-012_가람_DPH20_재발.png");
const PW = "Demo!2026";
fs.mkdirSync(SHOTS, { recursive: true });

const results = [];
const consoleErrors = [];
function rec(id, name, pass, detail) {
  results.push({ id, name, result: pass ? "PASS" : "FAIL", detail });
  console.log(`${pass ? "PASS" : "FAIL"} ${id} ${name} — ${detail}`);
}
async function shot(page, name) {
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
}
async function login(page, email) {
  await page.goto(`${BASE}/login`);
  await page.fill("#email", email);
  await page.fill("#password", PW);
  await Promise.all([page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 20000 }), page.click("button[type=submit]")]);
  await page.waitForSelector("nav.side", { timeout: 20000 });
}
async function logout(page) {
  await page.click("text=로그아웃");
  await page.waitForURL(/\/login/);
}
async function sendAndWait(page, text, timeout = 90000) {
  const before = await page.$$eval(".msg.a .meta", (e) => e.length);
  await page.fill("#q", text);
  await page.click("form button[type=submit]");
  await page.waitForFunction((k) => document.querySelectorAll(".msg.a .meta").length > k && !document.querySelector("[aria-live=polite]"), before, { timeout });
}
async function newChat(page) {
  await page.click("text=＋ 새 대화");
  await page.waitForSelector("text=/검색 명령 없이 자연스럽게 말하면/");
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 2, locale: "ko-KR", timezoneId: "Asia/Seoul" });
  const page = await ctx.newPage();
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(`${page.url()} :: ${m.text()}`); });
  page.on("pageerror", (e) => consoleErrors.push(`${page.url()} :: pageerror ${e.message}`));
  try {
    // ---------- 직원 A
    await page.goto(`${BASE}/`);
    await page.waitForURL(/\/login/);
    rec("E01", "미인증 접근 → 로그인 리다이렉트", page.url().includes("/login"), page.url());
    await page.fill("#email", "staff.a@demo.local");
    await page.fill("#password", "wrong-password");
    await page.click("button[type=submit]");
    await page.waitForSelector(".state.err");
    rec("E02", "잘못된 비밀번호 거부", (await page.textContent(".state.err")).includes("올바르지"), await page.textContent(".state.err"));
    await shot(page, "01_login");
    await login(page, "staff.a@demo.local");
    await page.waitForSelector(".kpi .v");
    await shot(page, "02_dashboard_staff");
    const kpi = await page.$$eval(".kpi .v", (els) => els.map((e) => e.textContent));
    rec("E03", "대시보드 실제 DB 집계 표시", kpi.length >= 4 && kpi.every((v) => /\d/.test(v)), kpi.join(" / "));

    // CBR 시나리오
    await page.goto(`${BASE}/chat`);
    await newChat(page);
    await sendAndWait(page, "7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?");
    await page.click("role=tab[name='사례 분석']");
    await page.waitForSelector(".rank");
    const cbrText = await page.textContent("section[aria-label='업무 기록과 근거']");
    rec("E04", "CBR: 7180 누수 → 총괄 분석·통계·순위 표시", cbrText.includes("80%") && cbrText.includes("33.3%") && cbrText.includes("접착제") && cbrText.includes("LX-7810"),
      `해결률80%:${cbrText.includes("80%")} 재발33.3%:${cbrText.includes("33.3%")} 유사명제외:${cbrText.includes("LX-7810")} 금지조치:${cbrText.includes("제조사 금지")}`);
    const demo = await page.$$eval(".msg.a", (els) => els[els.length - 1].textContent);
    rec("E05", "모의 응답 DEMO 표시", demo.includes("DEMO"), demo.slice(0, 80));
    await shot(page, "03_chat_cbr");

    // 업무 기록 Staging + 자동 조회
    await newChat(page);
    await sendAndWait(page, "A병원 DPH20-1001 QC가 또 이상하대. 시약 교체했고 정상이라고 연락 받았어.");
    await page.click("role=tab[name='근거·출처']");
    const ev = await page.textContent("section[aria-label='업무 기록과 근거']");
    rec("E06", "병원·장비 자동 식별 + SQL 승인 이력 자동 조회", ev.includes("가람내과의원") && ev.includes("QC 원본") && ev.includes("SQL 실제 결과"), ev.slice(0, 120).replace(/\s+/g, " "));
    await shot(page, "04_chat_evidence");
    // 데스크톱: '근거·출처 보기' 눌러도 우측 고정 유지, 근거는 목록 → 팝업(× · Esc · 바깥 클릭으로 닫힘)
    const spBefore = await page.locator("section[aria-label='업무 기록과 근거']").boundingBox();
    await page.click(".msg.a >> text=근거·출처 보기");
    await page.waitForTimeout(400);
    const spAfter = await page.locator("section[aria-label='업무 기록과 근거']").boundingBox();
    const nItems = await page.locator(".evitem").count();
    await page.click(".evitem >> text=QC 원본");
    await page.waitForSelector("[role=dialog]");
    const dlgHasTable = (await page.locator("[role=dialog] table").count()) > 0;
    await shot(page, "04b_evidence_modal");
    await page.keyboard.press("Escape");
    const escClosed = (await page.locator("[role=dialog]").count()) === 0;
    rec("E25", "데스크톱 근거 패널 우측 고정·목록→팝업 상세·Esc 닫기", spAfter.x === spBefore.x && spAfter.y === 0 && nItems >= 3 && dlgHasTable && escClosed,
      `패널 x ${Math.round(spBefore.x)}→${Math.round(spAfter.x)}, y=${Math.round(spAfter.y)} · 목록 ${nItems}개 · 팝업 표 ${dlgHasTable} · Esc ${escClosed}`);
    await page.click("role=tab[name='업무 기록 (Staging)']");
    await page.waitForSelector("#wr-symptom");
    const sym = await page.inputValue("#wr-symptom");
    const cause = await page.inputValue("#wr-confirmed_cause");
    rec("E07", "업무 기록 구조화: 원문 근거 추출 · 미확인 유지", sym.includes("QC") && cause === "", `증상="${sym}" 확정원인="${cause || "(미확인)"}"`);
    await page.fill("#wr-staff", "이기술");
    await page.click("text=수정 저장");
    await page.waitForTimeout(800);
    await page.click("text=검토 요청(제출)");
    await page.waitForSelector("text=/검증 VF-/", { timeout: 15000 });
    await shot(page, "05_chat_work_record_submitted");
    rec("E08", "업무 기록 제출 → Staging 후보·규칙 검증", true, (await page.textContent("section[aria-label='업무 기록과 근거']")).match(/검증 VF-\d+/)?.[0] || "");
    const sessUrl = page.url();
    // 장시간 대화: 같은 채팅창에서 자동 맥락 압축 후 계속 (모의 모델 한도 기준)
    await newChat(page);
    await sendAndWait(page, "가람내과의원 DPH20-1001 QC 12.5 mg/dL 나왔어. 기준은 10 mg/dL 이하");
    const filler = "지난 점검 내용을 길게 정리하면 배관 연결부와 시약 라인을 순서대로 확인했고 특이 소견은 기록지에 남겼습니다. ".repeat(40);
    for (let i = 1; i <= 5; i++) await sendAndWait(page, `${filler} (${i})`);
    await sendAndWait(page, "아까 QC 수치 기준으로 다음 확인 사항 알려줘");
    const lastMeta = await page.$$eval(".msg.a .meta", (els) => els[els.length - 1].textContent);
    await shot(page, "19_chat_long_compaction");
    rec("E22", "장시간 대화: 같은 채팅창 자동 맥락 압축·원문 보존 표시(MOCK 토큰)", /맥락 자동 압축 CK-\d+/.test(lastMeta) && lastMeta.includes("MOCK"), lastMeta.slice(0, 120));

    await page.goto(`${BASE}/reports?tab=qc`);
    await page.waitForSelector("table");
    await shot(page, "06_reports_qc");
    rec("E09", "QC 전체 조회(총건수·페이지)", (await page.textContent("main")).includes("총"), "");
    await page.goto(`${BASE}/records`);
    await page.waitForSelector(".timeline, .state");
    await shot(page, "07_records");
    await page.goto(`${BASE}/analytics`);
    await page.waitForSelector(".kpi");
    await shot(page, "08_analytics");
    rec("E10", "장애 분석 대시보드 SQL 집계", (await page.textContent("main")).includes("고유 장애 사례"), "");
    // §15 웹 시연: 새로고침·재로그인 후 상태 유지 (대화·업무 기록 검증 번호)
    const countMsgs = async () => { await page.waitForSelector(".msg"); await page.waitForTimeout(500); return page.$$eval(".msg", (e) => e.length); };
    await page.goto(sessUrl);
    const n0 = await countMsgs();
    await page.reload();
    const n1 = await countMsgs();
    await logout(page);
    await login(page, "staff.a@demo.local");
    await page.goto(sessUrl);
    const n2 = await countMsgs();
    await page.click("role=tab[name='업무 기록 (Staging)']");
    const vfKept = await page.waitForSelector("text=/검증 VF-/", { timeout: 15000 }).then(() => true).catch(() => false);
    rec("E24", "새로고침·재로그인 후 대화·업무 기록 상태 유지", n0 > 0 && n0 === n1 && n1 === n2 && vfKept, `메시지 ${n0}→새로고침 ${n1}→재로그인 ${n2} · 검증 번호 유지 ${vfKept}`);
    await logout(page);

    // ---------- 직원 B: 세션 격리 / 범위 제한
    await login(page, "staff.b@demo.local");
    await page.goto(sessUrl);
    await page.waitForTimeout(2500);
    // 추천 문구(.hello)는 고정 예시이므로 제외하고, 실제 대화·근거 패널 내용만 검사
    const bText = await page.evaluate(() => [...document.querySelectorAll(".msg, section[aria-label='업무 기록과 근거']")].map((e) => e.textContent).join(" "));
    const blocked = await page.$(".state.err");
    rec("E11", "타 직원 세션 접근 차단", !bText.includes("시약 교체했고") && !!blocked, `직원A 세션 URL 직접 접근 → 내용 노출 없음 · 오류 표시 ${!!blocked}`);
    const r = await page.request.get(`${BASE}/api/customers`);
    const cs = (await r.json()).items.map((c) => c.canonical_name);
    rec("E12", "직원B 거래처 범위 제한", cs.length === 2, cs.join(", "));
    await logout(page);

    // ---------- 관리자: 업로드 → OCR → 검수 → 승인
    await login(page, "admin@demo.local");
    await shot(page, "09_dashboard_admin");
    await page.goto(`${BASE}/integration`);
    await page.waitForSelector(".steps");
    await page.selectOption("#dt", "SERVICE_REPORT");
    await page.setInputFiles("#files", { name: path.basename(LIVE_FILE), mimeType: "image/png", buffer: fs.readFileSync(LIVE_FILE) }); // 한글 경로 직접 지정은 이 환경 Playwright 에서 누락됨 → 버퍼 전달
    await page.check("#att");
    await page.click("button.btn.pri:text-is('등록')");
    await page.waitForSelector("text=/B-\\d+/", { timeout: 20000 });
    await shot(page, "10_integration_uploaded");
    const up = await page.textContent("main");
    const already = up.includes("DUPLICATE");  // 이전 실행에서 이미 등록된 경우(시드 재실행 전) → 기존 문서로 계속
    rec("E13", "웹 업로드 등록·대사", up.includes("대사 일치"), already ? "이미 등록된 파일 — 중복 차단 후 기존 문서로 진행" : "신규 등록");
    // worker 처리 대기
    let docId = null;
    for (let i = 0; i < 60; i++) {
      const o = await (await page.request.get(`${BASE}/api/integration/overview`)).json();
      const f = o.files.find((x) => x.filename.includes("SR-2026-012"));
      if (f && ["NEEDS_REVIEW", "FAILED", "APPROVED"].includes(f.status)) { docId = f.document_id; break; }
      await page.waitForTimeout(1000);
    }
    rec("E14", "worker 실제 OCR 처리", !!docId, docId || "시간 초과");
    await page.goto(`${BASE}/review?doc=${docId}`);
    await page.waitForURL(/\/review\/[0-9a-f-]{36}/, { timeout: 15000 });
    await page.waitForSelector(".viewer img, .state");
    await page.waitForTimeout(1500);
    await shot(page, "11_review_detail");
    const status = await page.textContent(".head .row");
    let approved = false;
    if (status.includes("검증 통과")) {
      await page.click("button:has-text('승인')");
      await page.waitForSelector("text=/정본 .*SR-/", { timeout: 15000 });
      approved = true;
    }
    rec("E15", "원본 비교 검수 → 승인(검증 통과 시)", approved || status.includes("보완") || status.includes("승인"), approved ? "승인 완료" : `상태: ${status.replace(/\s+/g, " ")}`);
    // 중복 업로드
    await page.goto(`${BASE}/integration`);
    await page.selectOption("#dt", "SERVICE_REPORT");
    await page.setInputFiles("#files", { name: path.basename(LIVE_FILE), mimeType: "image/png", buffer: fs.readFileSync(LIVE_FILE) }); // 한글 경로 직접 지정은 이 환경 Playwright 에서 누락됨 → 버퍼 전달
    await page.check("#att");
    await page.click("button.btn.pri:text-is('등록')");
    await page.waitForSelector("text=/B-\\d+/", { timeout: 20000 });
    rec("E16", "동일 파일 재등록 중복 차단", (await page.textContent("main")).includes("DUPLICATE"), "");
    await page.goto(`${BASE}/review`);
    await page.waitForSelector("table, .state");
    await shot(page, "12_review_queue");
    await page.goto(`${BASE}/quality`);
    await page.waitForSelector(".kpi");
    await shot(page, "13_quality");
    await page.waitForSelector("tbody tr.click", { timeout: 20000 }).catch(() => {});
    const firstCase = await page.$("tbody tr.click");
    if (firstCase) { await firstCase.click(); await page.waitForURL(/\/quality\/.+/); await page.waitForSelector("h2"); await shot(page, "14_quality_case"); }
    rec("E17", "품질 평가 사례 목록·상세", !!firstCase, "");
    await page.goto(`${BASE}/monitor`);
    await page.waitForSelector(".kpi .v");
    const monText = await page.textContent("main");
    await shot(page, "17_monitor");
    await page.click("role=tab[name='컨텍스트·체크포인트']");
    await page.waitForSelector("text=/CK-\\d+|체크포인트가 없습니다/", { timeout: 15000 });
    await shot(page, "18_monitor_checkpoints");
    rec("E21", "운영 모니터링: 업무 큐·압축·검토 필요·MOCK 구분 표시", monText.includes("미처리 업무 큐") && monText.includes("관리자 검토 필요") && monText.includes("모의 모델"), "");
    await page.goto(`${BASE}/settings`);
    await page.waitForSelector("text=사례 분석 파라미터");
    await page.waitForTimeout(800);
    await shot(page, "15_settings");
    rec("E18", "설정: Gateway DEMO·MOCK·제안값 표시", (await page.textContent("main")).includes("PROPOSED") || (await page.textContent("main")).includes("제안값"), "");
    // 폰 폭 확인
    await page.setViewportSize({ width: 400, height: 860 });
    await page.goto(`${BASE}/`);
    await page.waitForSelector(".kpi");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    await shot(page, "16_mobile_dashboard");
    rec("E19", "폰 폭(400px) 가로 스크롤 없음", !overflow, `scrollWidth>${overflow}`);
    // 모바일 업무 기록: 좌측 상단 버튼 → 왼쪽에서 펼침, 메뉴는 우측 상단(Owner 결정 2026-11-27)
    await page.goto(`${BASE}/chat?new=1`);
    await page.waitForSelector(".hello", { timeout: 20000 });
    const btnBox = await page.locator("[aria-label='업무 기록 펼치기']").boundingBox();
    const menuBox = await page.locator("[aria-label='메뉴 열기']").boundingBox();
    await page.click("[aria-label='업무 기록 펼치기']");
    await page.waitForTimeout(500);
    const panel = await page.locator("section[aria-label='업무 기록과 근거']").boundingBox();
    const wrTab = await page.getAttribute("role=tab[name='업무 기록 (Staging)']", "aria-selected");
    await shot(page, "20_mobile_work_record_left");
    await page.click("[aria-label='패널 닫기']");
    await page.waitForTimeout(400);
    const closed = await page.locator("section[aria-label='업무 기록과 근거']").boundingBox();
    rec("E23", "모바일: 좌측 상단 버튼으로 업무 기록 펼침(왼쪽)·메뉴 우측 상단", btnBox.x < 60 && menuBox.x > 300 && panel.x >= -1 && panel.x < 5 && wrTab === "true" && closed.x + closed.width <= 1,
      `btn.x=${Math.round(btnBox.x)} menu.x=${Math.round(menuBox.x)} panel.x=${Math.round(panel.x)} closed.right=${Math.round(closed.x + closed.width)} tab=${wrTab}`);
  } catch (e) {
    rec("E99", "E2E 실행 오류", false, String(e).slice(0, 300));
    await shot(page, "99_error").catch(() => {});
  } finally {
    // 401(로그인 실패 시도)·403/404(의도된 접근 차단 테스트)는 정상 응답이므로 제외
    const relevantErr = consoleErrors.filter((e) => !e.includes("fonts.g") && !e.includes("favicon") && !/status of (401|403|404)/.test(e));
    rec("E20", "브라우저 콘솔 오류 없음", relevantErr.length === 0, relevantErr.slice(0, 5).join(" | ") || "0건");
    fs.writeFileSync(path.join(ROOT, "docs", "qa", "e2e_result.json"), JSON.stringify({ base: BASE, at: new Date().toISOString(), results, consoleErrors }, null, 2));
    await browser.close();
    const fail = results.filter((r) => r.result === "FAIL").length;
    console.log(`\nE2E: ${results.length - fail}/${results.length} PASS`);
    process.exit(fail ? 1 : 0);
  }
})();
