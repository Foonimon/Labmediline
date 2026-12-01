"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { qs } from "@/lib/api";
import { Guard, useApi } from "./ui";

/**
 * 업무 현황(Owner 요청 2026-11-30): 팀원별 한 줄 · D-1 / D-day / D+1 일정.
 * 캘린더와 같은 팀 일정 데이터(/api/team/events, 권한 범위 거래처만)를 그대로 쓴다 — 별도 일정 테이블 없음.
 * 일정이 없다는 것은 '등록된 일정 없음'일 뿐 방문 가능하다는 뜻이 아니다.
 */
const KIND: Record<string, string> = { VISIT: "방문", CONTACT: "연락", ETC: "기타", TASK: "업무", MEETING: "회의", LEAVE: "휴가" };
const kstDay = (offset: number, base?: string) => {
  if (base) { const [y, m, d] = base.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d + offset)).toISOString().slice(0, 10); }
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date(Date.now() + offset * 86400000)); // YYYY-MM-DD (KST)
};
// 날짜 문자열(YYYY-MM-DD, KST)을 브라우저 시간대와 무관하게 표시
const label = (iso: string) => { const [y, m, d] = iso.split("-").map(Number); const wd = new Date(Date.UTC(y, m - 1, d)).getUTCDay(); return `${m}/${d}(${"일월화수목금토"[wd]})`; };

export function TeamDays() {
  const [anchor, setAnchor] = useState(() => kstDay(0));
  const [dept, setDept] = useState("");
  const days = useMemo(() => [kstDay(-1, anchor), anchor, kstDay(1, anchor)], [anchor]);
  const today = kstDay(0);
  const members = useApi<any>("/api/team/members");
  const events = useApi<any>("/api/team/events" + qs({ start: days[0], end: days[2] }));
  const depts = useMemo(() => Array.from(new Set((members.data?.items || []).map((m: any) => m.department).filter(Boolean))) as string[], [members.data]);
  const onDay = (e: any, day: string) => e.start_date && e.start_date <= day && (e.end_date || e.start_date) >= day;
  return (
    <section className="panel">
      <div className="td-bar">
        <button className="btn sm" onClick={() => setAnchor(kstDay(-1, anchor))} aria-label="하루 전">◀</button>
        <b className="lbl">{label(days[1])} 기준</b>
        <button className="btn sm" onClick={() => setAnchor(kstDay(1, anchor))} aria-label="하루 후">▶</button>
        {anchor !== today && <button className="btn sm ghost" onClick={() => setAnchor(today)}>오늘</button>}
        {depts.length > 0 && (
          <select className="input" aria-label="부서" value={dept} onChange={(e) => setDept(e.target.value)} style={{ maxWidth: 160 }}>
            <option value="">전체 부서</option>{depts.map((d) => <option key={d}>{d}</option>)}
          </select>
        )}
        <Link href="/dashboard" className="btn sm sp">캘린더에서 수정</Link>
      </div>
      <Guard q={members}>{(md: any) => <Guard q={events}>{(ed: any) => {
        const rows = (md.items as any[]).filter((m) => m.active && (!dept || m.department === dept));
        const evs = (ed.items as any[]).filter((e) => e.start_date);
        const unassigned = evs.filter((e) => !(e.assignee_ids || []).length);
        const cell = (list: any[], day: string) => {
          const xs = list.filter((e) => onDay(e, day)).sort((a, b) => (a.start_time || "99").localeCompare(b.start_time || "99"));
          if (!xs.length) return <span className="note">등록된 일정 없음</span>;
          return xs.map((e) => {
            const late = day < today && e.status !== "DONE" && e.kind !== "LEAVE";
            return (
              <div key={e.event_id} className={`td-ev${e.status === "DONE" ? " done" : ""}${late ? " late" : ""}`} title={e.note || ""}>
                {e.start_time && <span className="num">{e.start_time} </span>}
                <span className="tag">{KIND[e.kind] || e.kind}</span><span className="ttl">{e.customer_name || e.title}</span>
                {e.status === "DONE" ? <span className="pill p-ok">완료</span> : late ? <span className="pill p-bad">미완료</span> : null}
                {e.changed_by_other && <span className="pill p-warn">타인 변경</span>}
              </div>
            );
          });
        };
        return (
          <div className="tbl teamdays"><table>
            <thead><tr><th>팀원</th>{days.map((d, i) => <th key={d} className={d === today ? "today" : undefined}>{["D-1", "D-day", "D+1"][i]} <span className="note">{label(d)}</span></th>)}</tr></thead>
            <tbody>
              {rows.map((m) => {
                const mine = evs.filter((e) => (e.assignee_ids || []).includes(m.member_id));
                return <tr key={m.member_id}><th scope="row">{m.name}<div className="note">{[m.title, m.department].filter(Boolean).join(" · ")}</div></th>{days.map((d) => <td key={d} className={d === today ? "today" : undefined}>{cell(mine, d)}</td>)}</tr>;
              })}
              {!dept && unassigned.length > 0 && <tr><th scope="row">담당자 미지정</th>{days.map((d) => <td key={d} className={d === today ? "today" : undefined}>{cell(unassigned, d)}</td>)}</tr>}
              {rows.length === 0 && <tr><td colSpan={4} className="note">등록된 팀원 명단이 없습니다(관리자: 캘린더에서 팀원 명단 등록·계정 연결).</td></tr>}
            </tbody>
          </table></div>
        );
      }}</Guard>}</Guard>
      <p className="note">캘린더와 같은 팀 일정 데이터입니다(권한 범위 거래처만 표시). '등록된 일정 없음'은 방문 가능하다는 뜻이 아닙니다. 지난 날짜의 미완료 일정은 ‘미완료’로 표시합니다.</p>
    </section>
  );
}
