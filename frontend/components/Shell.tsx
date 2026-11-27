"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { Loading, ToastProvider } from "./ui";

export type Me = { user_id: string; email: string; name: string; role: "ADMIN" | "STAFF"; department: string; org_name: string; agent_id: string; policy_version: string };
const MeCtx = createContext<Me | null>(null);
export const useMe = () => useContext(MeCtx) as Me;

const NAV: { href: string; label: string; admin?: boolean; group?: string }[] = [
  { href: "/", label: "업무 현황" },
  { href: "/chat", label: "AI 업무 채팅" },
  { href: "/records", label: "거래처·장비 이력", group: "업무 이력" },
  { href: "/reports", label: "서비스리포트·QC" },
  { href: "/analytics", label: "장애 분석" },
  { href: "/integration", label: "데이터 통합 관리", admin: true, group: "데이터·품질 (관리자)" },
  { href: "/review", label: "원본 비교 검수", admin: true },
  { href: "/quality", label: "품질 평가", admin: true },
  { href: "/settings", label: "설정" },
];

export function Shell({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const path = usePathname();
  const router = useRouter();
  useEffect(() => {
    if (path.startsWith("/login") || me) return;
    api.get<{ authenticated: boolean; user?: Me }>("/api/auth/session").then((s) => {
      if (s.authenticated && s.user) setMe(s.user);
      else router.replace("/login?next=" + encodeURIComponent(location.pathname + location.search));
    }).catch(() => {});
  }, [path, router, me]);
  if (path.startsWith("/login")) return <ToastProvider>{children}</ToastProvider>;
  if (!me) return <Loading what="로그인 확인 중" />;
  const logout = async () => {
    await api.post("/api/auth/logout");
    setMe(null);
    location.href = "/login";
  };
  const isOn = (h: string) => (h === "/" ? path === "/" : path.startsWith(h));
  return (
    <MeCtx.Provider value={me}>
      <ToastProvider>
        <div className="app">
          <nav className="side" aria-label="주 메뉴">
            <div className="brand">Labmediline<small>통합 AI 업무지원 · MVP 1~4단계</small></div>
            {NAV.filter((n) => !n.admin || me.role === "ADMIN").map((n) => (
              <div key={n.href} style={{ display: "contents" }}>
                {n.group && <div className="grp">{n.group}</div>}
                <Link href={n.href} className={isOn(n.href) ? "on" : ""}>{n.label}</Link>
              </div>
            ))}
            <div className="who">
              <span><b>{me.name}</b> · {me.department} · {me.role === "ADMIN" ? "관리자" : "직원"}</span>
              <span className="muted">{me.org_name}</span>
              <span className="muted mono">{me.policy_version}</span>
              <button className="btn sm" onClick={logout}>로그아웃</button>
            </div>
          </nav>
          <main id="main">{children}</main>
        </div>
      </ToastProvider>
    </MeCtx.Provider>
  );
}
