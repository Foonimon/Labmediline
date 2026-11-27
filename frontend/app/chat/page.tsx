"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, kst, newRequestId } from "@/lib/api";
import { EvidencePanel, WebPanel } from "@/components/Evidence";
import { CbrPanel } from "@/components/Cbr";
import { WorkRecordPanel } from "@/components/WorkRecord";
import { DemoBadge, errMsg, MockBadge, Pill, RuleBadge, St, useToast } from "@/components/ui";

type Msg = { message_id: string; seq: number; role: string; content: string; content_blocks: any; status: string; created_at: string; run_id?: string };
const EV_LABEL: Record<string, string> = { status: "상태", plan: "식별·계획", retrieval: "SQL 조회", web: "웹 검색", work_record: "업무 기록 갱신", cbr: "사례 분석" };

export default function ChatPage() {
  const toast = useToast();
  const [sessions, setSessions] = useState<any[]>([]);
  const [sid, setSid] = useState<string | null>(null);
  const [data, setData] = useState<{ session: any; items: Msg[]; active_run: any } | null>(null);
  const [text, setText] = useState("");
  const [provider, setProvider] = useState("fixture");
  const [run, setRun] = useState<any>(null);
  const [events, setEvents] = useState<{ type: string; data: any }[]>([]);
  const [tab, setTab] = useState("wr");
  const [wrVer, setWrVer] = useState(0);
  const [manualText, setManualText] = useState("");
  const [selMsg, setSelMsg] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const loadSessions = useCallback(async () => {
    const d = await api.get("/api/sessions");
    setSessions(d.items);
    return d.items as any[];
  }, []);
  const loadMessages = useCallback(async (id: string) => {
    const d = await api.get(`/api/sessions/${id}/messages`);
    setData(d);
    if (d.active_run?.status === "WAITING_MANUAL") setRun(d.active_run);
    setTimeout(() => endRef.current?.scrollIntoView({ block: "end" }), 50);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const items = await loadSessions();
        const q = new URLSearchParams(location.search).get("s");
        const first = q || items[0]?.session_id;
        if (first) setSid(first);
      } catch (e) { toast(errMsg(e), true); }
    })();
  }, [loadSessions, toast]);
  useEffect(() => {
    if (!sid) return;
    history.replaceState(null, "", `/chat?s=${sid}`);
    setData(null); setRun(null); setEvents([]); setSelMsg(null); // 이전 세션 내용이 남아 보이지 않도록 즉시 비움
    loadMessages(sid).catch((e) => toast(errMsg(e), true));
  }, [sid, loadMessages, toast]);

  const newSession = async () => {
    const s = await api.post("/api/sessions", {});
    await loadSessions();
    setSid(s.session_id);
  };

  const follow = (runId: string) => {
    setEvents([]);
    const es = new EventSource(`/api/v1/agent/runs/${runId}/events`);
    const push = (type: string) => (e: MessageEvent) => setEvents((x) => [...x, { type, data: JSON.parse(e.data) }]);
    ["status", "plan", "retrieval", "web", "work_record", "cbr"].forEach((t) => es.addEventListener(t, push(t) as EventListener));
    const finish = async () => {
      es.close();
      const r = await api.get(`/api/v1/agent/runs/${runId}`);
      setRun(r.status === "WAITING_MANUAL" ? r : null);
      if (sid) await loadMessages(sid);
      await loadSessions();
      setWrVer((v) => v + 1);
      if (r.status === "FAILED") toast(`실행 실패: ${r.error_code || ""}`, true);
    };
    es.addEventListener("done", finish as EventListener);
    es.onerror = () => { es.close(); setTimeout(finish, 800); };
  };

  const send = async (msg: string, choice?: any) => {
    if (!sid || !msg.trim()) return;
    try {
      const r = await api.post("/api/v1/agent/runs", { session_id: sid, text: msg, request_id: newRequestId(), choice, provider });
      setText("");
      setData((d) => d && { ...d, items: [...d.items, { message_id: "pending", seq: 1e9, role: "user", content: msg, content_blocks: null, status: "COMPLETE", created_at: new Date().toISOString() }] });
      setRun(r);
      follow(r.run_id);
    } catch (e) { toast(errMsg(e), true); }
  };

  const submitManual = async () => {
    if (!run) return;
    try {
      await api.post(`/api/v1/agent/runs/${run.run_id}/manual-result`, { text: manualText });
      setManualText(""); setRun(null);
      if (sid) await loadMessages(sid);
      setWrVer((v) => v + 1);
    } catch (e) { toast(errMsg(e), true); }
  };

  const patchSettings = async (p: any) => {
    if (!sid) return;
    try {
      const s = await api.patch(`/api/sessions/${sid}`, p);
      setData((d) => d && { ...d, session: s });
    } catch (e) { toast(errMsg(e), true); }
  };

  const assistantMsgs = useMemo(() => (data?.items || []).filter((m) => m.role === "assistant" && m.content_blocks?.evidence), [data]);
  const focus = useMemo(() => assistantMsgs.find((m) => m.message_id === selMsg) || assistantMsgs[assistantMsgs.length - 1], [assistantMsgs, selMsg]);
  const ev = focus?.content_blocks?.evidence;
  const busy = run && !["COMPLETED", "FAILED", "NEEDS_INPUT", "CANCELLED", "WAITING_MANUAL"].includes(run.status) && events.every((e) => e.type !== "done");
  const st = data?.session?.settings || {};

  return (
    <>
      <div className="head">
        <div><h1>AI 업무 채팅</h1><p>{data?.session ? `${data.session.code} · ${data.session.title}` : "세션을 선택하세요"} · 모델 Gateway: {provider === "fixture" ? "Fixture(DEMO)" : "수동 교환"} — Claude API 미연결(5단계)</p></div>
        <div className="row">
          <label className="note" htmlFor="mode">검색</label>
          <select id="mode" className="input" value={st.search_mode || "AUTO"} onChange={(e) => patchSettings({ search_mode: e.target.value })} disabled={!sid}>
            <option value="AUTO">자동(내부+웹)</option><option value="INTERNAL_ONLY">내부 DB 전용</option>
          </select>
          <label className="row note" htmlFor="webon"><input id="webon" type="checkbox" checked={st.web_enabled ?? true} disabled={!sid || st.search_mode === "INTERNAL_ONLY"} onChange={(e) => patchSettings({ web_enabled: e.target.checked })} /> 웹 검색 사용</label>
          <label className="note" htmlFor="prov">응답</label>
          <select id="prov" className="input" value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="fixture">DEMO 모의 응답</option><option value="manual">수동 Claude 교환</option>
          </select>
          <Pill>음성 · 7단계 예정</Pill>
        </div>
      </div>
      <div className="chat">
        <aside className="sessions" aria-label="세션 목록">
          <button className="btn" style={{ justifyContent: "center" }} onClick={newSession}>＋ 새 대화</button>
          {sessions.map((s) => (
            <button key={s.session_id} className={s.session_id === sid ? "on" : ""} onClick={() => setSid(s.session_id)}>
              {s.title}<small>{s.code} · {kst(s.updated_at)}</small>
            </button>
          ))}
          {sessions.length === 0 && <div className="note">세션이 없습니다. 새 대화를 시작하세요.</div>}
        </aside>
        <section className="panel" aria-label="대화">
          {!sid ? <div className="state">새 대화를 시작하세요.</div> : (
            <>
              <div className="msgs">
                {(data?.items || []).length === 0 && <div className="state">예: “A병원 DPH20 QC가 또 이상하대.” — 검색 명령 없이 자연스럽게 말하면 병원·장비를 식별해 승인 이력을 조회합니다.</div>}
                {(data?.items || []).map((m) => <Bubble key={m.message_id + m.seq} m={m} selected={focus?.message_id === m.message_id} onSelect={() => setSelMsg(m.message_id)} onChoice={(c, label) => send(label, c)} />)}
                {busy && (
                  <div className="msg a" aria-live="polite">
                    <div className="meta"><RuleBadge /> 실행 진행 상태</div>
                    <div className="progress">
                      {events.filter((e) => e.type !== "status" || ["RETRIEVING", "MODEL", "VERIFYING"].includes(e.data.status)).map((e, i) => (
                        <div key={i}><i className={`dot ${e.data.status === "ERROR" || e.data.status === "DENIED" ? "b" : e.data.status === "EMPTY" ? "g" : ""}`} />
                          {EV_LABEL[e.type]}: {e.type === "retrieval" ? `${e.data.tool} → ${e.data.status}${e.data.total_count != null ? ` (${e.data.total_count}건)` : ""}` : e.type === "plan" ? `${e.data.customer ? e.data.customer.name : "거래처 없음"} · ${e.data.status}` : e.type === "web" ? `${e.data.is_mock ? "MOCK " : ""}${e.data.status} (${e.data.count}건)` : e.type === "cbr" ? `${e.data.status}` : e.data.status || `v${e.data.version}`}
                        </div>
                      ))}
                      {events.length === 0 && <div><i className="dot g" />대기 중…</div>}
                    </div>
                  </div>
                )}
                <div ref={endRef} />
              </div>
              {run?.status === "WAITING_MANUAL" && (
                <div className="col src" style={{ borderColor: "var(--warn)" }}>
                  <b>수동 Claude 교환 — 서버는 모델을 호출하지 않았습니다</b>
                  <div className="note">아래 요청을 복사해 <b>본인의 공식 Claude 세션</b>에서 직접 질의하고 응답을 붙여넣으세요. 합성·승인된 정보만 사용하세요. 붙여넣은 응답은 근거 대조 검증 후 표시됩니다.</div>
                  <pre className="code">{run.manual_prompt}</pre>
                  <div className="row"><button className="btn" onClick={() => navigator.clipboard.writeText(run.manual_prompt || "").then(() => toast("복사됨")).catch(() => toast("복사 실패 — 직접 선택해 복사하세요", true))}>수동 Claude 요청 복사</button></div>
                  <label className="note" htmlFor="manual">결과 가져오기</label>
                  <textarea id="manual" className="input" rows={4} value={manualText} onChange={(e) => setManualText(e.target.value)} />
                  <div className="row"><button className="btn pri" disabled={!manualText.trim()} onClick={submitManual}>결과 가져오기</button></div>
                </div>
              )}
              <form className="row" onSubmit={(e) => { e.preventDefault(); send(text); }}>
                <label htmlFor="q" className="note" style={{ flexBasis: "100%" }}>메시지 (검색 명령 없이 자연스럽게 입력 · “기억해: …” 는 개인 메모)</label>
                <textarea id="q" className="input" style={{ flex: "1 1 260px" }} rows={3} value={text} onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text); } }} disabled={!!busy} />
                <button className="btn pri" type="submit" disabled={!!busy || !text.trim()}>{busy ? "처리 중…" : "보내기"}</button>
              </form>
            </>
          )}
        </section>
        <section className="panel" aria-label="업무 기록과 근거">
          <div className="tabs" role="tablist">
            {[["wr", "업무 기록 (Staging)"], ["ev", "근거·출처"], ["cbr", "사례 분석"], ["web", "외부 자료"]].map(([k, l]) => (
              <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
            ))}
          </div>
          {!sid ? <div className="state">세션을 선택하세요.</div> : tab === "wr" ? <WorkRecordPanel sessionId={sid} version={wrVer} /> : tab === "ev" ? <EvidencePanel ev={ev} /> : tab === "cbr" ? <CbrPanel cbr={ev?.cbr} /> : <WebPanel web={ev?.web} />}
          {focus && tab !== "wr" && <div className="note">표시 중: {kst(focus.created_at)} 응답의 근거 (다른 응답을 누르면 해당 근거로 전환)</div>}
        </section>
      </div>
    </>
  );
}

function Bubble({ m, selected, onSelect, onChoice }: { m: Msg; selected: boolean; onSelect: () => void; onChoice: (c: any, label: string) => void }) {
  const b = m.content_blocks || {};
  if (m.role === "user" && b.kind === "work_record_confirmation") return <div className="msg c"><div className="meta"><Pill kind="p-info">업무 기록 확인 제출</Pill> 원본 보존용 직원 확인 메시지</div>{m.content}</div>;
  if (m.role === "user") return <div className="msg u">{m.content}</div>;
  const v = b.verification;
  return (
    <div className={`msg a`} onClick={onSelect} style={selected ? { borderColor: "var(--ink)" } : undefined}>
      <div className="meta">
        {b.provider === "fixture" ? <DemoBadge /> : b.provider === "manual" ? <Pill kind="p-warn">수동 Claude 응답 (본인 세션)</Pill> : <RuleBadge />}
        {b.search_mode?.selected && <Pill kind="p-ink">검색: {b.search_mode.selected}</Pill>}
        {b.evidence?.web?.is_mock && <MockBadge />}
        {v && <St s={v.status} />}
        {m.status === "NEEDS_INPUT" && <St s="AMBIGUOUS" />}
        <span>{kst(m.created_at)}</span>
      </div>
      <div className={b.provider === "fixture" || b.provider === "manual" ? "ai" : ""}>{m.content}</div>
      {v?.blocked_sentences?.length > 0 && <div className="note">검증 차단 {v.blocked_sentences.length}문장 — 근거 없는 수치 {v.unknown_numbers.join(", ") || "-"} / 기록 ID {v.unknown_citations.join(", ") || "-"}</div>}
      {b.options && (
        <div className="row" style={{ marginTop: 6 }}>
          {b.options.map((o: any) => <button key={o.customer_id} className="btn sm" onClick={(e) => { e.stopPropagation(); onChoice({ customer_id: o.customer_id }, `${o.label} 입니다`); }}>{o.label}</button>)}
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
