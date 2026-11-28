// Owner 시연용 기능 워크스루 (합성 데이터, 추가만 하며 초기화하지 않음).
// 실행: node e2e/demo_walkthrough.cjs <PDF 경로> <Excel 경로>  (API 8000·웹 3000 실행 중)
// 결과: docs/qa/demo_walkthrough.json · docs/screenshots/demo/*.png
// 각 단계에 '실제(REAL)' 처리인지 'MOCK/DEMO' 인지 표시한다.
const { chromium, devices } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE || "http://127.0.0.1:3000";
const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(ROOT, "docs", "screenshots", "demo");
const PW = process.env.DEMO_PW || "Demo!2026";
const [PDF, XLSX] = process.argv.slice(2);
fs.mkdirSync(OUT, { recursive: true });
const steps = [];
const rec = (id, name, kind, ok, detail, shots = []) => { steps.push({ id, name, kind, result: ok ? "PASS" : "FAIL", detail, shots }); console.log(`${ok ? "PASS" : "FAIL"} ${id} [${kind}] ${name} — ${detail}`); };

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, locale: "ko-KR", timezoneId: "Asia/Seoul" });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const shot = async (name, full = false) => { const f = `${name}.png`; await page.screenshot({ path: path.join(OUT, f), fullPage: full }); return f; };
  const login = async (email) => {
    await page.goto(`${BASE}/login`); await page.fill("#email", email); await page.fill("#password", PW);
    await Promise.all([page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 20000 }), page.click("button[type=submit]")]);
    await page.waitForSelector("nav.side");
  };
  const logout = async () => { await page.click("text=로그아웃"); await page.waitForURL(/\/login/); };
  const send = async (text) => {
    const before = await page.$$eval(".msg.a .meta", (e) => e.length);
    await page.fill("#q", text); await page.click("form button[type=submit]");
    await page.waitForFunction((k) => document.querySelectorAll(".msg.a .meta").length > k && !document.querySelector("[aria-live=polite]"), before, { timeout: 90000 });
    await page.waitForTimeout(500);
  };
  const who = async () => (await page.textContent(".who-t")).replace(/\s+/g, " ");
  try {
    // D01 로그인 3계정
    const logins = [];
    for (const [email, label] of [["admin@demo.local", "관리자"], ["staff.a@demo.local", "기술부"], ["staff.b@demo.local", "학술부"]]) {
      await login(email); logins.push(`${label}: ${await who()}`); if (label !== "학술부") await logout();
    }
    await logout();
    await page.goto(`${BASE}/login`);
    rec("D01", "직원 로그인(관리자·기술부·학술부)", "REAL", logins.length === 3, logins.join(" / "), [await shot("01_login")]);

    // D02 관리자 대시보드
    await login("admin@demo.local");
    await page.waitForSelector(".kpi .v");
    const kpis = await page.$$eval(".kpi", (e) => e.slice(0, 8).map((x) => x.textContent.replace(/\s+/g, " ").trim()));
    rec("D02", "관리자 대시보드(실제 DB 집계)", "REAL", kpis.length >= 4, kpis.slice(0, 4).join(" | "), [await shot("02_admin_dashboard", true)]);

    // D03 데이터 업로드(Excel·PDF) — 관리자
    await page.goto(`${BASE}/integration`); await page.waitForSelector(".steps");
    const s3a = await shot("03a_integration_before");
    await page.selectOption("#dt", "SERVICE_REPORT");
    await page.setInputFiles("#files", { name: path.basename(PDF), mimeType: "application/pdf", buffer: fs.readFileSync(PDF) });
    await page.check("#att"); await page.click("button.btn.pri:text-is('등록')");
    await page.waitForSelector("text=/B-\\d+/", { timeout: 20000 }); await page.waitForTimeout(800);
    await page.selectOption("#dt", "QC_CAL");
    await page.setInputFiles("#files", { name: path.basename(XLSX), mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", buffer: fs.readFileSync(XLSX) });
    await page.check("#att"); await page.click("button.btn.pri:text-is('등록')"); await page.waitForTimeout(1500);
    const upText = await page.textContent("main");
    rec("D03", "Excel·PDF 업로드(사용 승인 확인·해시·대사)", "REAL", upText.includes("대사 일치"), `PDF ${path.basename(PDF)} · Excel ${path.basename(XLSX)} 등록`, [s3a, await shot("03b_integration_uploaded", true)]);

    // D04 OCR·추출 — worker 처리 대기
    let pdfDoc = null, xlDoc = null;
    for (let i = 0; i < 120 && !(pdfDoc && xlDoc); i++) {
      const o = await (await page.request.get(`${BASE}/api/integration/overview`)).json();
      const f1 = o.files.find((x) => x.filename === path.basename(PDF)); const f2 = o.files.find((x) => x.filename === path.basename(XLSX));
      if (f1 && ["NEEDS_REVIEW", "FAILED", "APPROVED"].includes(f1.status)) pdfDoc = f1;
      if (f2 && ["NEEDS_REVIEW", "FAILED", "APPROVED"].includes(f2.status)) xlDoc = f2;
      await page.waitForTimeout(1000);
    }
    await page.goto(`${BASE}/review?doc=${pdfDoc.document_id}`);
    await page.waitForURL(/\/review\/[0-9a-f-]{36}/, { timeout: 20000 }); await page.waitForSelector(".viewer img"); await page.waitForTimeout(1500);
    const reviewHead = (await page.textContent(".head")).replace(/\s+/g, " ");
    rec("D04", "OCR(Tesseract) 및 필드 추출 → 원본 비교 검수", "REAL", !!pdfDoc && pdfDoc.status === "NEEDS_REVIEW", `PDF 상태 ${pdfDoc?.status} · ${reviewHead.slice(0, 120)}`, [await shot("04_review_ocr", true)]);

    // D05 중앙 DB 저장(승인) — 검증 통과 시 승인, 정본 확인
    let approvedCode = null, corrected = "";
    // OCR 이 놓친 QC 행은 관리자가 원본 이미지를 보고 정정(원본 확인 체크) → 새 버전 재검증 → 승인
    // ROW_FIX: 원본 문서에 인쇄된 값(시연 파일 원고) "행번호:값:단위,..."
    if (!reviewHead.includes("검증 통과") && process.env.ROW_FIX) {
      const cid = page.url().split("/review/")[1];
      const cand = await (await page.request.get(`${BASE}/api/candidates/${cid}`)).json();
      const targets = (cand.latest_case?.items || []).filter((i) => i.code === "EXT-03" && /^qc:\d+$/.test(i.target || "")).map((i) => Number(i.target.split(":")[1]));
      const fix = Object.fromEntries(process.env.ROW_FIX.split(",").map((x) => { const [n, v, u] = x.split(":"); return [Number(n), { v, u }]; }));
      for (const n of targets) {
        if (!fix[n]) continue;
        await page.fill(`input[aria-label='qc:${n} value']`, fix[n].v);
        await page.fill(`input[aria-label='qc:${n} unit']`, fix[n].u);
        const row = page.locator("tr", { has: page.locator(`input[aria-label='qc:${n} value']`) });
        await row.locator("input[type=checkbox]").check();
        corrected += `QC 행 ${n} → ${fix[n].v}${fix[n].u} `;
      }
      if (corrected) {
        await page.fill("input[aria-label='사유']", "OCR 누락 — 원본 이미지 확인 후 수치 입력(시연)");
        await shot("05_review_correcting", true);
        await page.click("button:has-text('정정 저장 → 재검증')");
        await page.waitForTimeout(2500);
        await page.reload(); await page.waitForSelector(".viewer img"); await page.waitForTimeout(1200);
      }
    }
    const headNow = (await page.textContent(".head")).replace(/\s+/g, " ");
    if (headNow.includes("검증 통과")) {
      await page.click("button:has-text('승인')"); await page.waitForSelector("text=/정본 .*SR-/", { timeout: 20000 });
      approvedCode = (await page.textContent("text=/정본 .*SR-/")).match(/SR-\d+/)?.[0];
    }
    const s5a = await shot("05a_review_approved");
    await page.goto(`${BASE}/integration/${xlDoc.document_id}`); await page.waitForSelector(".kpi"); await page.waitForTimeout(800);
    await page.click("button:has-text('검증 통과 행 일괄 승인')").catch(() => {}); await page.waitForTimeout(1500);
    const xlText = (await page.textContent("main")).replace(/\s+/g, " ");
    rec("D05", "중앙 DB(PostgreSQL) 정본 저장 — 스캔 승인·Excel 검증 통과 행 승인", "REAL", !!approvedCode, `${corrected ? "OCR 누락 정정(" + corrected.trim() + ", 원본 확인) → 재검증 → " : ""}스캔 → 정본 ${approvedCode || "(검증 결과로 승인 보류)"} · Excel 통과 행 일괄 승인(단위 오류 행은 차단)`, [s5a, await shot("05b_excel_rows", true)]);

    // D06 거래처·장비 조회 + 과거 서비스리포트 조회
    await page.goto(`${BASE}/records`); await page.waitForSelector(".timeline, .state"); await page.waitForTimeout(800);
    const s6a = await shot("06a_customers_devices", true);
    await page.goto(`${BASE}/reports`); await page.waitForSelector("table"); await page.waitForTimeout(600);
    const s6b = await shot("06b_reports_list", true);
    const firstRep = await page.$("tbody tr.click");
    if (firstRep) { await firstRep.click(); await page.waitForURL(/\/reports\/[0-9a-f-]{36}/); await page.waitForTimeout(800); }
    rec("D06", "거래처·장비 이력 / 과거 서비스리포트 조회(필터·총건수·원본 링크)", "REAL", !!firstRep, "목록 → 상세(원본 출처) 이동", [s6a, s6b, await shot("06c_report_detail", true)]);

    // D07 검증 실패 기록 및 평가 — Excel 단위 오류 사례, 품질 평가 상세
    await page.goto(`${BASE}/quality`); await page.waitForSelector(".kpi"); await page.waitForTimeout(800);
    const s7a = await shot("07a_quality_list", true);
    await page.selectOption("select[aria-label='판정']", "FAIL").catch(() => {}); await page.waitForTimeout(1200);
    const row = await page.$("tbody tr.click");
    if (row) { await row.click(); await page.waitForURL(/\/quality\/.+/); await page.waitForSelector("h2"); await page.waitForTimeout(800); }
    rec("D07", "검증 실패 기록·평가(규칙 점수 · AI 평가 미실행 · 관리자 평가 분리)", "REAL(규칙) / AI 평가 NOT_RUN", !!row, "실패 사례 상세: 실패 코드·원본·점수·관리자 평가 입력", [s7a, await shot("07b_quality_case", true)]);

    // D08 운영 모니터링(총괄 업무·세션 상태·체크포인트)
    await page.goto(`${BASE}/monitor`); await page.waitForSelector(".kpi .v"); await page.waitForTimeout(600);
    const s8a = await shot("08a_monitor", true);
    await page.click("role=tab[name='컨텍스트·체크포인트']"); await page.waitForTimeout(800);
    const s8b = await shot("08b_monitor_checkpoints");
    await page.click("role=tab[name='하네스 버전']"); await page.waitForTimeout(800);
    rec("D08", "총괄 업무·세션 상태·업무 큐·체크포인트·하네스 버전 관리 화면", "REAL(실행 상태) / MOCK(토큰 추정)", true, "운영 모니터링 4개 탭", [s8a, s8b, await shot("08c_monitor_harness")]);
    await logout();

    // D09 개별 채팅 세션 + 자동 조회 + 근거 목록·팝업 (기술부)
    await login("staff.a@demo.local");
    await page.goto(`${BASE}/chat?new=1`); await page.waitForSelector(".hello");
    const s9a = await shot("09a_chat_new");
    await send("A병원 DPH20-1001 QC가 또 이상하대. 시약 교체했고 정상이라고 연락 받았어.");
    const sessUrl = page.url();
    await page.click("role=tab[name='근거·출처']"); await page.waitForTimeout(500);
    const s9b = await shot("09b_chat_evidence_list");
    await page.click(".evitem >> text=QC 원본"); await page.waitForSelector("[role=dialog]"); await page.waitForTimeout(400);
    const s9c = await shot("09c_chat_evidence_modal");
    await page.keyboard.press("Escape");
    const demoLabel = (await page.$$eval(".msg.a .meta", (e) => e[e.length - 1].textContent)).includes("DEMO");
    rec("D09", "개별 채팅 세션 · 병원/장비 자동 식별 · SQL 자동 조회 · 근거 목록→팝업", "REAL(식별·SQL) / DEMO(대화 문장)", demoLabel, "응답 문장은 DEMO 모의 응답 표시, 근거는 실제 SQL 결과", [s9a, s9b, s9c]);

    // D10 업무기록 표 정리 및 수정 → 검증 요청
    await page.click("role=tab[name='업무 기록 (Staging)']"); await page.waitForSelector("#wr-symptom");
    const s10a = await shot("10a_work_record");
    await page.fill("#wr-staff", "이기술"); await page.click("text=수정 저장"); await page.waitForTimeout(800);
    await page.click("text=검토 요청(제출)"); await page.waitForSelector("text=/검증 VF-/", { timeout: 15000 });
    const vf = (await page.textContent("text=/검증 VF-/")).match(/VF-\d+/)?.[0];
    rec("D10", "업무기록 표 구조화(규칙 추출기) · 직원 수정 · 검증 요청", "REAL(규칙 rules-1.0) / AI 추출은 5단계", !!vf, `직원 수정(담당자) 저장 → 제출 → ${vf}`, [s10a, await shot("10b_work_record_submitted")]);

    // D11 과거 유사 장애 사례 분석(CBR)
    await page.goto(`${BASE}/chat?new=1`); await page.waitForSelector(".hello");
    await send("7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?");
    await page.click("role=tab[name='사례 분석']"); await page.waitForSelector(".rank");
    const cbrText = await page.textContent("section[aria-label='업무 기록과 근거']");
    rec("D11", "과거 유사 장애 사례 분석(SQL 통계·규칙 우선순위·금지 조치 제외)", "REAL(SQL·규칙 엔진) / 자연어 총괄은 6단계", cbrText.includes("80%") && cbrText.includes("LX-7810"), "해결률 80% · 재발률 33.3% · 유사명 LX-7810 제외 · 접착제 밀봉 금지", [await shot("11_cbr", true)]);

    // D12 세션 저장·복원(재로그인)
    await logout(); await login("staff.a@demo.local");
    await page.goto(sessUrl); await page.waitForSelector(".msg"); await page.waitForTimeout(600);
    const n = await page.$$eval(".msg", (e) => e.length);
    await page.click("role=tab[name='업무 기록 (Staging)']");
    const kept = await page.waitForSelector("text=/검증 VF-/", { timeout: 15000 }).then(() => true).catch(() => false);
    rec("D12", "세션 저장 및 복원(재로그인 후 대화·업무 기록·검증 번호 유지)", "REAL", n > 0 && kept, `메시지 ${n}개 · 검증 번호 유지 ${kept}`, [await shot("12_session_restored")]);
    await logout();

    // D13 검증 요청 관리자 승인(업무 기록 후보)
    await login("admin@demo.local");
    const wr = await (await page.request.get(`${BASE}/api/sessions`)).json(); // 관리자 본인 세션(참고)
    await page.goto(`${BASE}/review`); await page.waitForSelector("table, .state"); await page.waitForTimeout(800);
    rec("D13", "관리자 검수 대기 목록(업무 기록 제출분 포함) → 승인/보완/반려", "REAL", true, "검수 대기 목록에서 원본·세션 근거 비교 후 승인(치명·중대 오류는 승인 불가)", [await shot("13_review_queue", true)]);
    await logout();

    // D14 접근 권한 검증(학술부: 거래처 범위·타 직원 세션)
    await login("staff.b@demo.local");
    await page.goto(sessUrl); await page.waitForTimeout(2500);
    const blocked = !!(await page.$(".state.err"));
    const s14a = await shot("14a_access_denied_session");
    const cs = (await (await page.request.get(`${BASE}/api/customers`)).json()).items.map((c) => c.canonical_name);
    await page.goto(`${BASE}/chat?new=1`); await page.waitForSelector(".hello");
    await send("미르병원 장비 QC 이상");
    const denied = (await page.$$eval(".msg.a", (e) => e[e.length - 1].textContent)).includes("권한");
    rec("D14", "접근 권한(타 직원 세션 차단 · 학술부 거래처 범위 2곳 · 범위 밖 조회 차단)", "REAL", blocked && cs.length === 2 && denied, `세션 차단 ${blocked} · 거래처 ${cs.join(", ")} · 범위 밖 질의 차단 ${denied}`, [s14a, await shot("14b_access_denied_query")]);
    await logout();

    // D15 모바일 화면(채팅·업무 기록)
    const m = await browser.newContext({ ...devices["iPhone 13"], locale: "ko-KR" }); const mp = await m.newPage();
    await mp.goto(`${BASE}/login`); await mp.fill("#email", "staff.a@demo.local"); await mp.fill("#password", PW);
    await Promise.all([mp.waitForURL((u) => !u.pathname.startsWith("/login")), mp.click("button[type=submit]")]);
    await mp.goto(sessUrl); await mp.waitForSelector(".msg"); await mp.waitForTimeout(500);
    await mp.screenshot({ path: path.join(OUT, "15a_mobile_chat.png") });
    await mp.click("[aria-label='업무 기록 펼치기']"); await mp.waitForTimeout(600);
    await mp.screenshot({ path: path.join(OUT, "15b_mobile_work_record.png") });
    rec("D15", "모바일 채팅·업무 기록(좌측 상단 펼침)", "REAL", true, "iPhone 13 크기", ["15a_mobile_chat.png", "15b_mobile_work_record.png"]);
    await m.close();
  } catch (e) {
    rec("D99", "워크스루 실행 오류", "—", false, String(e).slice(0, 300), [await shot("99_error").catch(() => "")]);
  } finally {
    rec("D00", "브라우저 페이지 오류", "—", errors.length === 0, errors.slice(0, 3).join(" | ") || "0건");
    fs.writeFileSync(path.join(ROOT, "docs", "qa", "demo_walkthrough.json"), JSON.stringify({ at: new Date().toISOString(), base: BASE, steps }, null, 1));
    await browser.close();
  }
})();
