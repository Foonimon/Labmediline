"use client";
// Owner 2026-12-18: 고객사 관리자(조회 전용)·관리자 — 직원별 AI 활용·DB 저장량·작성 기록 요약을 한 화면에서 일·주·월로 본다.
// 직원과 AI 의 대화 내용은 서버가 내보내지 않는다(횟수만). 이 화면에는 쓰기 버튼이 없다.
import { useState } from "react";
import { qs } from "@/lib/api";
import { Guard, Pill, useApi } from "@/components/ui";

type Period = "day" | "week" | "month";
const PERIOD_LABEL: Record<Period, string> = { day: "일간", week: "주간", month: "월간" };
const TYPE_LABEL: Record<string, string> = { sr: "서비스리포트", doc_records: "문서 승인", qc_cal: "QC·Cal", activities: "업무 활동", calls: "콜",
  tasks: "업무 요청", notes: "거래처 메모", consults: "상담", schedules: "일정" };
const ACT: Record<string, string> = { VISIT: "방문", REMOTE: "원격", CALL: "통화", EDUCATION: "교육", SALES_CONTACT: "영업 접촉", QUOTE: "견적", DEMO: "시연", INSTALL: "설치", SETUP: "신규 거래처 세팅", INTERNAL: "내부", OTHER: "기타" };
const STATUS: Record<string, string> = { OPEN: "접수", ASSIGNED: "배정", IN_PROGRESS: "처리 중", COMPLETED: "완료", CANCELLED: "취소", DONE: "완료", TODO: "예정" };
const iso = (d: Date) => d.toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });

function shift(anchor: string, period: Period, n: number): string {
  const d = new Date(anchor + "T12:00:00+09:00");
  if (period === "day") d.setDate(d.getDate() + n);
  else if (period === "week") d.setDate(d.getDate() + 7 * n);
  else { d.setDate(1); d.setMonth(d.getMonth() + n); }
  return iso(d);
}

function label(p: Period, start: string): string {
  const [, m, d] = start.split("-").map(Number);
  return p === "month" ? `${m}월` : `${m}/${d}`;
}

function rangeText(p: Period, start: string, end: string) {
  return p === "day" ? start : `${start} ~ ${end}`;
}

/** 한 지표의 기간별 막대(축 1개). 마우스·키보드로 막대를 고르면 위 줄에 값이 나온다. 선택 기간 막대는 진하게. */
function Trend({ title, unit, period, rows, k }: { title: string; unit: string; period: Period; rows: any[]; k: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...rows.map((r) => r[k]));
  const cur = rows.length - 1;
  const show = rows[hover ?? cur];
  return (
    <figure className="ov-trend" aria-label={`${title} 추이`}>
      <figcaption><b>{title}</b><span className="note">{rangeText(period, show.start, show.end)} · <b className="num">{show[k]}</b>{unit}</span></figcaption>
      <div className="ov-bars" onMouseLeave={() => setHover(null)}>
        {rows.map((r, i) => (
          <button key={r.start} type="button" className={"ov-col" + (i === cur ? " cur" : "") + (i === hover ? " on" : "")}
                  aria-label={`${rangeText(period, r.start, r.end)} ${title} ${r[k]}${unit}`}
                  onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)}>
            <i style={{ height: `${r[k] ? Math.max(3, (100 * r[k]) / max) : 0}%` }} />
          </button>
        ))}
      </div>
      <div className="ov-axis" aria-hidden="true">
        {rows.map((r, i) => <span key={r.start}>{i === 0 || i === cur || (rows.length > 8 && i % 3 === 0) || rows.length <= 8 ? label(period, r.start) : ""}</span>)}
      </div>
    </figure>
  );
}

function Delta({ now, prev }: { now: number; prev?: number }) {
  if (prev === undefined || prev === null) return null;
  const d = now - prev;
  return <span className="s">이전 기간 {prev} → {d === 0 ? "변화 없음" : d > 0 ? `+${d}` : `${d}`}</span>;
}

function Bar({ v, max }: { v: number; max: number }) {
  return <span className="ov-mini" aria-hidden="true"><i style={{ width: `${max ? (100 * v) / max : 0}%` }} /></span>;
}

function StaffDetail({ id, period, anchor }: { id: string; period: Period; anchor: string }) {
  const q = useApi<any>(`/api/oversight/staff/${id}` + qs({ period, anchor }), [id, period, anchor]);
  return (
    <section className="panel" id="ov-detail"><Guard q={q}>{(d: any) => <>
      <header><h2>{d.user.name} <span className="muted" style={{ fontWeight: 400 }}>{d.user.department}</span></h2>
        <span className="note">{rangeText(period, d.start, d.end)}</span></header>
      <p className="ov-headline">{d.headline}</p>
      <div className="note">{d.privacy}</div>
      <Section title="서비스리포트" items={d.service_reports} empty="이 기간 작성·승인한 서비스리포트 없음" render={(r: any) => <>
        <div className="row" style={{ gap: 6 }}><b>SR-{r.report_no}</b><span className="note">{r.date}</span>{r.customer && <span>{r.customer}</span>}{r.model && <span className="muted">{r.model}</span>}
          <Pill>{r.via}</Pill>{r.incomplete && <Pill kind="p-warn">조치·결과 빈칸</Pill>}</div>
        <div className="ov-flow"><span><em>증상</em>{r.symptom || "—"}</span><span><em>조치</em>{r.action || "—"}</span><span><em>결과</em>{r.outcome || "—"}</span></div>
      </>} />
      <Section title="업무 활동(업무일지)" items={d.activities} empty="이 기간 작성한 업무 활동 없음" render={(a: any) => <>
        <div className="row" style={{ gap: 6 }}><span className="note">{a.date}</span><b>{ACT[a.type] || a.type}</b>{a.customer && <span>{a.customer}</span>}
          {a.confirmed ? <Pill kind="p-ok">확인</Pill> : <Pill kind="p-warn">미확인</Pill>}</div>
        <div>{a.summary || "—"}{a.result && <span className="muted"> → {a.result}</span>}</div>
      </>} />
      <Section title="콜·업무 요청" items={d.tasks} empty="이 기간 등록한 콜·업무 요청 없음" render={(t: any) => <>
        <div className="row" style={{ gap: 6 }}><span className="note">{t.date}</span><Pill>{t.kind === "CALL" ? "콜" : "업무"}</Pill><b>{t.title}</b>{t.customer && <span>{t.customer}</span>}<Pill>{STATUS[t.status] || t.status}</Pill></div>
        {t.result && <div className="muted">{t.result}</div>}
      </>} />
      <Section title="거래처 메모" items={d.notes} empty="" render={(n: any) => <div><span className="note">{n.date}</span> {n.customer && <b>{n.customer}</b>} {n.content}</div>} />
      <Section title="상담" items={d.consults} empty="" render={(c: any) => <div><span className="note">{c.date}</span> {c.customer && <b>{c.customer}</b>} {c.content}</div>} />
      <Section title="일정" items={d.schedules} empty="" render={(e: any) => <div><span className="note">{e.date || "날짜 없음"}</span> <b>{e.title}</b> {e.customer} <Pill>{STATUS[e.status] || e.status}</Pill></div>} />
      {d.counts.qc_cal > 0 && <div className="note">QC·Calibration 결과 직접 등록 {d.counts.qc_cal}건(값 목록은 장비 이력 화면에서 확인)</div>}
    </>}</Guard></section>
  );
}

function Section({ title, items, empty, render }: { title: string; items: any[]; empty: string; render: (x: any) => React.ReactNode }) {
  if (!items.length && !empty) return null;
  return (
    <div className="ov-sec"><h3>{title} <span className="muted num">{items.length}</span></h3>
      {items.length ? <ul>{items.map((x, i) => <li key={i}>{render(x)}</li>)}</ul> : <div className="note">{empty}</div>}
    </div>
  );
}

export default function Oversight() {
  const [period, setPeriod] = useState<Period>("week");
  const [anchor, setAnchor] = useState(iso(new Date()));
  const [pick, setPick] = useState<string | null>(null);
  const [table, setTable] = useState(false);
  const q = useApi<any>("/api/oversight/summary" + qs({ period, anchor }), [period, anchor]);
  const choose = (id: string) => { setPick(id); setTimeout(() => document.getElementById("ov-detail")?.scrollIntoView({ behavior: "smooth", block: "start" }), 50); };
  return (
    <>
      <div className="head"><div><h1>직원 활용 현황</h1>
        <p>직원별 AI 업무 채팅 사용과 DB 에 저장한 업무 기록(서비스리포트·업무 활동·콜 등)을 일·주·월 단위로 봅니다. 직원과 AI 의 대화 내용은 이 화면에 나오지 않습니다(횟수만 집계).</p></div>
      </div>
      <div className="row ov-ctl">
        <div className="tabs" role="tablist">{(Object.keys(PERIOD_LABEL) as Period[]).map((p) => (
          <button key={p} role="tab" aria-selected={period === p} className={period === p ? "on" : ""} onClick={() => setPeriod(p)}>{PERIOD_LABEL[p]}</button>))}</div>
        <div className="ov-nav">
          <button className="btn sm" aria-label="이전 기간" onClick={() => setAnchor(shift(anchor, period, -1))}>‹</button>
          <input className="input" type="date" aria-label="기준 날짜" value={anchor} onChange={(e) => e.target.value && setAnchor(e.target.value)} />
          <button className="btn sm" aria-label="다음 기간" onClick={() => setAnchor(shift(anchor, period, 1))}>›</button>
          <button className="btn sm ghost" onClick={() => setAnchor(iso(new Date()))}>오늘</button>
        </div>
      </div>
      <Guard q={q}>{(d: any) => {
        const t = d.totals, p = d.previous || undefined;
        const maxAi = Math.max(1, ...d.staff.map((s: any) => s.ai_requests)), maxSave = Math.max(1, ...d.staff.map((s: any) => s.saves));
        const active = d.staff.filter((s: any) => s.active);
        return <>
          <div className="note">{PERIOD_LABEL[period as Period]} {rangeText(period, d.start, d.end)}{d.workdays ? ` · 평일 ${d.workdays}일(오늘까지)` : ""}</div>
          <div className="grid g4">
            <div className="kpi"><span className="l">AI 요청</span><span className="v num">{t.ai_requests}</span><Delta now={t.ai_requests} prev={p?.ai_requests} /></div>
            <div className="kpi"><span className="l">DB 저장 기록</span><span className="v num">{t.saves}</span><Delta now={t.saves} prev={p?.saves} /></div>
            <div className="kpi"><span className="l">AI 사용 직원</span><span className="v num">{t.ai_users}<small className="muted">/{t.staff}</small></span><span className="s">기간 중 1번 이상 사용</span></div>
            <div className="kpi"><span className="l">기록 저장 직원</span><span className="v num">{t.staff_with_saves}<small className="muted">/{t.staff}</small></span><span className="s">기간 중 1건 이상 저장</span></div>
          </div>
          <section className="panel"><header><h2>추이</h2><button className="btn sm ghost" onClick={() => setTable(!table)}>{table ? "그래프로 보기" : "표로 보기"}</button></header>
            {table ? <div className="tbl"><table><thead><tr><th>기간</th><th className="r">AI 요청</th><th className="r">DB 저장</th>{Object.keys(TYPE_LABEL).map((k) => <th key={k} className="r">{TYPE_LABEL[k]}</th>)}</tr></thead>
              <tbody>{d.trend.map((r: any) => <tr key={r.start}><td>{rangeText(period, r.start, r.end)}</td><td className="r">{r.ai_requests}</td><td className="r">{r.saves}</td>
                {Object.keys(TYPE_LABEL).map((k) => <td key={k} className="r">{r[k]}</td>)}</tr>)}</tbody></table></div>
              : <div className="grid g2">
                <Trend title="AI 요청" unit="회" period={period} rows={d.trend} k="ai_requests" />
                <Trend title="DB 저장 기록" unit="건" period={period} rows={d.trend} k="saves" />
              </div>}
          </section>
          <section className="panel"><header><h2>직원별</h2><span className="note">직원을 누르면 그 직원이 쓴 기록 요약이 아래에 나옵니다</span></header>
            {active.length ? <div className="tbl ov-wide"><table className="ov-tbl"><thead><tr><th>직원</th><th className="r">AI 요청</th><th className="r">AI 사용일</th><th className="r">DB 도구·저장 도구</th>
              <th className="r">DB 저장</th><th>저장 내역</th><th>점검</th></tr></thead>
              <tbody>{active.map((s: any) => (
                <tr key={s.user_id} className={pick === s.user_id ? "on" : ""} tabIndex={0} onClick={() => choose(s.user_id)} onKeyDown={(e) => e.key === "Enter" && choose(s.user_id)} style={{ cursor: "pointer" }}>
                  <td><b>{s.name}</b><div className="note">{s.department}{s.role === "ADMIN" ? " · 관리자" : ""}</div></td>
                  <td className="r"><span className="num">{s.ai_requests}</span><Bar v={s.ai_requests} max={maxAi} /></td>
                  <td className="r num">{s.workdays ? `${s.ai_days}/${s.workdays}일 (${s.ai_day_rate}%)` : `${s.ai_days}일`}</td>
                  <td className="r num" title="회사 DB 도구를 쓴 요청 · 저장·등록 도구를 쓴 요청">{s.ai_db_runs} · {s.ai_write_runs}</td>
                  <td className="r"><span className="num">{s.saves}</span><Bar v={s.saves} max={maxSave} /></td>
                  <td className="ov-types">{Object.entries(s.by_type).filter(([, v]) => (v as number) > 0).map(([k, v]) => <span key={k}>{TYPE_LABEL[k]} {v as number}</span>)}{!s.saves && <span className="muted">—</span>}</td>
                  <td>{s.flags.length ? s.flags.map((f: string) => <div key={f}><Pill kind="p-warn">{f}</Pill></div>) : <Pill kind="p-ok">이상 없음</Pill>}</td>
                </tr>))}</tbody></table></div> : <div className="state">직원 계정이 없습니다</div>}
            {/* 휴대폰: 표 대신 직원별 카드 */}
            <ul className="ov-cards">{active.map((s: any) => (
              <li key={s.user_id}><button type="button" className={pick === s.user_id ? "on" : ""} onClick={() => choose(s.user_id)}>
                <span className="row" style={{ justifyContent: "space-between" }}><b>{s.name}</b><span className="note">{s.department}{s.role === "ADMIN" ? " · 관리자" : ""}</span></span>
                <span className="ov-card-nums"><span>AI 요청 <b className="num">{s.ai_requests}</b></span><span>사용일 <b className="num">{s.ai_days}/{s.workdays || 0}</b>{s.workdays ? ` (${s.ai_day_rate}%)` : ""}</span><span>DB 저장 <b className="num">{s.saves}</b></span></span>
                <span className="ov-types">{Object.entries(s.by_type).filter(([, v]) => (v as number) > 0).map(([k, v]) => <span key={k}>{TYPE_LABEL[k]} {v as number}</span>)}</span>
                <span>{s.flags.length ? s.flags.map((f: string) => <Pill key={f} kind="p-warn">{f}</Pill>) : <Pill kind="p-ok">이상 없음</Pill>}</span>
              </button></li>))}</ul>
            <details><summary className="note">숫자 기준</summary>{Object.values(d.definitions).map((x: any) => <div className="note" key={x}>· {x}</div>)}</details>
          </section>
          {pick && <StaffDetail id={pick} period={period} anchor={anchor} />}
        </>;
      }}</Guard>
    </>
  );
}
