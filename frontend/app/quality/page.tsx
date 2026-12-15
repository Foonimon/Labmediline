"use client";
import { useState } from "react";
import { api, kst, qs } from "@/lib/api";
import { errMsg, Guard, Pager, Pill, SqlBadge, St, useApi, useToast } from "@/components/ui";

const OPEN = ["VALIDATING", "VERIFIED", "NEEDS_INPUT", "FAILED"];

export default function Quality() {
  const [f, setF] = useState<Record<string, string>>({ latest_only: "true" });
  const [page, setPage] = useState(1);
  const sum = useApi<any>("/api/quality/summary");
  const q = useApi<any>("/api/quality/cases" + qs({ ...f, page, page_size: 25 }));
  const it = useApi<any>("/api/quality/issue-types");
  const [sel, setSel] = useState<Map<string, string>>(new Map()); // case_id → candidate_id
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const discarded = f.discarded === "true";
  const set = (k: string, v: string) => { setF({ ...f, [k]: v }); setPage(1); setSel(new Map()); };
  // 기록 후보 사례만 삭제 가능(후보 삭제 = 보존형 폐기). 에이전트 실행·사례 분석 사례는 스키마 변경 없이 숨길 수단이 없어 대상 아님.
  const deletable = (c: any) => c.case_type === "CANDIDATE" && c.candidate_id && OPEN.includes(c.candidate_status);
  const toggle = (c: any) => setSel((p) => { const n = new Map(p); if (n.has(c.case_id)) n.delete(c.case_id); else n.set(c.case_id, c.candidate_id); return n; });
  async function discardSelected() {
    const ids = [...new Set(sel.values())];
    if (!ids.length) return;
    if (!window.confirm(`선택한 사례 ${sel.size}건의 기록 후보 ${ids.length}건을 삭제할까요?\n\n품질 평가·원본 비교 검수 목록에서 빠지며 '삭제됨 보기'로 계속 확인할 수 있습니다.\n검증 사례·원본 파일은 보존되고, 승인·등록된 후보는 삭제되지 않습니다.`)) return;
    setBusy(true);
    try {
      const r = await api.post<any>("/api/candidates/discard", { candidate_ids: ids, reason: "품질 평가에서 중복·불필요 사례 삭제" });
      toast(`후보 ${r.discarded.length}건 삭제됨${r.skipped.length ? ` · ${r.skipped.length}건 제외(${r.skipped[0].message})` : ""}`, r.skipped.length > 0);
      setSel(new Map());
      q.reload();
      sum.reload();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  }
  return (
    <>
      <div className="head"><div><h1>품질 평가</h1><p>규칙 점수 · Hermes AI 검수 · 관리자 평가를 각각 저장 · 배점·기준은 제안값(score-0.1.0-proposal)</p></div></div>
      <Guard q={sum}>{(s) => (
        <div className="grid g4">
          <div className="kpi"><span className="l">검증 사례</span><span className="v">{s.total_cases}</span><span className="s">후보 {s.by_type?.CANDIDATE || 0} · 에이전트 실행 {s.by_type?.AGENT_RUN || 0} · 사례 분석 {s.by_type?.CBR_ANALYSIS || 0}</span></div>
          <div className="kpi"><span className="l">실패·보완</span><span className="v">{s.failed}</span><span className="s">치명 실패 {s.by_outcome.FAIL || 0}</span></div>
          <div className="kpi"><span className="l">관리자 평가 완료</span><span className="v">{s.admin_reviewed}</span><span className="s">재검증 {s.revalidated}</span></div>
          <div className="kpi"><span className="l">Hermes AI 검수</span><span className="v" style={{ fontSize: "1rem" }}>사후 검수 완료 {s.ai_evaluation?.post_review_done ?? 0}건</span>
            <span className="s">대기 {s.ai_evaluation?.post_review_pending ?? 0} · 직원 확인 필요 {s.ai_evaluation?.post_review_flagged ?? 0} · 답변 피드백 미분류 {s.ai_evaluation?.feedback_open ?? 0} · 회귀 사례 {s.ai_evaluation?.regression_cases ?? 0}</span></div>
        </div>
      )}</Guard>
      <section className="panel"><header><h2>사례 목록</h2><SqlBadge /></header>
        <div className="row">
          <select className="input" aria-label="사례 유형" value={f.case_type || ""} onChange={(e) => set("case_type", e.target.value)}><option value="">전체 유형</option><option value="CANDIDATE">기록 후보</option><option value="AGENT_RUN">에이전트 실행 (검색·출처·모순·환각)</option><option value="CBR_ANALYSIS">사례 분석(CBR)</option></select>
          <select className="input" aria-label="판정" value={f.outcome || ""} onChange={(e) => set("outcome", e.target.value)}><option value="">전체 판정</option><option value="FAIL">실패</option><option value="NEEDS_INPUT">보완</option><option value="PASS">통과</option></select>
          <select className="input" aria-label="문제 유형" value={f.issue || ""} onChange={(e) => set("issue", e.target.value)}>
            <option value="">전체 문제 유형</option>{(it.data?.items || []).map((x: any) => <option key={x.key} value={x.key}>{x.label} ({x.count})</option>)}
          </select>
          <select className="input" aria-label="코드" value={f.code || ""} onChange={(e) => set("code", e.target.value)}>
            <option value="">전체 코드</option>{["NUM", "HAL", "EXT", "SRC", "ENT", "CON", "DUP", "RET", "WEB", "SEC", "CBR", "SYS"].map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <label className="note" htmlFor="lo"><input id="lo" type="checkbox" checked={f.latest_only === "true"} onChange={(e) => set("latest_only", String(e.target.checked))} /> 최신 재검증만</label>
          <label className="note" htmlFor="dc"><input id="dc" type="checkbox" checked={discarded} onChange={(e) => set("discarded", e.target.checked ? "true" : "")} /> 삭제됨 보기</label>
          {!discarded && <button className="btn sm warn" disabled={!sel.size || busy} onClick={discardSelected}>선택 삭제{sel.size ? ` (${sel.size})` : ""}</button>}
          {sum.data && <span className="note">코드별: {Object.entries(sum.data.codes).slice(0, 12).map(([k, v]) => `${k} ${v}`).join(" · ")}</span>}
        </div>
        <Guard q={q}>{(d) => d.total_count === 0 ? <div className="state">해당 사례가 없습니다.</div> : (
          <>
            <div className="tbl"><table><thead><tr><th aria-label="선택"></th><th>사례</th><th>유형</th><th>대상</th><th>판정</th><th>실패 코드</th><th className="r">규칙 점수</th><th>관리자</th><th>일시</th></tr></thead><tbody>
              {d.items.map((c: any) => (
                <tr key={c.case_id} className="click" onClick={() => (location.href = `/quality/${c.case_id}`)}>
                  <td onClick={(e) => e.stopPropagation()}>{!discarded && deletable(c) && <input type="checkbox" aria-label="선택" checked={sel.has(c.case_id)} onChange={() => toggle(c)} />}</td>
                  <td className="mono">{c.code}</td><td className="note">{c.case_type === "AGENT_RUN" ? "에이전트 실행" : c.case_type === "CBR_ANALYSIS" ? "사례 분석" : `후보 · ${c.record_type}`}</td>
                  <td className="note">{c.doc_filename || (c.session_id ? "채팅 세션" : "—")}</td><td><St s={c.outcome} />{c.candidate_discarded && <Pill>삭제됨</Pill>}</td>
                  <td>{c.codes.map((x: string) => <Pill key={x} kind={x.startsWith("NUM-01") || x.startsWith("HAL") || x.startsWith("ENT-03") ? "p-bad" : "p-warn"}>{x}</Pill>)}</td>
                  <td className="r">{c.rule_score ?? "—"}</td><td>{c.admin_verdict || "—"}</td><td className="note">{kst(c.created_at)}</td></tr>
              ))}
            </tbody></table></div>
            <Pager page={d.page} pages={d.pages} total={d.total_count} onPage={setPage} />
          </>
        )}</Guard>
      </section>
    </>
  );
}
