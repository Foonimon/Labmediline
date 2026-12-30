"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Splitter, useLayoutPrefs } from "./Layout";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { api } from "@/lib/api";
import { Loading, ToastProvider } from "./ui";
import { RepairAlert } from "./RepairNotice";
import { LoginNotice } from "./LoginNotice";

export type Me = { user_id: string; email: string; name: string; role: "ADMIN" | "STAFF" | "SUPERVISOR"; supervisor?: boolean; department: string; org_name: string; agent_id: string; policy_version: string; must_change_password?: boolean; is_owner?: boolean; test_ai?: { provider: string; label: string; model: string; fallback?: string }[]; ai_models?: { provider: string; family: string; model: string; available: boolean; reason: string }[] };
const MeCtx = createContext<Me | null>(null);
export const useMe = () => useContext(MeCtx) as Me;

/** 사이드바 하단 "최근 대화" 슬롯 — 채팅 화면이 세션 목록을 여기에 렌더링한다(모바일 드로어에도 동일 표시). */
export function SideSlot({ children }: { children: ReactNode }) {
  const [el, setEl] = useState<HTMLElement | null>(null);
  useEffect(() => setEl(document.getElementById("side-slot")), []);
  return el ? createPortal(children, el) : null;
}
/** 드로어 닫기 — 모바일에서 세션 선택 후 호출 */
export const closeDrawer = () => document.documentElement.removeAttribute("data-drawer");

const NAV: { href: string; label: string; icon: string; admin?: boolean; group?: string; oversight?: boolean }[] = [
  { href: "/personal-agent", label: "오늘 · 브리핑·확인할 것", icon: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM5 20c0-3 3-6 7-6s7 3 7 6", group: "오늘" },
  { href: "/requests", label: "온라인 접수(실시간)", icon: "M4 13l3-8h10l3 8v6H4zM4 13h5l1 3h4l1-3h5" },
  { href: "/practical-team", label: "업무 현황(미처리·마감)", icon: "M4 13h6V4H4zm10 7h6V4h-6zM4 20h6v-4H4z" },
  { href: "/chat", label: "AI 업무 채팅", icon: "M4 5h16v11H8l-4 4z", group: "AI 채팅" },
  { href: "/knowledge", label: "사내 지식(대화 저장)", icon: "M4 4h12l4 4v12H4zM8 10h8M8 14h8M8 18h5" },
  { href: "/manuals", label: "장비 매뉴얼·파라미터", icon: "M5 4h10a4 4 0 0 1 4 4v12H9a4 4 0 0 1-4-4zM9 8h6M9 12h6" },
  { href: "/graph", label: "지식 그래프", icon: "M5 6a2 2 0 1 0 0 .01M19 6a2 2 0 1 0 0 .01M12 18a2 2 0 1 0 0 .01M6.5 7.5 11 16.5M17.5 7.5 13 16.5M7 6h10" },
  { href: "/records", label: "거래처·장비 이력", icon: "M5 4h14v16H5zM8 8h8M8 12h8M8 16h5", group: "거래처" },
  { href: "/analytics", label: "장애 분석", icon: "M4 20V10m6 10V4m6 16v-7m4 7H3" },
  { href: "/changes", label: "정보 정정 요청", icon: "M4 20h4L19 9l-4-4L4 16zM14 6l4 4" },
  { href: "/reports", label: "서비스리포트·QC", icon: "M7 3h7l5 5v13H7zM14 3v5h5", group: "기록" },
  { href: "/calls", label: "콜 접수·처리", icon: "M6 3h3l2 5-2 1a11 11 0 0 0 5 5l1-2 5 2v3a2 2 0 0 1-2 2A16 16 0 0 1 4 5a2 2 0 0 1 2-2z" },
  { href: "/direct-records", label: "직원 등록 업무 자료", icon: "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h4" },
  { href: "/comparisons", label: "장비 비교검사", icon: "M4 19h16M7 16V8m5 8V5m5 11v-6" },
  { href: "/activities", label: "업무 활동", icon: "M4 19h16M6 16l4-5 3 3 5-7" },
  { href: "/", label: "기존 데이터 현황", icon: "M4 5h16v14H4zM4 10h16" },
  { href: "/dashboard", label: "캘린더(개인·팀 일정)", icon: "M4 6h16v14H4zM4 10h16M8 3v4m8-4v4", group: "일정" },
  { href: "/oversight", label: "직원 활용 현황", icon: "M4 20V10m5 10V4m5 16v-8m5 8V7", oversight: true, group: "관리" },
  { href: "/integration", label: "데이터 통합 관리", icon: "M12 3v12m0 0-4-4m4 4 4-4M4 17v3h16v-3", group: "데이터·품질" },   // Owner 2026-12-21: 전 직원
  { href: "/ops-load", label: "운영 자료 적재", icon: "M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01", admin: true },
  { href: "/asset-reconcile", label: "자산 대장 대조", icon: "M4 6h16M4 12h16M4 18h10M18 16l2 2 3-4", admin: true },
  { href: "/hermes", label: "중앙 AI (Hermes)", icon: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5", admin: true },
  { href: "/sr-transcript", label: "SR 전산화본 가져오기", icon: "M7 3h7l5 5v13H7zM14 3v5h5M10 14l2 2 4-4", admin: true },
  { href: "/sr-customers", label: "SR 거래처 후보(미연결)", icon: "M4 6h16M4 12h10M4 18h7M17 15l2 2 3-3", admin: true },
  { href: "/sr-diagnostics", label: "SR 진단(후보 건수·보완 사유)", icon: "M4 20h16M6 16V9m5 7V5m5 11v-4", admin: true },
  { href: "/sr-reprocess", label: "SR OCR 재분석", icon: "M7 3h7l5 5v13H7zM14 3v5h5M9 15a3 3 0 1 0 6 0 3 3 0 0 0-6 0", admin: true },
  { href: "/review", label: "원본 비교 검수", icon: "M3 12s3-7 9-7 9 7 9 7-3 7-9 7-9-7-9-7zm9 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", admin: true },
  { href: "/quality", label: "품질 평가", icon: "M5 12l4 4 10-10", admin: true },
  { href: "/monitor", label: "운영 모니터링", icon: "M3 12h4l3-8 4 16 3-8h4", admin: true },
  { href: "/users", label: "직원 계정", icon: "M16 11a4 4 0 1 0-8 0M4 20c0-3 4-5 8-5s8 2 8 5", admin: true },
  { href: "/account", label: "내 계정", icon: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM5 20c0-3.5 3-6 7-6s7 2.5 7 6", group: "계정" },
  { href: "/settings", label: "설정", icon: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM4 12h2m12 0h2M12 4v2m0 12v2" },
];
export const Ico = ({ d, size = 18 }: { d: string; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
);

// Owner 2026-12-21: 고객사 관리자 = 관리자 화면(기록·일정·관리·데이터 품질) 조회·쓰기. Hermes·SR 전산화본·SR 거래처 후보·SR OCR 재분석·채팅은 제외.
const SV_NAV = ["/reports", "/requests", "/calls", "/direct-records", "/comparisons", "/activities", "/", "/dashboard", "/oversight",
  "/integration", "/ops-load", "/asset-reconcile", "/sr-diagnostics", "/review", "/quality", "/monitor", "/users", "/account"];
const SV_EXTRA = ["/records"];   // 기록 화면에서 이어지는 거래처·장비 상세(메뉴에는 없음)
const svAllowed = (path: string) => [...SV_NAV, ...SV_EXTRA].some((p) => (p === "/" ? path === "/" : path === p || path.startsWith(p + "/")));

// 로그인 없이 여는 화면: 로그인, 거래처 설치·AS 신청(Owner 2026-12-23)
const isPublic = (path: string) => path.startsWith("/login") || path === "/request" || path === "/request/status";

export function Shell({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const path = usePathname();
  useLayoutPrefs(me?.user_id);
  const router = useRouter();
  useEffect(() => {
    if (isPublic(path) || me) return;
    api.get<{ authenticated: boolean; user?: Me }>("/api/auth/session").then((s) => {
      if (s.authenticated && s.user) setMe(s.user);
      else router.replace("/login?next=" + encodeURIComponent(location.pathname + location.search));
    }).catch(() => {});
  }, [path, router, me]);
  useEffect(() => { closeDrawer(); }, [path]);
  const [wrDot, setWrDot] = useState(false);
  useEffect(() => {
    const on = () => setWrDot(true);
    window.addEventListener("lml:wr-updated", on);
    return () => window.removeEventListener("lml:wr-updated", on);
  }, []);
  // Owner 2026-12-14: 에이전트 탭 빨간 점 — 답해야 할 질문·읽지 않은 브리핑·미처리 업무 건수(1분마다, 화면 이동 때 갱신)
  const [badge, setBadge] = useState<{ total: number; questions: number; briefings_unread: number; tasks_open: number; requests_new?: number; repair_in?: any[] } | null>(null);
  // 고객사 관리자(SUPERVISOR): 허용 화면 밖 주소로 오면 직원 활용 현황으로 보낸다.
  const sv = me?.role === "SUPERVISOR";
  useEffect(() => {
    if (sv && !svAllowed(path)) router.replace("/oversight");
  }, [sv, path, router]);
  useEffect(() => {
    if (!me || sv) return;
    let alive = true;
    const load = () => api.get<any>("/api/me/badges").then((b) => { if (alive) setBadge(b); }).catch(() => undefined);
    load();
    const t = setInterval(load, 60_000);
    window.addEventListener("lml:badges", load);
    return () => { alive = false; clearInterval(t); window.removeEventListener("lml:badges", load); };
  }, [me, path]);
  if (isPublic(path)) return <ToastProvider>{children}</ToastProvider>;
  if (!me) return <Loading what="로그인 확인 중" />;
  const logout = async () => {
    await api.post("/api/auth/logout");
    setMe(null);
    location.href = "/login";
  };
  const isOn = (h: string) => (h === "/" ? path === "/" : path.startsWith(h));
  const cur = NAV.find((n) => isOn(n.href));
  const toggle = () => document.documentElement.toggleAttribute("data-drawer");
  return (
    <MeCtx.Provider value={sv ? { ...me, role: "ADMIN", supervisor: true } : me}>
      <ToastProvider>
        <LoginNotice />
        <div className="app">
          <header className="topbar">
            {path.startsWith("/chat") ? (
              <button className="icon-btn wr-btn" aria-label="업무 기록 펼치기" onClick={() => { setWrDot(false); window.dispatchEvent(new Event("lml:toggle-panel")); }}>
                <Ico d="M4 4h16v16H4zM9 4v16M12 9h5M12 13h5" size={20} />{wrDot && <i className="upd-dot" aria-label="업무 기록 갱신됨" />}
              </button>
            ) : <span className="icon-btn" aria-hidden="true" />}
            <span className="tb-title">{cur?.label || "Labmediline"}</span>
            {sv ? <span className="icon-btn" aria-hidden="true" /> : <button className="icon-btn" aria-label="새 대화 시작" onClick={() => (path.startsWith("/chat") ? window.dispatchEvent(new Event("lml:new-chat")) : router.push("/chat?new=1"))}><Ico d="M12 5v14M5 12h14" size={20} /></button>}
            <button className="icon-btn" aria-label="메뉴 열기" onClick={toggle}><Ico d="M4 7h16M4 12h16M10 17h10" size={20} /></button>
          </header>
          <div className="scrim" onClick={closeDrawer} aria-hidden="true" />
          <nav className="side" aria-label="주 메뉴" data-size="side-w">
            <div className="brand"><span className="mark" aria-hidden="true" />Labmediline<small>통합 AI 업무지원 · MVP</small></div>
            <div className="nav-links">
            {NAV.filter((n) => (sv ? SV_NAV.includes(n.href) : n.oversight ? me.role === "ADMIN" : !n.admin || me.role === "ADMIN")).map((n) => (
                <div key={n.href} style={{ display: "contents" }}>
                  {n.group && <div className="grp">{n.group}</div>}
                  <Link href={n.href} className={isOn(n.href) ? "on" : ""}><Ico d={n.icon} />{n.label}
                    {n.href === "/personal-agent" && badge && badge.total > 0 && <span className="nav-badge" aria-label={`확인할 것 ${badge.total}건`}
                      title={`답해야 할 질문 ${badge.questions} · 읽지 않은 브리핑 ${badge.briefings_unread} · 미처리 업무 ${badge.tasks_open}`}>{badge.total > 99 ? "99+" : badge.total}</span>}
                    {n.href === "/chat" && badge && badge.questions > 0 && <span className="nav-badge" aria-label={`답해야 할 질문 ${badge.questions}건`} title="답해야 할 질문">{badge.questions}</span>}
                    {n.href === "/requests" && badge && (badge.requests_new || 0) > 0 && <span className="nav-badge" aria-label={`처리할 신청 ${badge.requests_new}건`} title="아직 아무도 맡지 않았거나 내가 맡은 신청">{badge.requests_new}</span>}</Link>
                </div>
              ))}
            </div>
            <Splitter k="slot-h" axis="y" invert className="inflow" label="메뉴와 대화 목록 경계 높이 조절" />
            <div id="side-slot" className="side-slot" data-size="slot-h" />
            <Splitter k="side-w" axis="x" label="좌측 메뉴 너비 조절" />
            <div className="who">
              <span className="avatar" aria-hidden="true">{me.name.slice(0, 1)}</span>
              <span className="who-t"><b>{me.name}</b><small>{me.department} · {me.role === "ADMIN" ? "관리자" : me.role === "SUPERVISOR" ? "고객사 관리자" : "직원"} · {me.org_name}</small></span>
              <button className="btn sm ghost" onClick={logout}>로그아웃</button>
            </div>
          </nav>
          <main id="main" className={path.startsWith("/chat") ? "main chatmain" : "main"}>
            <RepairAlert items={badge?.repair_in || []} userId={me.user_id} />
            {me.must_change_password && !path.startsWith("/account") && <div className="note mc-banner" style={{ margin: "8px 0" }}>임시 비밀번호로 로그인했습니다. <Link href="/account"><b>내 계정에서 비밀번호를 바꿔 주세요 →</b></Link></div>}
            {sv && <div className="note mc-banner" style={{ margin: "8px 0" }}>고객사 관리자 계정 — 관리자 화면(기록·일정·관리·데이터 품질)을 조회·등록·승인할 수 있습니다. 직원과 AI 의 대화 내용은 표시되지 않고, 관리자 권한 부여는 할 수 없습니다.</div>}
            {sv && !svAllowed(path) ? <Loading what="직원 활용 현황으로 이동 중" /> : children}</main>
        </div>
      </ToastProvider>
    </MeCtx.Provider>
  );
}
