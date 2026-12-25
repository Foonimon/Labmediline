"use client";
// 지시서 PART B(§12~§16): Hermes 학습·자율 개선 — 답변 피드백·반복 원인·회귀 사례, 개선 제안 단계·개발 명세, 업무 스킬 버전·활성·복구.
import { useState } from "react";
import { AnswerCoach } from "@/components/AnswerCoach";
import { api } from "@/lib/api";
import { errMsg, Pill, useApi, useToast } from "@/components/ui";

const STAGE: Record<string, string> = { DISCOVERED: "발견", ANALYZED: "분석", PROPOSED: "제안", DISCUSSING: "협의", APPROVED: "승인", REJECTED: "반려",
  DEVELOPING: "개발", TESTING: "시험", DEPLOYED: "배포", VERIFIED: "효과 검증" };
const OWNER_NEXT: Record<string, string[]> = { DISCOVERED: ["REJECTED"], ANALYZED: ["REJECTED"], PROPOSED: ["DISCUSSING", "APPROVED", "REJECTED"],
  DISCUSSING: ["APPROVED", "REJECTED"], APPROVED: ["DEVELOPING", "REJECTED"], DEVELOPING: ["TESTING"], TESTING: ["DEPLOYED", "DEVELOPING"], DEPLOYED: ["DEVELOPING"] };
const KIND: Record<string, string> = { CORRECT: "정확함", WRONG: "잘못됨", INSUFFICIENT: "부족함", WRONG_DEVICE: "다른 장비", STALE: "지난 정보",
  NOT_EXECUTED: "실행 안 됨", SOURCE_MISMATCH: "원본과 다름", REACTION: "대화에서 찾은 불만" };
const SKILL: Record<string, string> = { CANDIDATE: "후보", EVALUATED: "평가 통과", EVAL_FAILED: "평가 실패", ACTIVE: "활성" };

export function HermesLearning() {
  const toast = useToast();
  const q = useApi<any>("/api/admin/hermes/learning");
  const [busy, setBusy] = useState(false);
  const d = q.data;
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try { await fn(); toast(ok); q.reload(); } catch (e) { toast(errMsg(e)); } finally { setBusy(false); }
  };
  const copySpec = async (id: string) => {
    try {
      const r: any = await api.get(`/api/admin/hermes/tasks/${id}/dev-spec`);
      await navigator.clipboard.writeText(r.markdown);
      toast("개발 명세를 복사했습니다 — Claude Code 개발세션에 붙여 넣어 전달하세요(자동 전달 없음)");
    } catch (e) { toast(errMsg(e)); }
  };
  if (!d) return <div className="card" style={{ marginTop: 16 }}><h3>학습·개선</h3><p className="note">{q.loading ? "불러오는 중…" : "자료 없음"}</p></div>;
  const fb = d.feedback || {};
  const props: any[] = (d.proposals || []).filter((p: any) => p.has_proposal || p.stage);
  return <div className="card" style={{ marginTop: 16 }}>
    <h3>학습·개선 <span className="note">(지시서 §12~§16 — 모델 재학습이 아니라 검증된 지식·스킬·평가 사례를 쌓고 고칩니다)</span></h3>
    {d.coach && <AnswerCoach d={d.coach} reload={q.reload} />}
    <h4 style={{ marginTop: 16 }}>답변 피드백</h4>
    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
      <Pill kind={fb.open ? "p-warn" : "p-ok"}>분류 대기 피드백 {fb.open || 0}건</Pill>
      {Object.entries(fb.feedback_by_kind || {}).map(([k, n]: any) => <Pill key={k}>{KIND[k] || k} {n}</Pill>)}
      <Pill kind="p-info">회귀 평가 사례 {fb.regression?.total || 0}건{fb.regression?.last_fail ? ` · 최근 실패 ${fb.regression.last_fail}` : ""}</Pill>
      <Pill>사례 지식 {d.case_knowledge}건</Pill><Pill>운영 기억 {d.ops_memory}건</Pill>
    </div>
    {(fb.repeated_causes || []).length > 0 && <p className="note">반복 원인: {fb.repeated_causes.map((c: any) => `${c.label} ${c.count}회`).join(" · ")}</p>}

    <h4 style={{ marginTop: 12 }}>개선 제안 (발견 → 분석 → 제안 → 협의 → 승인 → 개발 → 시험 → 배포 → 효과 검증)</h4>
    {!props.length ? <p className="note">구조화된 개선 제안이 없습니다.</p> :
      <div className="tbl"><table><thead><tr><th>#</th><th>제안</th><th>단계</th><th>Owner 처리</th></tr></thead><tbody>
        {props.map((p: any) => { const st = p.stage || "PROPOSED"; return <tr key={p.task_id}>
          <td>HT-{p.no}</td>
          <td>{p.title}<div className="note">{p.proposal?.needed || p.action_type}{p.proposal?.frequency ? ` · ${p.proposal.frequency}` : ""}</div></td>
          <td><Pill kind={st === "REJECTED" ? "p-bad" : st === "VERIFIED" || st === "DEPLOYED" ? "p-ok" : "p-info"}>{STAGE[st] || st}</Pill></td>
          <td style={{ whiteSpace: "nowrap" }}>
            {(OWNER_NEXT[st] || []).map((n) => <button key={n} className="btn sm" disabled={busy}
              onClick={() => act(() => api.post(`/api/admin/hermes/tasks/${p.task_id}/stage`, { stage: n, note: n === "DISCUSSING" ? prompt("Hermes 에게 전할 협의 내용") || "" : "" }), `${STAGE[n]} 단계로 기록`)}>{STAGE[n]}</button>)}
            {["APPROVED", "DEVELOPING", "TESTING", "DEPLOYED", "VERIFIED"].includes(st) && <button className="btn sm" onClick={() => copySpec(p.task_id)}>개발 명세 복사</button>}
          </td></tr>; })}
      </tbody></table></div>}

    <h4 style={{ marginTop: 12 }}>업무 스킬 (버전 보존 · 평가 통과 후 승인 · 이전 버전 복구)</h4>
    {!(d.skills || []).length ? <p className="note">등록된 스킬이 없습니다. Hermes 가 오류 사례를 바탕으로 후보를 만들면 여기에 보입니다.</p> :
      <div className="tbl"><table><thead><tr><th>스킬</th><th>최신</th><th>활성</th><th>평가</th><th></th></tr></thead><tbody>
        {d.skills.map((s: any) => <tr key={s.skill_id}>
          <td>{s.name}<div className="note">{s.purpose}{s.reason ? ` · 이유: ${s.reason}` : ""}</div></td>
          <td>v{s.latest_version} <Pill kind={s.latest_status === "EVAL_FAILED" ? "p-bad" : s.latest_status === "EVALUATED" ? "p-warn" : "p-gray"}>{SKILL[s.latest_status] || s.latest_status}</Pill></td>
          <td>{s.active_version ? `v${s.active_version}` : "—"}</td>
          <td className="note">{s.eval ? `${(s.eval.results || []).filter((r: any) => r.passed).length}/${(s.eval.results || []).length} 통과 · 기존 동작 ${s.eval.regression_ok ? "유지" : "문제"}` : "평가 전"}</td>
          <td style={{ whiteSpace: "nowrap" }}>
            {s.latest_status === "EVALUATED" && <button className="btn sm pri" disabled={busy}
              onClick={() => act(() => api.post(`/api/admin/hermes/skills/${encodeURIComponent(s.name)}/activate`, { version: s.latest_version }), "활성화했습니다")}>승인·활성</button>}
            {(s.history || []).filter((h: any) => ["ACTIVE", "EVALUATED"].includes(h.status) && h.version !== s.active_version).slice(-1).map((h: any) =>
              <button key={h.version} className="btn sm" disabled={busy}
                onClick={() => confirm(`v${h.version} 으로 되돌릴까요? (새 버전으로 기록)`) && act(() => api.post(`/api/admin/hermes/skills/${encodeURIComponent(s.name)}/rollback`, { version: h.version }), "되돌렸습니다")}>v{h.version} 로 복구</button>)}
          </td></tr>)}
      </tbody></table></div>}
  </div>;
}
