"use client";
import { useState } from "react";
import { api, qs } from "@/lib/api";
import { useMe } from "@/components/Shell";
import { errMsg, Guard, Pill, SqlBadge, St, useApi, useToast } from "@/components/ui";

const pct = (v: number | null | undefined) => (v == null ? "계산 불가" : `${Math.round(v * 1000) / 10}%`);

export default function Analytics() {
  const me = useMe();
  const toast = useToast();
  const [model, setModel] = useState("");
  const [range, setRange] = useState({ date_from: "", date_to: "" });
  const q = useApi<any>("/api/analytics/failures" + qs({ model, ...range }));
  const [fix, setFix] = useState<{ id: string; field: string; value: string; reason: string } | null>(null);
  const correct = async () => {
    if (!fix) return;
    try {
      await api.patch(`/api/cbr/cases/${fix.id}`, { field: fix.field, value: fix.value, reason: fix.reason });
      toast("정정 저장 — 원본은 그대로, 변경 이력으로 보존"); setFix(null); q.reload();
    } catch (e) { toast(errMsg(e), true); }
  };
  return (
    <>
      <div className="head"><div><h1>장애 분석</h1><p>승인된 장애 사례 전체를 SQL로 집계 · 상세 검색(Top-K) 결과로 통계를 계산하지 않음 · 권한 범위 내</p></div>
        <div className="row">
          <select className="input" aria-label="모델" value={model} onChange={(e) => setModel(e.target.value)}><option value="">전체 모델</option>{q.data?.models?.map((m: string) => <option key={m}>{m}</option>)}</select>
          <input className="input" type="date" aria-label="시작일" value={range.date_from} onChange={(e) => setRange({ ...range, date_from: e.target.value })} />
          <input className="input" type="date" aria-label="종료일" value={range.date_to} onChange={(e) => setRange({ ...range, date_to: e.target.value })} />
          <SqlBadge />
        </div></div>
      <Guard q={q} what="집계 중">{(d) => d.stats.unique_cases === 0 ? <div className="state">해당 범위에 승인된 장애 사례가 없습니다 (근거 부족).</div> : (
        <>
          <div className="grid g4">
            <div className="kpi"><span className="l">고유 장애 사례</span><span className="v">{d.stats.unique_cases}</span><span className="s">방문 {d.stats.visits} · 거래처 {d.stats.customers} · 장비 {d.stats.devices}</span></div>
            <div className="kpi"><span className="l">해결률 (결과 확인 기준)</span><span className="v">{pct(d.stats.resolution.rate)}</span><span className="s">{d.stats.resolution.resolved} / {d.stats.resolution.confirmed} · 미확인 {d.stats.resolution.unknown} · 전체 {d.stats.unique_cases}</span></div>
            <div className="kpi"><span className="l">재발률 (관찰 {d.stats.recurrence.observation_days}일 충족)</span><span className="v">{pct(d.stats.recurrence.rate)}</span><span className="s">{d.stats.recurrence.recurred} / {d.stats.recurrence.eligible} · 관찰 미충족 {d.stats.recurrence.insufficient}</span></div>
            <div className="kpi"><span className="l">원본 출처 확보율</span><span className="v">{pct(d.stats.source_coverage.rate)}</span><span className="s">{d.stats.source_coverage.with_source} / {d.stats.source_coverage.total} 방문</span></div>
          </div>
          <div className="split">
            <section className="panel"><header><h2>모델별 주요 장애 유형</h2><span className="note">표준 분류 (원문은 사례에 보존) · 사전 v{d.dictionary_version}</span></header>
              <div className="tbl"><table><thead><tr><th>모델</th><th>장애 유형</th><th className="r">사례</th><th className="r">방문</th><th className="r">재발</th><th className="r">미확인</th></tr></thead><tbody>
                {d.by_model.map((r: any, i: number) => <tr key={i}><td>{r.model}</td><td>{r.label} <span className="tag">{r.symptom_code}</span></td><td className="r">{r.cases}</td><td className="r">{r.visits}</td><td className="r">{r.recurred}</td><td className="r">{r.unknown}</td></tr>)}
              </tbody></table></div>
              {d.unclassified > 0 && <div className="note">분류 불확실(UNCLASSIFIED) {d.unclassified}건 — 검수 대기, 분류 사전에 동의어 추가 후 재분류</div>}
            </section>
            <section className="panel"><header><h2>조치 유형별 결과</h2><span className="note">단독 수행과 복합 수행 분리 · 사례 단위</span></header>
              <div className="tbl"><table><thead><tr><th>조치</th><th className="r">사례</th><th className="r">단독 해결/확인</th><th className="r">복합 해결/확인</th><th className="r">미확인</th></tr></thead><tbody>
                {d.actions.map((a: any) => <tr key={a.action_type}><td>{a.label}</td><td className="r">{a.cases}</td><td className="r">{a.isolated_confirmed ? `${a.isolated_resolved}/${a.isolated_confirmed}` : "—"}</td><td className="r">{a.combined_confirmed ? `${a.combined_resolved}/${a.combined_confirmed}` : "—"}</td><td className="r">{a.unknown}</td></tr>)}
              </tbody></table></div>
              <div className="note">해결률 분모 = 결과가 확인된 사례(해결·부분·미해결). 결과 미기재는 해결로 간주하지 않습니다.</div>
            </section>
          </div>
          <section className="panel"><header><h2>장애 사례 · 결과 미확인 · 후속 조치 필요</h2></header>
            <div className="tbl"><table><thead><tr><th>사례</th><th>거래처·장비</th><th>발생일</th><th>증상(원문 → 표준)</th><th>방문</th><th>해결</th><th>재발</th>{me.role === "ADMIN" && <th>정정</th>}</tr></thead><tbody>
              {d.cases.map((c: any) => (
                <tr key={c.failure_case_id}><td className="mono">C-{c.case_no}</td><td>{c.customer}<div className="note mono">{c.model} {c.serial_no}</div></td><td className="num">{c.occurred_at}</td>
                  <td>“{c.symptom_raw}”<div className="note">→ {c.symptom_label} {c.is_repeat && <Pill kind="p-warn">반복</Pill>}</div></td><td className="r">{c.visit_count}</td>
                  <td><St s={c.resolution_status} /></td><td><St s={c.recurrence_status} />{c.needs_follow_up && <div><Pill kind="p-warn">후속 필요</Pill></div>}</td>
                  {me.role === "ADMIN" && <td><button className="btn sm" onClick={() => setFix({ id: c.failure_case_id, field: "resolution_status", value: c.resolution_status, reason: "" })}>정정</button></td>}</tr>
              ))}
            </tbody></table></div>
            {fix && (
              <div className="row src">
                <select className="input" aria-label="정정 필드" value={fix.field} onChange={(e) => setFix({ ...fix, field: e.target.value })}>{["resolution_status", "recurrence_status", "symptom_code", "confirmed_cause"].map((x) => <option key={x}>{x}</option>)}</select>
                <input className="input" aria-label="새 값" value={fix.value} onChange={(e) => setFix({ ...fix, value: e.target.value })} />
                <input className="input" style={{ flex: 1 }} placeholder="정정 사유 (필수 · 원본 근거)" aria-label="정정 사유" value={fix.reason} onChange={(e) => setFix({ ...fix, reason: e.target.value })} />
                <button className="btn pri" disabled={!fix.reason.trim()} onClick={correct}>정정 저장</button><button className="btn" onClick={() => setFix(null)}>취소</button>
              </div>
            )}
          </section>
          <section className="panel"><header><h2>검색 실패·누락 · 우선순위 분석 실패 · 근거 부족 추천</h2></header>
            {d.quality_cases.length === 0 ? <div className="state">해당 사례 없음</div> : (
              <div className="tbl"><table><thead><tr><th>사례</th><th>유형</th><th>코드</th><th>판정</th></tr></thead><tbody>
                {d.quality_cases.map((c: any) => <tr key={c.case_id} className="click" onClick={() => (location.href = `/quality/${c.case_id}`)}><td className="mono">{c.code}</td><td className="note">{c.case_type}</td><td>{c.codes.map((x: string) => <Pill key={x} kind="p-warn">{x}</Pill>)}</td><td><St s={c.outcome} /></td></tr>)}
              </tbody></table></div>
            )}
          </section>
        </>
      )}</Guard>
    </>
  );
}
