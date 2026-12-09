// REC-09 (AF-12): 화면 단위 E2E — 직접 대화형 에이전트 전환(R1) 이후 화면 기준. 외부 AI 호출 없음(채팅 전송 안 함).
// 사용: node e2e/rec09_pages.cjs [BASE_URL]  · 결과: docs/qa/e2e_rec09.json (캡처는 저장하지 않음)
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const BASE = process.argv[2] || "http://127.0.0.1:3000";
const PW = "Demo!2026";
const results = [];
const rec = (id, name, pass, detail) => { results.push({ id, name, result: pass ? "PASS" : "FAIL", detail }); console.log(`${pass ? "PASS" : "FAIL"} ${id} ${name} — ${detail}`); };

async function login(page, email) {
  await page.goto(`${BASE}/login`);
  await page.fill("#email", email);
  await page.fill("#password", PW);
  await Promise.all([page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 30000 }), page.click("button[type=submit]")]);
  await page.waitForSelector("nav.side", { timeout: 30000 });
}

const ADMIN_PAGES = [["/dashboard", "대시보드"], ["/chat", "AI 채팅"], ["/records", "거래처·장비"], ["/reports", "서비스 리포트·QC"], ["/review", "검수"],
  ["/direct-records", "직원 등록 업무자료"], ["/activities", "업무 활동"], ["/comparisons", "장비 비교검사"], ["/knowledge", "대화 지식"],
  ["/integration", "데이터 통합"], ["/hermes", "Hermes"], ["/sr-diagnostics", "SR 진단"], ["/users", "직원 관리"]];
const STAFF_PAGES = [["/chat", "AI 채팅"], ["/records", "거래처·장비"], ["/activities", "업무 활동"], ["/comparisons", "장비 비교검사"], ["/personal-agent", "개인 비서"]];

async function visit(page, url, errs) {
  const before = errs.length;
  let res = null;
  try {
    res = await page.goto(`${BASE}${url}`, { waitUntil: "domcontentloaded" });
    await page.waitForLoadState("networkidle", { timeout: 30000 }).catch(() => {});
  } catch (e) { errs.push("goto: " + String(e).slice(0, 150)); }
  const body = (await page.textContent("body").catch(() => "")) || "";
  const crash = /Application error|Unhandled Runtime Error|client-side exception/.test(body);
  const kicked = new URL(page.url()).pathname.startsWith("/login");
  return { ok: !!res && res.status() < 400 && !crash && !kicked && body.trim().length > 20, status: res && res.status(), newErrors: errs.slice(before) };
}

(async () => {
  const browser = await chromium.launch();
  for (const [email, pages, tag] of [["admin@demo.local", ADMIN_PAGES, "A"], ["staff.a@demo.local", STAFF_PAGES, "S"]]) {
    const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 } });
    const page = await ctx.newPage();
    const errs = [];
    page.on("console", (m) => { if (m.type() === "error" && !/favicon|401|403|404/.test(m.text())) errs.push(m.text().slice(0, 200)); });
    page.on("pageerror", (e) => errs.push("pageerror: " + String(e).slice(0, 200)));
    await login(page, email);
    let i = 0;
    for (const [url, name] of pages) {
      i += 1;
      const r = await visit(page, url, errs);
      rec(`${tag}${String(i).padStart(2, "0")}`, `${email} ${name}`, r.ok && r.newErrors.length === 0, `HTTP ${r.status}${r.newErrors.length ? " · " + r.newErrors.join(" | ") : ""}`);
    }
    if (tag === "A") {   // 직원 관리 화면 없이 관리자 전용 메뉴 확인
      const r = await visit(page, "/comparisons", errs);
      const sel = await page.$("select[aria-label=상태]");
      rec("A90", "비교검사 관리자 상태 선택·병원별 목록", r.ok && !!sel, sel ? "상태 선택 표시" : "상태 선택 없음");
    } else {
      await page.goto(`${BASE}/comparisons`);
      await page.waitForLoadState("networkidle").catch(() => {});
      const sel = await page.$("select[aria-label=상태]");
      rec("S90", "직원은 비교검사 상태 선택 없음(승인분만)", !sel, sel ? "상태 선택이 보임" : "승인분만");
      await page.goto(`${BASE}/users`);
      await page.waitForLoadState("networkidle").catch(() => {});
      const navUsers = await page.$("nav.side a[href='/users']");
      rec("S91", "직원 메뉴에 관리자 화면 없음", !navUsers, navUsers ? "직원 관리 메뉴 노출" : "숨김");
    }
    await ctx.close();
  }
  await browser.close();
  const out = path.resolve(__dirname, "..", "docs", "qa", "e2e_rec09.json");
  fs.writeFileSync(out, JSON.stringify({ base: BASE, at: new Date().toISOString(), pass: results.filter((r) => r.result === "PASS").length, total: results.length, results }, null, 2));
  process.exit(results.every((r) => r.result === "PASS") ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(2); });
