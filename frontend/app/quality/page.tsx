"use client";
import { useState } from "react";
import { kst, qs } from "@/lib/api";
import { Guard, Pager, Pill, SqlBadge, St, useApi } from "@/components/ui";

export default function Quality() {
  const [f, setF] = useState<Record<string, string>>({ latest_only: "true" });
  const [page, setPage] = useState(1);
  const sum = useApi<any>("/api/quality/summary");
  const q = useApi<any>("/api/quality/cases" + qs({ ...f, page, page_size: 25 }));
  const it = useApi<any>("/api/quality/issue-types");
  const set = (k: string, v: string) => { setF({ ...f, [k]: v }); setPage(1); };
  return (
    <>
      <div className="head"><div><h1>품질 평가</h1><p>규칙 점수 · AI 평가(미실행) · 관리자 평가를 각각 저장 · 배점·기준은 제안값(score-0.1.0-proposal)</p></div></div>
      <Guard q={sum}>{(s) => (
        <div className="grid g4">
          <div className="kpi"><span className="l">검증 사례</span><span className="v">{s.total_cases}</span><span className="s">후보 {s.by_type?.CANDIDATE || 0} · 에이전트 실행 {s.by_type?.AGENT_RUN || 0} · 사례 분석 {s.by_type?.CBR_ANALYSIS || 0}</span></div>
          <div className="kpi"><span className="l">실패·보완</span><span className="v">{s.failed}</span><span className="s">치명 실패 {s.by_outcome.FAIL || 0}</span></div>
          <div className="kpi"><span className="l">관리자 평가 완료</span><span className="v">{s.admin_reviewed}</span><span className="s">재검증 {s.revalidated}</span></div>
          <div className="kpi"><span className="l">AI 자동 평가</span><span className="v" style={{ fontSize: "1rem" }}>미실행</span><span className="s">{s.ai_evaluation}</span></div>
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
          {sum.data && <span className="note">코드별: {Object.entries(sum.data.codes).slice(0, 12).map(([k, v]) => `${k} ${v}`).join(" · ")}</span>}
        </div>
        <Guard q={q}>{(d) => d.total_count === 0 ? <div className="state">해당 사례가 없습니다.</div> : (
          <>
            <div className="tbl"><table><thead><tr><th>사례</th><th>유형</th><th>대상</th><th>판정</th><th>실패 코드</th><th className="r">규칙 점수</th><th>관리자</th><th>일시</th></tr></thead><tbody>
              {d.items.map((c: any) => (
                <tr key={c.case_id} className="click" onClick={() => (location.href = `/quality/${c.case_id}`)}>
                  <td className="mono">{c.code}</td><td className="note">{c.case_type === "AGENT_RUN" ? "에이전트 실행" : c.case_type === "CBR_ANALYSIS" ? "사례 분석" : `후보 · ${c.record_type}`}</td>
                  <td className="note">{c.doc_filename || (c.session_id ? "채팅 세션" : "—")}</td><td><St s={c.outcome} /></td>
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
