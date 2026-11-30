"use client";
import { ReportRef } from "./ReportPopup";
import Link from "next/link";
import { DemoBadge, Pill, RuleBadge, SqlBadge, St } from "./ui";

const pct = (v: number | null | undefined) => (v == null ? "계산 불가" : `${Math.round(v * 1000) / 10}%`);
const STANCE: Record<string, [string, string]> = { RECOMMENDED: ["p-ok", "제조사 권장"], REQUIRED_FIRST: ["p-ok", "제조사 필수 선행"], CAUTION: ["p-warn", "주의"], PROHIBITED: ["p-bad", "제조사 금지"] };

function SrcTag({ s }: { s: any }) {
  if (!s) return null;
  const label = s.sheet ? `${s.filename || "xlsx"} · ${s.sheet}!R${s.row}` : s.page ? `${s.code} · p.${s.page}` : s.code;
  return <ReportRef id={s.report_id} label={label} />;
}

export function CbrPanel({ cbr }: { cbr: any }) {
  if (!cbr) return <div className="state">사례 분석이 필요한 질문이 아직 없습니다. 예: “7180 장비 누수가 반복되는데 타병원은 보통 어떻게 처리했어?”</div>;
  if (cbr.status === "FAILED") return <div className="state err">총괄 분석 실패: {cbr.error} — 오류가 기록되었고 재시도할 수 있습니다 (요청 {cbr.request_id?.slice(0, 8)}).</div>;
  const s = cbr.stats || {};
  return (
    <div className="col">
      <div className="row"><Pill kind="p-info">총괄 분석 {cbr.status === "INSUFFICIENT" ? "· 근거 부족" : "완료"}</Pill><RuleBadge /><span className="note">{cbr.engine} · 설정 v{cbr.settings_version} ({cbr.settings_status}) · {cbr.scope?.period?.from || "전체"} ~ {cbr.scope?.period?.to}</span></div>
      <div className="note">범위: 모델 <b>{cbr.scope?.model}</b>{cbr.scope?.manufacturer && ` (${cbr.scope.manufacturer})`} · 증상 {cbr.scope?.symptom_labels?.join(", ")} · 확장어 {cbr.scope?.synonyms?.join(" · ")} · 접근 가능 거래처 {cbr.scope?.customers_allowed}곳 · 승인 기록만</div>
      {cbr.scope?.excluded_models?.length > 0 && <div className="note">유사명 제외: {cbr.scope.excluded_models.join(", ")}</div>}
      <div className="grid g2">
        <div className="kpi"><span className="l">관련 거래처 · 장비</span><span className="v">{s.customers} · {s.devices}</span><span className="s">고유 사례 {s.unique_cases} · 방문 {s.visits}</span></div>
        <div className="kpi"><span className="l">해결률 (결과 확인 기준)</span><span className="v">{pct(s.resolution?.rate)}</span><span className="s">해결 {s.resolution?.resolved} / 확인 {s.resolution?.confirmed} · 부분 {s.resolution?.partial} · 미해결 {s.resolution?.unresolved} · 미확인 {s.resolution?.unknown} · 전체 {s.unique_cases}</span></div>
        <div className="kpi"><span className="l">재발률 (관찰 {s.recurrence?.observation_days}일 충족)</span><span className="v">{pct(s.recurrence?.rate)}</span><span className="s">재발 {s.recurrence?.recurred} / 대상 {s.recurrence?.eligible} · 관찰 미충족 {s.recurrence?.insufficient}</span></div>
        <div className="kpi"><span className="l">원본 출처 확보율</span><span className="v">{pct(s.source_coverage?.rate)}</span><span className="s">{s.source_coverage?.with_source} / {s.source_coverage?.total} 방문</span></div>
      </div>
      <div className="row"><SqlBadge /><span className="note">전체 승인 기록 SQL 집계 — 아래 상세 사례 목록(Top-K)과 별개. 제외: 다른 모델 {s.excluded?.other_model ?? 0} · 중복 {s.excluded?.duplicates ?? 0} · 미승인/미연결 {s.excluded?.unapproved ?? 0}</span></div>
      {cbr.actions?.length > 0 && (
        <div className="tbl"><table><thead><tr><th>조치 유형</th><th className="r">사례</th><th className="r">단독 해결/확인</th><th className="r">복합 해결/확인</th><th className="r">미확인</th><th>지침</th></tr></thead><tbody>
          {cbr.actions.map((a: any) => (
            <tr key={a.action_type}><td>{a.label}</td><td className="r">{a.cases}</td><td className="r">{a.isolated_confirmed ? `${a.isolated_resolved} / ${a.isolated_confirmed}` : "—"}</td><td className="r">{a.combined_confirmed ? `${a.combined_resolved} / ${a.combined_confirmed}` : "—"}</td><td className="r">{a.unknown}</td>
              <td>{a.guideline ? <Pill kind={STANCE[a.guideline.stance]?.[0]}>{STANCE[a.guideline.stance]?.[1]}</Pill> : <span className="note">지침 없음</span>}</td></tr>
          ))}
        </tbody></table></div>
      )}
      <h3>권장 조치 순서 <Pill kind="p-info">규칙 정렬 제안 · AI 판단 아님</Pill></h3>
      {cbr.ranking?.length ? (
        <div className="rank">
          {cbr.ranking.map((r: any, i: number) => (
            <div key={i} className={`it ${r.excluded ? "x" : ""}`}>
              <span className="no">{r.excluded ? "✕" : r.rank}</span>
              <div><b>{r.label}</b>{r.basis?.map((b: string, j: number) => <div key={j} className="note">{b}</div>)}</div>
              <div className="col" style={{ alignItems: "flex-end" }}>{r.flags?.map((f: string) => <Pill key={f} kind={f.includes("금지") ? "p-bad" : f.includes("부족") || f.includes("복합") || f.includes("확인") ? "p-warn" : "p-ok"}>{f}</Pill>)}</div>
            </div>
          ))}
        </div>
      ) : <div className="state">근거가 부족해 권장 순서를 제시하지 않습니다.</div>}
      {cbr.limits?.length > 0 && <div className="src" style={{ borderColor: "var(--warn)" }}><b>분석 한계</b>{cbr.limits.map((l: string, i: number) => <div key={i} className="note">{l}</div>)}</div>}
      <h3>원본 사례 (확인된 사실)</h3>
      {cbr.cases?.length ? (
        <div className="tbl"><table><thead><tr><th>사례</th><th>거래처·장비</th><th>방문·조치</th><th>결과</th><th>재발</th></tr></thead><tbody>
          {cbr.cases.map((c: any) => (
            <tr key={c.case_no}><td className="mono">C-{c.case_no}</td><td>{c.customer}<div className="note mono">{c.serial_no}</div></td>
              <td>{c.visits.map((v: any, j: number) => <div key={j} className="note"><span className="num">{v.visit_date}</span> {v.actions.join(" + ") || "조치 미기재"} <SrcTag s={v.source} /><div>“{v.symptom_raw || c.symptom_raw}” → {v.outcome_raw ? `“${v.outcome_raw}”` : "결과 미기재"}</div></div>)}</td>
              <td><St s={c.resolution_status} /></td><td><St s={c.recurrence_status} /></td></tr>
          ))}
        </tbody></table></div>
      ) : <div className="state">관련 승인 사례가 없습니다 (근거 부족).</div>}
      {cbr.guidelines?.length > 0 && (
        <section className="col"><h3>제조사 공식 자료 (승인 매뉴얼·SOP)</h3>
          {cbr.guidelines.map((g: any, i: number) => <div key={i} className="src"><Pill kind={STANCE[g.stance]?.[0]}>{STANCE[g.stance]?.[1]}</Pill> {g.text} <span className="tag">{g.title} {g.doc_version && `v${g.doc_version}`} p.{g.page_no}</span></div>)}
        </section>
      )}
      {cbr.validation && <div className="note">독립 검증(SQL·코드): {cbr.validation.status} · {cbr.validation.passed}/{cbr.validation.checks} 통과{cbr.validation.failed?.length ? ` · 실패: ${cbr.validation.failed.join(", ")}` : ""}</div>}
      {cbr.narrative && <div className="col"><DemoBadge /><div className="ai">{cbr.narrative}</div></div>}
    </div>
  );
}
