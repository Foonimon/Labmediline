"use client";
// 채팅 메시지 말풍선 — AI 업무 채팅(/chat)과 에이전트(/personal-agent)가 같이 쓴다.
import { Markdown } from "@/components/Markdown";
import { DataChart, FileCards } from "@/components/DataChart";
import { CorrelationCharts } from "@/components/ComparisonChart";
import { useEffect, useRef, useState } from "react";
import { api, kst } from "@/lib/api";
import { DirectSourcePanel } from "@/components/DirectSourcePanel";
import { ActivityCard } from "@/components/Activity";
import { MasterChangeCard } from "@/components/MasterChange";
import { useMe } from "@/components/Shell";
import { DemoBadge, errMsg, MockBadge, Pill, RuleBadge, St, useToast } from "@/components/ui";

export type Msg = { message_id: string; seq: number; role: string; content: string; content_blocks: any; status: string; created_at: string; run_id?: string };

// sessionId 를 주지 않으면 기존처럼 주소의 ?s= 를 쓴다(/chat).
const urlSid = (sessionId?: string) => sessionId ?? (new URLSearchParams(location.search).get("s") || "");

/** Hermes 에 맡긴 답·자료가 이 대화에 붙을 때까지 자동으로 새로 읽는다(10초 간격, 요청 후 20분까지). 기다리는 중이면 true. */
export function useHermesWait(items: Msg[] | undefined, reload: () => unknown): boolean {
  const xs = items || [];
  let at = -1;
  xs.forEach((m, i) => { if ((m.content_blocks?.evidence?.direct_tools || []).some((t: any) => t.tool === "ask_hermes" && (t.status || t.result?.status) === "OK")) at = i; });
  const asked = at >= 0 && !xs.slice(at + 1).some((m) => m.content_blocks?.kind === "hermes_reply" && m.content_blocks?.status !== "VERIFY") ? xs[at] : null;
  const until = asked ? new Date(/Z|[+-]\d\d:?\d\d$/.test(asked.created_at) ? asked.created_at : asked.created_at + "Z").getTime() + 20 * 60000 : 0;
  const waiting = until > Date.now();
  const fn = useRef(reload); fn.current = reload;
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(() => { if (Date.now() > until) clearInterval(t); else if (document.visibilityState === "visible") fn.current(); }, 10000);
    return () => clearInterval(t);
  }, [waiting, until]);
  return waiting;
}

export function Bubble({ m, selected, onSelect, onOpen, onChoice, sessionId }: { m: Msg; selected: boolean; onSelect: () => void; onOpen: (k: string) => void; onChoice: (c: any, label: string) => void; sessionId?: string }) {
  const b = m.content_blocks || {};
  if (m.role === "user" && b.kind === "work_record_confirmation") return <div className="msg c"><div className="meta"><Pill kind="p-info">업무 기록 확인 제출</Pill> 원본 보존용 직원 확인 메시지</div>{m.content}</div>;
  if (b.kind === "attachment") return <AttachmentCard m={m} sessionId={sessionId} />;
  if (m.role === "user") return <div className="msg u">{m.content}
    {m.status !== "SENDING" && m.status !== "SEND_FAILED" && m.message_id && !m.message_id.startsWith("tmp") && <div><SaveKnowledgeChip m={m} /></div>}
    {m.status === "SENDING" && <div className="send-state" aria-live="polite">전송 중…</div>}
    {m.status === "SEND_FAILED" && <div className="send-state err" role="alert">전송 실패 — 입력창의 문장을 다시 보내세요</div>}</div>;
  const v = b.verification;
  // Owner 2026-12-01: AI 직접 대화는 모델·DB 조회만 표시(제한 모드·AI-first·검색 경로·검증 표기 없음)
  const direct = b.execution_route === "DIRECT_AGENT" || b.execution_route === "DIRECT_AGENT_FAILED" || b.execution_route === "DIRECT_AGENT_CANCELLED";
  if (direct) return (
    <div className={`msg a${selected ? " sel" : ""}`} onClick={onSelect}>
      <div className="meta">
        <Pill kind="p-info">AI · {b.model_id || b.provider}</Pill>
        {b.execution_route === "DIRECT_AGENT" && <Pill kind="p-info" title="AI가 필요한 회사 DB만 도구로 직접 조회(권한은 서버가 확인)">회사 DB 조회 {b.evidence?.direct_tools?.length || 0}회{b.web_available ? " · 웹 검색 가능" : ""}</Pill>}
        {b.execution_route === "DIRECT_AGENT" && <WebStatePill b={b} />}
        {b.execution_route === "DIRECT_AGENT" && <FactPill v={v} />}
        {b.hermes_verification && <HermesPill v={b.hermes_verification} />}
        {b.execution_route === "DIRECT_AGENT_FAILED" && <Pill kind="p-bad">AI 응답 실패</Pill>}
        {(m.status === "PARTIAL" || b.cancelled || b.execution_route === "DIRECT_AGENT_CANCELLED") && <Pill kind="p-warn" title="직원이 생성 중단을 눌렀습니다 — 완료 답변이 아님">중단된 답변</Pill>}
        {b.truncated && <Pill kind="p-warn" title="AI 출력 길이 한도에 닿아 끝까지 쓰지 못했습니다">출력 한도 도달</Pill>}
        <span>{kst(m.created_at)}</span>
      </div>
      <Markdown text={m.content} idPrefix={`m${String(m.message_id).slice(0, 8)}`} actions={b.execution_route === "DIRECT_AGENT"} filename={`AI답변_${String(m.created_at || "").slice(0, 10)}`} />
      {(b.evidence?.direct_tools || []).filter((t: any) => t.result?.status === "NEEDS_CONFIRMATION").flatMap((t: any) => t.result.records || [])
        .filter((r: any) => r.proposal_id).map((r: any) => <SaveProposalCard key={r.proposal_id} p={r} sessionId={urlSid(sessionId)} />)}
      {b.calendar_changes?.length > 0 && <div className="note">캘린더 실제 반영 {b.calendar_changes.length}건</div>}
      {b.calendar_changes?.map((change: {change_id: string}) => <ScheduleUndo key={change.change_id} changeId={change.change_id} />)}
      {b.calendar_proposal && <div className="acts">
        <button className="btn sm pri" onClick={e => { e.stopPropagation(); onChoice({schedule_confirm_id:b.calendar_proposal.proposal_id}, "일정 제안 확정"); }}>이 일정 변경 확정</button>
        <span className="note">완료·휴가 일정 변경이라 아직 반영되지 않았습니다.</span></div>}
      {Array.isArray(b.comparison_charts) && b.comparison_charts.length > 0 && <CorrelationCharts charts={b.comparison_charts} />}
      {Array.isArray(b.charts) && b.charts.map((c: any, i: number) => <DataChart key={i} c={c} />)}
      {Array.isArray(b.source_pages) && b.source_pages.length > 0 && <div className="src-pages" onClick={(e) => e.stopPropagation()}>
        {b.source_pages.map((g: any) => <figure key={g.url} className="gen-img">
          <a href={g.url} target="_blank" rel="noopener noreferrer" title="크게 보기"><img src={g.url} alt={`${g.title} ${g.locator || g.page_no + "쪽"}`} loading="lazy" /></a>
          <figcaption className="note">원본 · {g.document_code} {g.title} · {g.locator || `${g.page_no}쪽`} · <a href={g.url} download={`${g.document_code}_${g.page_no}.png`}>저장</a></figcaption></figure>)}</div>}
      {Array.isArray(b.generated_files) && b.generated_files.length > 0 && <FileCards files={b.generated_files} />}
      {Array.isArray(b.generated_images) && b.generated_images.length > 0 && <div className="row" style={{ flexWrap: "wrap", gap: 8, marginTop: 6 }} onClick={(e) => e.stopPropagation()}>
        {b.generated_images.map((g: any) => <figure key={g.file_id} className="gen-img">
          <a href={g.url} target="_blank" rel="noopener noreferrer" title="크게 보기"><img src={g.url} alt={g.caption || "AI 생성 이미지"} loading="lazy" /></a>
          <figcaption className="note">AI 생성 이미지 · {g.model} · 약 ${g.cost_usd} · <a href={g.url} download={g.filename}>저장</a> · 회사 DB 등록 아님</figcaption></figure>)}</div>}
      {(b.evidence?.direct_tools || []).some((t: any) => t.tool === "generate_image" && (t.status === "BLOCKED" || t.result?.status === "BLOCKED")) &&
        <div className="row" style={{ marginTop: 6 }}><Pill kind="p-warn" title="유료 이미지 모델은 Owner 승인 후 켜집니다">이미지 생성: 운영 미활성(Owner 승인 대기)</Pill></div>}
      {Array.isArray(b.master_change_ids) && b.master_change_ids.map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {Array.isArray(b.save_failures) && b.save_failures.length > 0 && <div className="save-fail" role="alert"><b>저장되지 않은 것이 있습니다</b><ul>{b.save_failures.map((x: any, i: number) => <li key={i}>{x.label}: {x.reason}</li>)}</ul></div>}
      {Array.isArray(b.activity_ids) && b.activity_ids.map((id: string) => <ActivityCard key={id} id={id} />)}
      {b.kind === "master_change" && (b.request_ids || (b.request_id ? [b.request_id] : [])).map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {Array.isArray(b.registration_proposals) && [...new Set(b.registration_proposals.map((x: any) => x.document_id || ""))].map((doc: any) =>
        <DirectSourcePanel key={doc || "session"} sessionId={urlSid(sessionId)} documentId={doc || undefined} />)}
      {b.execution_route === "DIRECT_AGENT" && !(b.evidence?.web?.results?.length || b.evidence?.web_sources?.length) && <div className="row" style={{ marginTop: 6 }}><SaveKnowledgeChip m={m} /></div>}
      {b.truncated && <div className="row" style={{ marginTop: 6 }}><button type="button" className="chip" onClick={(e) => { e.stopPropagation(); onChoice(undefined, "앞 답변이 출력 한도에서 끊겼어. 끊긴 곳부터 이어서 계속 써줘"); }}>이어서 쓰기</button></div>}
      {b.execution_route === "DIRECT_AGENT" && m.message_id && !String(m.message_id).startsWith("tmp") && <FeedbackBar m={m} b={b} sessionId={urlSid(sessionId)} />}
      {(b.evidence?.direct_tools?.length > 0 || b.evidence?.web) && <div className="row" style={{ marginTop: 6 }}>
        {b.evidence?.direct_tools?.length > 0 && <button className="chip" onClick={(e) => { e.stopPropagation(); onOpen("ev"); }}>근거·출처 보기</button>}
        {b.evidence?.web && <button className="chip" onClick={(e) => { e.stopPropagation(); onOpen("web"); }}>웹검색 출처 보기</button>}</div>}
    </div>
  );
  return (
    <div className={`msg a${selected ? " sel" : ""}`} onClick={onSelect}>
      <div className="meta">
        {b.planner_transport === "MOCK_HTTP" ? <Pill kind="p-warn">Gemini 모의 HTTP · 실제 AI 아님</Pill> : b.planner_transport === "BLOCKED" ? <Pill kind="p-warn">Gemini 요청 차단 · 외부 미호출</Pill> : b.planner_transport === "LIVE_FREE_TRIAL" ? <Pill kind="p-warn">Gemini 무료 시험 · {b.model_id}</Pill> : b.provider === "fixture" ? <DemoBadge /> : b.provider === "manual" ? <Pill kind="p-warn">수동 Claude 응답 (본인 세션)</Pill> : b.provider?.startsWith("test_") ? <Pill kind="p-warn" title={b.execution_route === "DIRECT_AGENT" ? "임시 시험용 외부 AI — 테스트 계정 전용, 답변 검증기 없음(권한은 도구 실행 시 서버 강제)" : "임시 시험용 외부 AI — 테스트 계정 전용, 근거 검증 적용"}>외부 AI 시험 · {b.model_id}</Pill> : <RuleBadge />}
        {b.execution_route === "DIRECT_AGENT" && <Pill kind="p-info" title="AI가 대화·일반 지식으로 답하고 필요한 회사 DB만 도구로 직접 조회">AI 직접 응답 · 회사 DB 조회 {b.evidence?.direct_tools?.length || 0}회{b.web_available ? " · 웹 검색 가능" : ""}{b.agent_usage?.latency_ms ? ` · ${(b.agent_usage.latency_ms / 1000).toFixed(1)}초` : ""}</Pill>}
        {b.hermes_verification && <HermesPill v={b.hermes_verification} />}
        {b.task_status?.state && <Pill kind={b.task_status.state === "COMPLETED" ? "p-ok" : ["FAILED", "NOT_EXECUTED"].includes(b.task_status.state) ? "p-bad" : "p-warn"}
          title={`실행 도구: ${(b.task_status.tools || []).join(", ") || "없음"}${b.task_status.note ? " · " + b.task_status.note : ""}`}>
          업무 상태: {({ COMPLETED: "완료", PARTIAL: "부분 완료", NEEDS_CONFIRMATION: "확인 필요", PENDING_APPROVAL: "승인 대기", NO_RESULTS: "검색 결과 없음", FAILED: "실행 실패", NOT_EXECUTED: "조회 미실행" } as Record<string, string>)[b.task_status.state] || b.task_status.state}
          {b.task_status.note ? ` · ${b.task_status.note}` : ""}</Pill>}
        {b.kind === "hermes_reply" && <Pill kind="p-info" title="직원 요청으로 Hermes(총괄 AI)가 대화·회사 DB 에서 찾아 답함">Hermes 답변</Pill>}
        {b.execution_route === "RESTRICTED_LEGACY" && <Pill kind="p-warn" title="모델 주도 도구 계획이 아닌 기존 제한 처리 경로">제한 모드 · AI-first 미실행</Pill>}
        {b.execution_route === "DEMO_PLANNER" && <Pill kind="p-warn">모의 Planner · 실제 AI 아님</Pill>}
        {b.execution_route === "AI_FIRST_FAILED_LEGACY_FALLBACK" && <Pill kind="p-bad" title="Gemini AI-first 를 시도했으나 실패해 기존 처리 경로가 답함">AI-first 실패({b.ai_first_failed?.reason || "사유 미상"}) → 규칙 엔진</Pill>}
        {b.execution_route === "AI_FIRST_TRIAL" && b.planner_transport === "LIVE_FREE_TRIAL" && b.harness_grounded && <Pill kind="p-ok">Gemini(하네스 근거)</Pill>}
        {b.execution_route === "AI_FIRST_TRIAL" && b.planner_transport === "LIVE_FREE_TRIAL" && !b.harness_grounded && b.final_response_status === "DETERMINISTIC_FALLBACK" && <Pill kind="p-warn">제한 모드 · 서버 확인 결과</Pill>}
        {b.execution_route === "EXPLICIT_SERVER_CONFIRM" && <Pill kind="p-info">사용자 확정 · 서버 실행</Pill>}
        {b.search_mode?.selected && <Pill kind="p-ink">검색 경로: {b.search_mode.selected}</Pill>}
        {b.search_mode?.web_execution && <Pill kind="p-info">실행: {b.search_mode.web_execution}</Pill>}
        {b.evidence?.web?.is_mock && <MockBadge />}
        {b.evidence?.context_window?.compacted && <Pill kind="p-info" title={b.evidence.context_window.checkpoint_summary || ""}>맥락 자동 압축 CK-{b.evidence.context_window.checkpoint_no} · 원문 보존{b.evidence.context_window.is_mock ? " · MOCK 토큰" : ""}</Pill>}
        {b.evidence?.restored_context && <Pill kind="p-info">이전 세션 맥락 {b.evidence.restored_context.items.length}건 복원</Pill>}
        {v && b.execution_route !== "DIRECT_AGENT" && <St s={v.status} />}
        {m.status === "NEEDS_INPUT" && <St s="AMBIGUOUS" />}
        <span>{kst(m.created_at)}</span>
      </div>
      {b.kind === "hermes_reply" ? <Markdown text={m.content} idPrefix={`m${String(m.message_id).slice(0, 8)}`} actions filename="Hermes자료" /> : <div className={b.provider === "fixture" || b.provider === "manual" || b.provider?.startsWith("test_") ? "ai" : ""}>{m.content}</div>}
      {b.kind === "master_change" && (b.request_ids || (b.request_id ? [b.request_id] : [])).map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {/* AI 업무 실행이 만든 정정 요청 초안 — 직원이 확인·제출(관리자 승인 후 반영) */}
      {Array.isArray(b.master_change_ids) && b.master_change_ids.map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {/* AI 가 확인한 QC·Cal·서비스리포트 등록 후보 — 'DB 직접 등록' 버튼으로 직원이 확정 */}
      {Array.isArray(b.registration_proposals) && [...new Set(b.registration_proposals.map((x: any) => x.document_id || ""))].map((doc: any) =>
        <DirectSourcePanel key={doc || "session"} sessionId={urlSid(sessionId)} documentId={doc || undefined} />)}
      {v?.claims_by_source && <div className="note">Claim 근거 구분: {Object.entries(v.claims_by_source).map(([k, counts]: [string, any]) => {
        const labels: Record<string,string> = {COMPANY_FACT:"회사 사실",GENERAL_TECHNICAL:"일반 설명",EXTERNAL_SOURCE:"외부 근거",AI_INFERENCE:"AI 추론",STAFF_REPORTED:"직원 보고"};
        const n = Number(counts.VERIFIED || 0) + Number(counts.UNVERIFIED || 0) + Number(counts.NOT_APPLICABLE || 0) + Number(counts.CONTRADICTED || 0);
        return (labels[k] || k) + " " + n + "건" + (counts.UNVERIFIED ? " (의미 검증 미완료 " + counts.UNVERIFIED + ")" : "");
      }).join(" · ")} — PASS는 자동 차단 검사 결과이며 모든 자연어 사실의 검증을 뜻하지 않습니다.</div>}
      {v?.general_numbers?.length > 0 && <div className="note">일반 지식 수치(회사 DB 근거 아님): {v.general_numbers.join(", ")}</div>}
      {v?.blocked_sentences?.length > 0 && <div className="note">검증 차단 {v.blocked_sentences.length}문장 — 근거 없는 수치 {v.unknown_numbers.join(", ") || "-"} / 기록 ID {v.unknown_citations.join(", ") || "-"}</div>}
      {b.calendar_proposal && <div className="acts">
        <button className="btn sm pri" onClick={e => { e.stopPropagation(); onChoice({schedule_confirm_id:b.calendar_proposal.proposal_id}, "일정 제안 확정"); }}>이 일정 제안 확정</button>
        <span className="note">제안은 실행되지 않았습니다. 확정 시 최신 권한·일정 조건을 다시 검증합니다.</span>
      </div>}
      {b.calendar_changes?.map((change: {change_id: string}) => <ScheduleUndo key={change.change_id} changeId={change.change_id} />)}
      {b.options && (
        <div className="row" style={{ marginTop: 6 }}>
          {b.options.map((o: any) => <button key={o.customer_id} className="btn sm" onClick={(e) => { e.stopPropagation(); onChoice({ customer_id: o.customer_id, ...(b.task?.task_id ? { task_id: b.task.task_id } : {}) }, `${o.label} 입니다`); }}>{o.label}</button>)}
        </div>
      )}
      {b.evidence && (
        <div className="acts">
          <button className="chip" onClick={(e) => { e.stopPropagation(); onOpen("ev"); }}>근거·출처 보기</button>
          {b.evidence.cbr && <button className="chip" onClick={(e) => { e.stopPropagation(); onOpen("cbr"); }}>사례 분석</button>}
          {b.evidence.web && <button className="chip" onClick={(e) => { e.stopPropagation(); onOpen("web"); }}>외부 자료</button>}
        </div>
      )}
      {b.evidence?.context?.device_options && (
        <div className="row" style={{ marginTop: 6 }}>
          <span className="note">장비 선택:</span>
          {b.evidence.context.device_options.map((o: any) => <button key={o.device_id} className="btn sm" onClick={(e) => { e.stopPropagation(); onChoice({ device_id: o.device_id }, `${o.label} 장비야`); }}>{o.label}</button>)}
        </div>
      )}
    </div>
  );
}


function AttachmentCard({ m, sessionId }: { m: Msg; sessionId?: string }) {
  const b = m.content_blocks || {};
  const me = useMe();
  const [st, setSt] = useState<any>(null);
  useEffect(() => {
    let alive = true;
    let timer: any;
    const sidm = urlSid(sessionId);
    const tick = async () => {
      try {
        const d = await api.get(`/api/sessions/${sidm}/attachments/${b.document_id}`);
        if (!alive) return;
        setSt(d);
        if (["QUEUED", "PROCESSING"].includes(d.status)) timer = setTimeout(tick, 3000);
      } catch { if (alive) timer = setTimeout(tick, 5000); }
    };
    tick();
    return () => { alive = false; clearTimeout(timer); };
  }, [b.document_id, sessionId]);
  const c = st?.candidates || {};
  const preview = `/api/sessions/${urlSid(sessionId)}/attachments/${b.document_id}/preview`;
  // Owner 2026-12-01: AI 대화 계정은 첨부를 강제 분류·등록 카드로 보여주지 않는다. 파일만 표시하고 처리(읽기·등록 제안)는 AI 가 대화 맥락으로 판단.
  if (me?.ai_models?.some((x) => x.available)) return (
    <div className="msg u att">
      {/\.(png|jpe?g|gif|webp|bmp)$/i.test(b.filename || "") && <a href={preview} target="_blank" rel="noreferrer">
        <img src={preview} alt={b.filename} loading="lazy" style={{ display: "block", maxWidth: "100%", maxHeight: 260, borderRadius: 8, marginBottom: 6 }} /></a>}
      <div>📎 <b>{b.filename}</b> <span className="note">· {!st || ["QUEUED", "PROCESSING"].includes(st.status) ? "읽는 중…" : st.status === "FAILED" ? `읽기 실패: ${st.error || "원인 미상"}` : "AI가 읽을 수 있음"}</span></div>
    </div>
  );
  return (
    <div className="msg u att">
      <div>📎 <b>{b.filename}</b> <span className="note">· {st?.data_type_label || b.data_type}{st ? ` · ${st.code}` : ""}</span></div>
      {!st ? <div className="note">상태 확인 중…</div>
        : ["QUEUED", "PROCESSING"].includes(st.status) ? <div className="note">OCR·추출 처리 중… (다른 화면으로 가도 계속 처리됩니다)</div>
        : st.status === "FAILED" ? <div className="note">처리 실패: {st.error || "원인 미상"} — 관리자 확인 필요</div>
        : <div className="note">처리 완료 — 후보 {st.total}건{c.REGISTERED ? " · 직원 등록 "+c.REGISTERED : ""}{c.APPROVED ? ` · 승인 ${c.APPROVED}` : ""}{c.VERIFIED ? ` · 검증 통과 ${c.VERIFIED}` : ""}{c.NEEDS_INPUT ? ` · 보완 필요 ${c.NEEDS_INPUT}` : ""}{c.FAILED ? ` · 실패 ${c.FAILED}` : ""}
            {me.role === "ADMIN" ? <> · <a href={`/review?doc=${st.document_id}`}>원본 비교 검수 →</a></> : ["SERVICE_REPORT","QC_CAL"].includes(st.data_type) ? " · 기본 검증 후 직접 등록 가능" : " · 기존 승인 정책 유지"}</div>}
      {st && !["QUEUED","PROCESSING","FAILED"].includes(st.status) && ["SERVICE_REPORT","QC_CAL"].includes(st.data_type) &&
        <DirectSourcePanel sessionId={urlSid(sessionId)} documentId={b.document_id}
          onRegistered={()=>api.get("/api/sessions/"+urlSid(sessionId)+"/attachments/"+b.document_id).then(setSt).catch(()=>{})}/>}
      {st && !["QUEUED", "PROCESSING"].includes(st.status) && !c.APPROVED && !c.REGISTERED && (
        <div className="row" style={{ gap: 4 }}><span className="note">유형이 틀렸으면:</span>
          {[["SERVICE_REPORT", "서비스리포트"], ["QC_CAL", "QC·Cal"], ["CONSULTATION", "상담"], ["MANUAL", "매뉴얼"]].filter(([k]) => k !== st.data_type).map(([k, l]) => (
            <button key={k} className="btn sm" onClick={async () => { try { setSt(await api.post(`/api/sessions/${urlSid(sessionId)}/attachments/${b.document_id}/retype`, { data_type: k })); } catch (e: any) { alert(e?.message || e); } }}>{l}(으)로 다시</button>))}
        </div>)}
    </div>
  );
}


export function ScheduleUndo({changeId}: {changeId: string}) {
  const [busy, setBusy] = useState(false);
  const [undone, setUndone] = useState(false);
  const toast = useToast();
  return <button className="btn sm" disabled={busy || undone} onClick={async event => {
    event.stopPropagation();
    setBusy(true);
    try {
      await api.post(`/api/team/events/changes/${changeId}/undo`);
      setUndone(true);
      toast("일정 변경을 되돌렸습니다.");
    } catch (error) {
      toast(errMsg(error), true);
    } finally {
      setBusy(false);
    }
  }}>{undone ? "되돌림 완료" : "일정 되돌리기"}</button>;
}

/** 웹 검색 상태(사용자 설정 ↔ 서버 실제 실행 분리 표시). MOCK 은 실제 검색으로 표시하지 않는다. */
function WebStatePill({ b }: { b: any }) {
  const w = b.evidence?.web;
  if (w) {
    if (w.is_mock) return <Pill kind="p-warn">웹검색 MOCK · 실제 검색 아님</Pill>;
    if (w.status === "OK") return <Pill kind="p-info" title="외부 공개 웹(Google 검색) — 회사 DB 아님, 미검증">웹검색 실행 · 출처 {w.count}건</Pill>;
    return <Pill kind="p-bad" title={w.error || ""}>웹검색 {w.status === "NO_RESULTS" || w.status === "NOT_EXECUTED" ? "결과 없음" : "실패"}</Pill>;
  }
  const ws = b.web_search;
  if (ws?.requested && !ws.available) return <Pill kind="p-warn" title={`서버 설정: ${ws.reason}`}>웹 검색 켜짐 · 서버 미연결(실제 검색 안 함)</Pill>;
  return null;
}


// Owner 2026-12-08: 대화 중 특정 내용을 사내 DB(공용 지식)로 저장 — 저장 전 내용을 다듬을 수 있다. 웹검색 근거 답변은 서버가 거부(별도 승인·검수 흐름).
function SaveKnowledgeChip({ m }: { m: Msg }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(m.content || "");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  if (done) return <span className="note">사내 DB 저장됨</span>;
  if (!open) return <button className="chip" onClick={e => { e.stopPropagation(); setOpen(true); }} title="이 내용을 모든 직원이 찾을 수 있는 사내 DB(공용 지식)로 저장">DB 저장</button>;
  const save = async () => {
    setBusy(true);
    try { await api.post("/api/knowledge/from-message", { message_id: m.message_id, content: text }); setDone(true); toast?.("사내 DB에 저장했습니다"); }
    catch (e) { toast?.(errMsg(e)); } finally { setBusy(false); }
  };
  return <div className="note" onClick={e => e.stopPropagation()} style={{ width: "100%" }}>
    <textarea value={text} onChange={e => setText(e.target.value)} rows={4} style={{ width: "100%" }} maxLength={4000} aria-label="저장할 내용" />
    <div className="row"><button className="btn sm pri" disabled={busy || text.trim().length < 2} onClick={save}>{busy ? "저장 중…" : "사내 DB에 저장"}</button>
      <button className="btn sm" onClick={() => setOpen(false)}>취소</button><span>모든 직원 AI 검색에 쓰이며 관리자·팀장이 수정할 수 있습니다.</span></div>
  </div>;
}


/** 지시서 §2(2026-12-16): 공용 지식·웹 자료 저장 제안 — 저장될 내용을 그대로 보여 주고 [저장]/[저장 안 함]. 서버가 본인·해시·만료(30분)를 확인하고 제안 내용 그대로 저장. */
function SaveProposalCard({ p, sessionId }: { p: any; sessionId: string }) {
  const toast = useToast();
  const [state, setState] = useState<string | null>(null);
  const expired = new Date(p.expires_at).getTime() < Date.now();
  const decide = async (decision: "APPROVE" | "REJECT") => {
    try {
      const r = await api.post<any>(`/api/sessions/${sessionId}/save-proposals/${p.proposal_id}`, { decision, content_hash: p.content_hash });
      setState(r.status); toast(r.status === "APPROVED" ? (p.source_type === "WEB" ? "저장했습니다(Hermes 웹 검수 후 공유)" : "사내 DB(공용 지식)에 저장했습니다") : "저장하지 않았습니다");
    } catch (e) { toast(errMsg(e)); }
  };
  return <div className="save-prop" onClick={(e) => e.stopPropagation()}>
    <div className="row" style={{ justifyContent: "space-between" }}><b>💾 사내 DB 저장 제안</b>
      <span className="note">{p.target === "CUSTOMER_NOTE" ? "거래처 특이사항" : "공용 지식"} · {p.source_type === "WEB" ? "웹 자료(Hermes 검수 후 공유)" : "대화 내용"}</span></div>
    <div className="save-prop-body">{p.content}</div>
    {p.source_urls?.length > 0 && <div className="note">출처: {p.source_urls.map((u: string, i: number) => <a key={i} href={u} target="_blank" rel="noopener noreferrer nofollow">[{i + 1}] </a>)}</div>}
    <div className="note">공유 범위: {p.scope}</div>
    {state ? <Pill kind={state === "APPROVED" ? "p-ok" : "p-warn"}>{state === "APPROVED" ? "저장됨" : state === "REJECTED" ? "저장 안 함" : state === "EXPIRED" ? "시간 지남" : state}</Pill>
      : expired ? <span className="note">제안 시간(30분)이 지났습니다 — AI 에게 다시 요청하세요</span>
      : <div className="row" style={{ gap: 6 }}><button className="btn sm pri" onClick={() => decide("APPROVE")}>저장</button><button className="btn sm" onClick={() => decide("REJECT")}>저장 안 함</button></div>}
  </div>;
}


/** 지시서 §6: 회사 DB 주장(기록 번호·건수·완료 주장)만 이번 조회 결과와 대조한 결과. 일반 설명은 대조하지 않는다. */
function FactPill({ v }: { v: any }) {
  if (!v || v.mode !== "DIRECT_AGENT_FACTCHECK") return null;
  const types: Record<string, string> = { COMPANY_DB: "회사 DB", MANUFACTURER: "제조사 자료", STAFF_REPORT: "직원 경험", WEB: "웹", TOOL_ACTION: "실행 결과", INFERENCE: "AI 추론", GENERAL: "일반 설명" };
  const src = (v.source_types || []).map((t: string) => types[t] || t).join(" · ");
  if (v.status === "FAIL") return <Pill kind="p-bad" title={`출처: ${src}`}>DB 확인 안 됨{v.unbacked_ids?.length ? `: ${v.unbacked_ids.join(", ")}` : ""}{v.unbacked_write_claim ? " · 완료 주장 근거 없음" : ""}</Pill>;
  if (v.status === "WARN") return <Pill kind="p-warn" title={`조회 결과에 없는 건수: ${(v.unbacked_counts || []).join(", ")} · 출처: ${src}`}>건수 확인 필요</Pill>;
  if (v.status === "PASS") return <Pill kind="p-ok" title={`답의 기록 번호·건수가 이번 조회 결과와 일치 · 출처: ${src}`}>DB 대조 일치</Pill>;
  return null;
}


/** 지시서 §9.2: 웹 이중 검수 단계 구분(Gemini 최초 검색 · web_check 재검색(서버 기록) · Hermes 자체 검색(Hermes 보고) · 확인된 출처). */
function dcText(dc: any): string {
  if (!dc) return "";
  const wc = dc.web_check || {};
  const self = ({ DONE: "실행(Hermes 보고·서버 미확인)", NOT_AVAILABLE: "사용 불가", NOT_RUN: "안 함", NOT_REPORTED: "보고 없음" } as Record<string, string>)[dc.hermes_self_search?.status] || dc.hermes_self_search?.status;
  return [`① Gemini 최초 검색 출처 ${dc.gemini_initial?.sources ?? 0}곳`,
    `② web_check 재검색: ${wc.status === "RUN" ? `${wc.with_results}건(서버 기록${wc.mock ? " · MOCK" : ""})` : wc.status === "FAILED" ? "실패" : "미실행"}`,
    `③ Hermes 자체 검색: ${self}`, `④ 확인된 출처 ${dc.confirmed_sources?.length ?? 0}곳`].join("\n");
}


/** 지시서 §16: AI 답변 피드백 — 본인 대화에서만. Hermes 가 원인을 분류해 데이터·검색·스킬·도구 개선과 회귀 평가로 연결한다. */
const FB: Record<string, string> = { CORRECT: "정확함", WRONG: "정보가 잘못됨", INSUFFICIENT: "정보가 부족함", WRONG_DEVICE: "다른 장비 정보",
  STALE: "이미 수정된 과거 정보", NOT_EXECUTED: "요청한 일이 실행 안 됨", SOURCE_MISMATCH: "원본과 설명이 다름" };
function FeedbackBar({ m, b, sessionId }: { m: any; b: any; sessionId: string }) {
  const [cur, setCur] = useState<string | null>(b.feedback?.kind || null);
  const [busy, setBusy] = useState(false);
  const send = async (kind: string) => {
    const note = kind === "CORRECT" ? "" : (prompt(`'${FB[kind]}' — 무엇이 문제였는지 짧게 적어 주세요(선택)`) ?? null);
    if (note === null) return;
    setBusy(true);
    try { await api.post(`/api/sessions/${sessionId}/messages/${m.message_id}/feedback`, { kind, note }); setCur(kind); }
    catch { /* 화면 유지 — 다시 누르면 됨 */ } finally { setBusy(false); }
  };
  return <div className="row fb-bar" style={{ marginTop: 6, gap: 6 }} onClick={(e) => e.stopPropagation()}>
    <button className={`chip${cur === "CORRECT" ? " on" : ""}`} disabled={busy} onClick={() => send("CORRECT")} aria-pressed={cur === "CORRECT"}>👍 정확함</button>
    <select aria-label="답변 문제 알리기" disabled={busy} value={cur && cur !== "CORRECT" ? cur : ""} onChange={(e) => e.target.value && send(e.target.value)}>
      <option value="">문제 알리기…</option>
      {Object.entries(FB).filter(([k]) => k !== "CORRECT").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
    </select>
    {cur && <span className="note">피드백: {FB[cur]} — Hermes 가 원인을 확인합니다</span>}
  </div>;
}


/** Hermes 사후 검증(웹 이중 검수·DB 대조) 결과 — 직접 대화·기존 경로 공통(지시서 §26 상태 표시 정합성). */
function HermesPill({ v }: { v: any }) {
  return <Pill kind={v.verdict === "OK" ? "p-ok" : v.verdict === "MISMATCH" ? "p-bad" : "p-warn"}
          title={[v.notes || "", dcText(v.double_check)].filter(Boolean).join("\n")}>{v.scope === "WEB" ? "Hermes 웹 이중 검수" : "Hermes 검증"}: {(v.scope === "WEB"
            ? { OK: "웹 재확인 일치", MISMATCH: "웹 재확인 불일치", UNSURE: "판단 보류", NOT_RUN: "미실행" }
            : { OK: "DB 와 일치", MISMATCH: "DB 와 불일치", UNSURE: "판단 보류", NOT_RUN: "미실행" } as Record<string, string>)[v.verdict] || v.verdict}
          {v.double_check && !v.double_check.independent ? " · 독립 재검색 없음" : ""}</Pill>;
}

