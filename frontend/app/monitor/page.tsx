"use client";
import { useState } from "react";
import { api, kst } from "@/lib/api";
import { errMsg, Guard, Pill, St, useApi, useToast } from "@/components/ui";

const pct = (r: number | null | undefined) => (r == null ? "—" : `${Math.round(r * 100)}%`);

export default function Monitor() {
  const toast = useToast();
  const [tab, setTab] = useState("ops");
  const [ver, setVer] = useState(0);
  const ov = useApi<any>("/api/monitor/overview", [ver]);
  const sh = useApi<any>("/api/monitor/storage", [ver]);
  const cks = useApi<any>(tab === "ctx" ? "/api/monitor/checkpoints" : null, [tab, ver]);
  const hv = useApi<any>(tab === "harness" ? "/api/harness/versions" : null, [tab, ver]);
  const [reg, setReg] = useState<any>(null);
  const act = async (path: string, ok: string) => {
    try { const r = await api.post(path); if (r?.results) { setReg(r); toast(r.status === "PASS" ? ok : `회귀 게이트: ${r.status} — 활성화 불가`, r.status !== "PASS"); } else toast(ok); setVer((v) => v + 1); } catch (e) { toast(errMsg(e), true); }
  };
  return (
    <>
      <div className="head">
        <div><h1>운영 모니터링</h1><p>업무 큐·체크포인트·인계·재시도는 실제 실행 상태입니다. 컨텍스트 사용량은 모의 모델의 추정치입니다.</p></div>
        <button className="btn" onClick={() => setVer((v) => v + 1)}>새로고침</button>
      </div>
      {sh.data && (sh.data.storage.level !== "OK" || sh.data.backup_alert) && (
        <div className="panel" role="alert" style={{ boxShadow: "0 0 0 1px var(--bad)", padding: "10px 14px", marginBottom: 12 }}>
          {sh.data.storage.level !== "OK" && <div>저장 볼륨 {sh.data.storage.used_percent}% 사용 (남은 {sh.data.storage.free_mb}MB) — {sh.data.storage.level === "CRIT" ? "위험: 업로드·백업이 곧 실패합니다" : "주의: 볼륨 확장 또는 정리가 필요합니다"}</div>}
          {sh.data.backup_alert && <div>백업 {sh.data.backup_alert.level === "CRIT" ? "실패" : "경고"}: {sh.data.backup_alert.message}</div>}
        </div>
      )}
      <Guard q={ov}>{(d) => (
        <>
          <div className="grid g4">
            <div className="kpi"><span className="l">활성 에이전트 (24시간)</span><span className="v">{d.agents.active_24h}</span><span className="s">세션 {d.sessions.active_24h} 활성 · 전체 {d.sessions.total}</span></div>
            <div className="kpi"><span className="l">미처리 업무 큐</span><span className="v">{d.jobs.pending}</span><span className="s">재시도 발생 {d.jobs.retried} · 중복 실행 차단 {d.duplicates_blocked}</span></div>
            <div className="kpi"><span className="l">자동 맥락 압축</span><span className="v">{d.context.compactions}</span><span className="s">인계 {Object.entries(d.context.handoffs).map(([k, v]) => `${k} ${v}`).join(" · ") || "없음"}</span></div>
            <a className="kpi" href="#review" style={d.jobs.needs_admin + d.review.handoffs.length ? { boxShadow: "0 0 0 1px var(--bad)" } : undefined}>
              <span className="l">관리자 검토 필요</span><span className="v">{d.jobs.needs_admin + d.review.handoffs.length + d.review.invalid_checkpoints}</span>
              <span className="s">격리 업무 {d.jobs.needs_admin} · 인계 실패 {d.review.handoffs.length} · 무효 체크포인트 {d.review.invalid_checkpoints}</span></a>
          </div>
          <div className="tabs" role="tablist">
            {[["ops", "업무 큐·복구"], ["ctx", "컨텍스트·체크포인트"], ["harness", "하네스 버전"], ["api", "모델·API"]].map(([k, l]) => (
              <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
            ))}
          </div>
          {tab === "ops" && (
            <section className="panel" id="review">
              <header><h2>검토 필요 업무</h2><span className="note">총괄 진행 중 {d.orchestrator.in_progress} · 상태별 {Object.entries(d.jobs.by_status).map(([k, v]) => `${k} ${v}`).join(" · ")}</span></header>
              {d.review.jobs.length === 0 && d.review.handoffs.length === 0 ? <div className="state">검토할 항목이 없습니다.</div> : (
                <div className="tbl"><table><thead><tr><th>업무</th><th>종류</th><th>상태</th><th className="r">시도</th><th>완료 단계</th><th>오류</th><th>갱신</th><th /></tr></thead><tbody>
                  {d.review.jobs.map((j: any) => (
                    <tr key={j.job_id}><td className="mono">J-{j.job_no}</td><td>{j.kind}</td><td><St s={j.status === "QUARANTINED" ? "BLOCKED" : j.status} /></td>
                      <td className="r">{j.attempts}/{j.max_attempts}</td><td className="note">{j.checkpoint_steps.join(" → ") || "—"}</td>
                      <td className="note">{j.last_error.split("\n")[0]}</td><td className="note">{kst(j.updated_at)}</td>
                      <td><button className="btn sm" onClick={() => act(`/api/monitor/jobs/${j.job_id}/requeue`, "재실행 대기열에 넣었습니다")}>검토 후 재실행</button></td></tr>
                  ))}
                  {d.review.handoffs.map((h: any) => (
                    <tr key={h.handoff_id}><td className="mono">인계</td><td>{h.kind}</td><td><St s="FAILED" /></td><td className="r">—</td>
                      <td className="note" colSpan={3}>{Object.entries(h.checks).filter(([, v]) => v === false).map(([k]) => k).join(", ")}</td><td className="note">{kst(h.created_at)}</td></tr>
                  ))}
                </tbody></table></div>
              )}
            </section>
          )}
          {tab === "ctx" && (
            <>
              <section className="panel"><header><h2>에이전트별 컨텍스트 사용량</h2><Pill kind="p-mock" title="모의 모델 — 문자 기반 추정치, 실제 토큰 계수 아님">MOCK 토큰 추정</Pill></header>
                {d.agents.per_agent.length === 0 ? <div className="state">기록 없음</div> : (
                  <div className="tbl"><table><thead><tr><th>직원</th><th>모델 사양</th><th className="r">최대 사용률</th><th className="r">평균 토큰(추정)</th><th className="r">실행</th><th className="r">압축</th></tr></thead><tbody>
                    {d.agents.per_agent.map((a: any) => (
                      <tr key={a.agent_id}><td>{a.user || "—"}</td><td className="mono">{a.model_key}{a.is_mock && " · MOCK"}</td><td className="r">{pct(a.max_ratio)}</td>
                        <td className="r">{a.avg_tokens.toLocaleString()}</td><td className="r">{a.runs}</td><td className="r">{a.compactions}</td></tr>
                    ))}
                  </tbody></table></div>
                )}
              </section>
              <section className="panel"><header><h2>체크포인트</h2><span className="note">원문 메시지는 삭제하지 않고 범위만 참조합니다 · 총괄 업무 체크포인트 {d.context.orch_checkpoints}</span></header>
                <Guard q={cks}>{(c) => c.items.length === 0 ? <div className="state">체크포인트가 없습니다.</div> : (
                  <div className="col">{c.items.map((x: any) => (
                    <div key={x.checkpoint_no} className="src col" style={{ gap: 4 }}>
                      <div className="row"><b className="mono">CK-{x.checkpoint_no}</b><Pill kind={x.scope === "ORCH_TASK" ? "p-info" : "p-ink"}>{x.scope === "ORCH_TASK" ? "총괄 업무" : "직원 세션"}</Pill>
                        <St s={x.status === "VALID" ? "PASS" : "FAIL"} /><span className="note">{x.reason} · 원문 #{x.from_seq ?? "—"}~#{x.to_seq ?? "—"} · 토큰 {x.tokens_before ?? "—"}→{x.tokens_after ?? "—"}{x.is_mock_tokens && " (MOCK)"} · {x.summarizer} · {kst(x.created_at)}</span></div>
                      <div className="note" style={{ whiteSpace: "pre-wrap" }}>{x.summary}</div>
                    </div>
                  ))}</div>
                )}</Guard>
              </section>
            </>
          )}
          {tab === "harness" && (
            <section className="panel"><header><h2>하네스 버전</h2><span className="note">변경은 회귀 재실행 PASS 후 관리자 활성화 · 문제 시 롤백. 자동 맥락 전환은 하네스를 바꾸지 않습니다.</span></header>
              <Guard q={hv}>{(h) => (
                <div className="tbl"><table><thead><tr><th>버전</th><th>상태</th><th>설정</th><th>메모</th><th /></tr></thead><tbody>
                  {h.items.map((v: any) => (
                    <tr key={v.version}><td className="mono">{v.version}</td><td><Pill kind={v.status === "ACTIVE" ? "p-ok" : v.status === "DRAFT" ? "p-warn" : "p-gray"}>{v.status}</Pill></td>
                      <td className="note">{Object.entries(v.config).map(([k, x]) => `${k}=${x ? "on" : "OFF"}`).join(" · ")}</td><td className="note">{v.note}</td>
                      <td className="row">
                        {v.status === "DRAFT" && <button className="btn sm" onClick={() => act(`/api/harness/versions/${v.version}/regression`, "회귀 재실행 완료")}>회귀 재실행</button>}
                        {v.status === "DRAFT" && <button className="btn sm" onClick={() => act(`/api/harness/versions/${v.version}/activate`, "활성화했습니다")}>활성화</button>}
                        {(v.status === "RETIRED" || v.status === "ROLLED_BACK") && <button className="btn sm warn" onClick={() => act(`/api/harness/versions/${v.version}/rollback`, "롤백했습니다")}>이 버전으로 롤백</button>}
                      </td></tr>
                  ))}
                </tbody></table></div>
              )}</Guard>
              {reg && <div className="col"><b>회귀 결과: <St s={reg.status} /> {reg.passed}/{reg.total} (기준 {reg.baseline_version})</b>
                {reg.total === 0 && <div className="note">등록된 회귀 사례가 없어 검증되지 않았습니다. 활성화할 수 없습니다.</div>}
                {reg.results.filter((x: any) => x.status !== "PASS" || x.regression).map((x: any) => (
                  <div key={x.regression_id} className="note">
                    <St s={x.status} /> 사례 {x.case_id.slice(0, 8)} · 회귀 {x.regression == null ? "미확인" : x.regression ? "발생" : "없음"} · 절대 기준 {x.absolute_status ?? "미확인"}<br />
                    기대 코드 {x.expected_codes.join(", ") || "없음"} / 후보 검출 {x.candidate.codes.join(", ") || "없음"}<br />
                    {x.candidate.reason || x.candidate.error || ""}
                    {x.candidate.missing_codes?.length > 0 && ` 누락: ${x.candidate.missing_codes.join(", ")}`}
                    {x.candidate.unexpected_codes?.length > 0 && ` 예상 외: ${x.candidate.unexpected_codes.join(", ")}`}
                    {x.controls?.candidate?.status !== "PASS" && ` 대조군: ${x.controls?.candidate?.status ?? "미확인"}`}
                  </div>
                ))}</div>}
            </section>
          )}
          {tab === "api" && (
            <section className="panel"><header><h2>모델·API</h2><span className="note">유료 API 호출 {d.api.paid_api_calls}건 · 웹 검색 {d.api.web_searches}건(비용 ${d.api.web_cost_usd})</span></header>
              <div className="tbl"><table><thead><tr><th>모델 키</th><th>제공자</th><th className="r">컨텍스트 한도</th><th className="r">압축 기준</th><th>상태</th><th>비고</th></tr></thead><tbody>
                {d.versions.models.map((m: any) => (
                  <tr key={m.model_key}><td className="mono">{m.model_key}</td><td>{m.provider}{m.is_mock && " · MOCK"}</td><td className="r">{m.context_window?.toLocaleString() ?? "미확인"}</td>
                    <td className="r">{pct(m.compaction_ratio)}</td><td><Pill kind={m.spec_status === "VERIFIED" ? "p-ok" : "p-warn"}>{m.spec_status}</Pill></td><td className="note">{m.note}</td></tr>
                ))}
              </tbody></table></div>
              {d.api.gemini_budget && <div className="note">Gemini 오늘 비용 ${d.api.gemini_budget.spent_usd} / 하루 상한 ${d.api.gemini_budget.cap_usd} · 현재 {
                ({ PAID: "유료(상한 전)", FREE: "무료 키로 전환됨", BLOCKED: "상한 도달 — 무료 키 없음, AI 차단" } as Record<string, string>)[d.api.gemini_budget.mode] || d.api.gemini_budget.mode}
                {" · "}무료 전환 키 {d.api.gemini_budget.free_key_configured ? "설정됨" : "미설정"} · 호출 {Object.entries(d.api.gemini_budget.calls_by_mode || {}).map(([k, v]) => `${k} ${v}`).join(" · ") || "0"} · 단가 PROPOSED</div>}
              <div className="note">실행 상태: {Object.entries(d.api.runs_by_status).map(([k, v]) => `${k} ${v}`).join(" · ")} · 오류: {Object.entries(d.api.errors).map(([k, v]) => `${k} ${v}`).join(" · ") || "없음"}</div>
            </section>
          )}
        </>
      )}</Guard>
    </>
  );
}
