"use client";
/**
 * 업무 현황 — 팀 전체 일정 한눈에(기획서 v2.4 §2·C21, Owner 2026-12-15).
 * 누구나 열람. 일반 팀원에게는 팀원·날짜별 '외근'·'휴가' 상태만 보인다(병원·사유·메모·시간은 서버가 빼고 보냄).
 * 관리자·실무 팀장(담당 부서)에게는 상세까지. 변경은 캘린더에서 기존 권한대로.
 */
import Link from "next/link";
import { useState } from "react";
import { qs } from "@/lib/api";
import { Guard, useApi } from "./ui";

const KIND: Record<string, string> = { VISIT: "방문", CONTACT: "연락", ETC: "기타", TASK: "업무", MEETING: "회의", LEAVE: "휴가" };
const kstToday = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
const shift = (iso: string, n: number) => { const [y, m, d] = iso.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10); };
const label = (iso: string) => { const [y, m, d] = iso.split("-").map(Number); const wd = new Date(Date.UTC(y, m - 1, d)).getUTCDay(); return { md: `${m}/${d}`, wd: "일월화수목금토"[wd], weekend: wd === 0 || wd === 6 }; };

export function TeamWeek() {
  const [start, setStart] = useState<string | null>(null);   // null = 이번 주(서버가 월요일 계산)
  const [dept, setDept] = useState("");
  const q = useApi<any>("/api/team/week" + qs(start ? { start, days: 7 } : { days: 7 }));
  const today = kstToday();
  return (
    <section className="panel">
      <Guard q={q} what="팀 일정을 불러오는 중">{(d: any) => {
        const depts = Array.from(new Set((d.members as any[]).map((m) => m.department).filter(Boolean))) as string[];
        const rows = (d.members as any[]).filter((m) => !dept || m.department === dept);
        return <>
          <div className="td-bar">
            <button className="btn sm" onClick={() => setStart(shift(d.start, -7))} aria-label="지난주">◀</button>
            <b className="lbl">{label(d.days[0]).md} ~ {label(d.days[d.days.length - 1]).md} 팀 일정</b>
            <button className="btn sm" onClick={() => setStart(shift(d.start, 7))} aria-label="다음 주">▶</button>
            {start && <button className="btn sm ghost" onClick={() => setStart(null)}>이번 주</button>}
            {depts.length > 0 && <select className="input" aria-label="부서" value={dept} onChange={(e) => setDept(e.target.value)} style={{ maxWidth: 150 }}>
              <option value="">전체 부서</option>{depts.map((x) => <option key={x}>{x}</option>)}</select>}
            <Link href="/dashboard" className="btn sm sp">캘린더에서 수정</Link>
          </div>
          <p className="note" style={{ margin: "4px 0 8px" }}>{d.view === "STATUS_ONLY" ? "팀원의 외근·휴가 상태만 보입니다(사유·병원·메모는 비공개)." : "관리자·팀장 보기: 담당 팀원은 일정 상세까지 보입니다."}</p>
          <div className="tw-scroll"><table className="tw"><thead><tr><th>팀원</th>{d.days.map((x: string) => { const l = label(x); return <th key={x} className={`${x === today ? "today" : ""}${l.weekend ? " wk" : ""}`}>{l.md}<br /><span className="note">{l.wd}</span></th>; })}</tr></thead>
            <tbody>{rows.length === 0 ? <tr><td colSpan={d.days.length + 1} className="note">등록된 팀원이 없습니다(캘린더에서 명단 등록).</td></tr> : rows.map((m: any) => (
              <tr key={m.member_id}><th className="who"><span className="dot" style={{ background: m.color || "var(--ink)" }} />{m.name}{m.title ? <span className="note"> {m.title}</span> : null}</th>
                {m.days.map((c: any) => <td key={c.date} className={`${c.date === today ? "today" : ""}${label(c.date).weekend ? " wk" : ""}`}>
                  {c.status.map((st: string) => <span key={st} className={`tw-st ${st === "휴가" ? "leave" : "out"}`}>{st}</span>)}
                  {m.detail && (c.events || []).filter((e: any) => e.kind !== "LEAVE").map((e: any, i: number) => (
                    <div key={i} className={`tw-ev${e.done ? " done" : ""}`}>{e.time ? <span className="num">{e.time} </span> : null}<span className="tag">{KIND[e.kind] || e.kind}</span>{e.customer || e.title}</div>))}
                </td>)}
              </tr>))}</tbody></table></div>
        </>;
      }}</Guard>
    </section>
  );
}
