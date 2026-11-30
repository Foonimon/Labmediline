"use client";
import { DirectSourcePanel } from "@/components/DirectSourcePanel";
import { ReportPopupProvider } from "@/components/ReportPopup";
import { LayoutControls, Splitter } from "@/components/Layout";
import { MasterChangeCard } from "@/components/MasterChange";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, kst, newRequestId } from "@/lib/api";
import { EvidencePanel, WebPanel } from "@/components/Evidence";
import { CbrPanel } from "@/components/Cbr";
import { WorkRecordPanel } from "@/components/WorkRecord";
import { closeDrawer, SideSlot, useMe } from "@/components/Shell";
import { DemoBadge, errMsg, MockBadge, Pill, RuleBadge, St, useToast } from "@/components/ui";

type Msg = { message_id: string; seq: number; role: string; content: string; content_blocks: any; status: string; created_at: string; run_id?: string };
const EV_LABEL: Record<string, string> = { status: "상태", plan: "식별·계획", retrieval: "SQL 조회", web: "웹 검색", work_record: "업무 기록 갱신", cbr: "사례 분석" };

const TERMINAL = ["COMPLETED", "FAILED", "NEEDS_INPUT", "CANCELLED"];

export default function ChatPage() {
  const toast = useToast();
  const [sessions, setSessions] = useState<any[]>([]);
  const [sid, setSid] = useState<string | null>(null);
  const followRef = useRef<((runId: string, runSid: string) => void) | null>(null);
  const [data, setData] = useState<{ session: any; items: Msg[]; active_run: any } | null>(null);
  const [text, setText] = useState("");
  const [provider, setProvider] = useState("fixture");
  const [run, setRun] = useState<any>(null);
  const [events, setEvents] = useState<{ type: string; data: any }[]>([]);
  const [tab, setTab] = useState("wr");
  const [wrVer, setWrVer] = useState(0);
  const [manualText, setManualText] = useState("");
  const [selMsg, setSelMsg] = useState<string | null>(null);
  const [sheet, setSheet] = useState(false);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const sidRef = useRef<string | null>(null);      // 현재 보고 있는 세션(다른 세션으로 이동해도 실행 추적이 꼬이지 않게)
  const esRef = useRef<EventSource | null>(null);  // 현재 따라가는 실행 스트림
  const fileRef = useRef<HTMLInputElement>(null);
  const [staged, setStaged] = useState<File[]>([]);  // 붙여넣기·첨부한 파일 — 보내기 때 메시지 내용으로 유형을 자동 판별해 함께 올림
  const [liveText, setLiveText] = useState("");  // 생성 중인 답변(실시간)
  const [uploading, setUploading] = useState(false);
  const [drag, setDrag] = useState(false);
  const me = useMe();
  useEffect(() => { const ok = me?.ai_models?.filter((x) => x.available) || []; if (ok.length) setProvider((p) => (ok.some((x) => x.provider === p) ? p : ok[0].provider)); }, [me?.ai_models]); // 외부 AI 시험 계정은 기본으로 AI 응답
  const newOnce = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);
  // A33 §9: 하단 추적. 사용자가 위로 올려 읽는 중이면 자동 이동을 멈추고 '새 메시지' 버튼만 표시한다.
  const listRef = useRef<HTMLDivElement>(null);
  const followBottom = useRef(true);
  const [hasNew, setHasNew] = useState(false);
  const scrollToEnd = useCallback((force = false) => {
    if (force) followBottom.current = true;
    if (!followBottom.current) { setHasNew(true); return; }
    setHasNew(false);
    requestAnimationFrame(() => endRef.current?.scrollIntoView({ block: "end" }));
  }, []);
  const onListScroll = useCallback(() => {
    const el = listRef.current;
    if (!el) return;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    followBottom.current = atBottom;
    if (atBottom) setHasNew(false);
  }, []);

  const loadSessions = useCallback(async () => {
    const d = await api.get("/api/sessions");
    setSessions(d.items);
    return d.items as any[];
  }, []);
  const loadMessages = useCallback(async (id: string, open = false) => {
    const d = await api.get(`/api/sessions/${id}/messages`);
    if (sidRef.current !== id) return;  // 응답이 오는 사이 다른 세션으로 이동함
    setData(d);
    if (d.active_run?.status === "WAITING_MANUAL") setRun(d.active_run);
    else if (d.active_run && !TERMINAL.includes(d.active_run.status)) { setRun(d.active_run); followRef.current?.(d.active_run.run_id, id); } // 진행 중 답변 다시 이어받기
    setTimeout(() => scrollToEnd(open), 50);  // 세션 열기·전환만 강제, 답변 갱신은 읽는 위치 존중
  }, [scrollToEnd]);

  useEffect(() => {
    (async () => {
      try {
        const items = await loadSessions();
        const sp = new URLSearchParams(location.search);
        if (sp.get("new")) { if (newOnce.current) return; newOnce.current = true; const s = await api.post("/api/sessions", {}); await loadSessions(); setSid(s.session_id); return; }
        const q = sp.get("s");
        const first = q || items[0]?.session_id;
        if (first) setSid(first);
      } catch (e) { toast(errMsg(e), true); }
    })();
  }, [loadSessions, toast]);
  useEffect(() => {
    if (!sid) return;
    sidRef.current = sid;
    esRef.current?.close(); esRef.current = null;  // 이전 세션 스트림 정리(서버의 답변 생성은 계속됨)
    setLiveText("");
    history.replaceState(null, "", `/chat?s=${sid}`);
    setLoadErr(null); setData(null); setRun(null); setEvents([]); setSelMsg(null); // 이전 세션 내용이 남아 보이지 않도록 즉시 비움
    loadMessages(sid, true).catch((e) => { setLoadErr(errMsg(e)); toast(errMsg(e), true); });
  }, [sid, loadMessages, toast]);

  const newSession = useCallback(async () => {
    const s = await api.post("/api/sessions", {});
    await loadSessions();
    setSid(s.session_id);
  }, [loadSessions]);
  useEffect(() => {
    const h = () => { newSession().catch((e) => toast(errMsg(e), true)); };
    window.addEventListener("lml:new-chat", h);
    return () => window.removeEventListener("lml:new-chat", h);
  }, [newSession, toast]);

  // 답변 따라가기: 탭 전환·연결 끊김·세션 이동에도 서버 실행은 계속되며, 화면은 다시 연결해 이어받는다
  const follow = (runId: string, runSid: string) => {
    esRef.current?.close();
    if (sidRef.current !== runSid) return;
    setEvents([]); setLiveText("");  // 새 연결은 서버가 처음부터 재전송 — 이전 실행의 진행 단계를 누적하지 않음
    const es = new EventSource(`/api/v1/agent/runs/${runId}/events`);
    esRef.current = es;
    const push = (type: string) => (e: MessageEvent) => setEvents((x) => [...x, { type, data: JSON.parse(e.data) }]);
    ["status", "plan", "retrieval", "web", "work_record", "cbr"].forEach((t) => es.addEventListener(t, push(t) as EventListener));
    es.addEventListener("delta", ((e: MessageEvent) => { if (sidRef.current === runSid) { setLiveText(JSON.parse(e.data).text || ""); scrollToEnd(); } }) as EventListener);
    let ended = false;
    const finish = async () => {
      if (ended) return;
      ended = true;
      es.close();
      if (esRef.current === es) esRef.current = null;
      let r: any;
      try { r = await api.get(`/api/v1/agent/runs/${runId}`); } catch { setTimeout(() => sidRef.current === runSid && follow(runId, runSid), 3000); return; } // 오프라인 → 재시도
      if (!TERMINAL.includes(r.status) && r.status !== "WAITING_MANUAL") { setTimeout(() => sidRef.current === runSid && follow(runId, runSid), 1500); return; } // 아직 생성 중 → 재연결
      await loadSessions();
      if (sidRef.current !== runSid) return;  // 다른 세션을 보고 있으면 목록만 갱신(돌아오면 결과 표시)
      setRun(r.status === "WAITING_MANUAL" ? r : null);
      await loadMessages(runSid);
      setLiveText("");
      setWrVer((v) => v + 1);
      if (r.status === "FAILED") toast(`실행 실패: ${r.error_code || ""}`, true);
    };
    es.addEventListener("done", finish as EventListener);
    es.onerror = () => { es.close(); setTimeout(finish, 1200); };
  };
  followRef.current = follow;
  useEffect(() => {  // 다른 탭에서 돌아오거나 인터넷이 다시 연결되면 현재 세션을 새로 고쳐 진행 중 답변을 이어받는다
    const refresh = () => { if (document.visibilityState === "visible" && sidRef.current) loadMessages(sidRef.current).catch(() => {}); };
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("online", refresh);
    return () => { document.removeEventListener("visibilitychange", refresh); window.removeEventListener("online", refresh); };
  }, [loadMessages]);

  // 첨부(📎·붙여넣기·끌어놓기) → 바로 업로드 → OCR·추출 → 검수 대기
  const uploadFiles = async (files: File[], hint = "") => {
    if (!sid || !files.length) return;
    const fd = new FormData();
    files.slice(0, 10).forEach((f, i) => fd.append("files", f, f.name && f.name !== "image.png" ? f.name : `clipboard-${Date.now()}-${i}.png`));
    fd.append("data_type", "AUTO");
    fd.append("hint", hint);
    setUploading(true);
    try {
      const r = await api.form(`/api/sessions/${sid}/attachments`, fd);
      const bad = r.items.filter((x: any) => x.outcome === "REJECTED");
      if (bad.length) toast(`${bad.length}개 파일 거부: ${bad.map((x: any) => `${x.filename}(${x.detail})`).join(", ")}`, true);
      await loadMessages(sid);
    } catch (e) { toast(errMsg(e), true); } finally { setUploading(false); }
  };
  const stage = (files: File[]) => setStaged((s) => [...s, ...files.map((f, i) => (f.name && f.name !== "image.png" ? f : new File([f], `clipboard-${Date.now()}-${i}.png`, { type: f.type || "image/png" })))].slice(0, 10));
  const onPaste = (e: React.ClipboardEvent) => {
    const files = Array.from(e.clipboardData?.files || []);
    if (files.length) { e.preventDefault(); stage(files); }
  };

  // 대화 삭제(Owner 요청): 목록·조회에서 제거. 이미 등록된 업무 자료의 원본 출처는 서버가 감사용으로 보존한다.
  const deleteSession = async (id: string, title: string) => {
    if (!window.confirm(`'${title}' 대화를 삭제할까요?\n목록에서 사라지고 다시 열 수 없습니다. 이 대화로 이미 등록한 업무 기록·자료는 그대로 유지됩니다.`)) return;
    try {
      await api.del(`/api/sessions/${id}`);
      const items = await loadSessions();
      if (id === sid) { esRef.current?.close(); const next = items[0]?.session_id || null; if (next) setSid(next); else newSession(); }
      toast("대화를 삭제했습니다.");
    } catch (e) { toast(errMsg(e), true); }
  };
  const send = async (msg: string, choice?: any) => {
    if (!sid) return;
    if (staged.length) {  // 첨부 먼저 올리고(메시지로 유형 판별) 이어서 메시지 실행 → AI 가 첨부 처리 결과를 근거로 답함
      const files = staged;
      setStaged([]);
      await uploadFiles(files, msg);
      if (!msg.trim()) msg = "첨부한 파일 확인해줘";  // 사진만 보내도 AI 가 대화 맥락으로 첨부를 읽고 이어서 처리
    }
    if (!msg.trim()) return;
    // 전송 즉시 사용자 메시지를 표시하고 최신 위치로 이동(서버 응답을 기다리지 않음)
    const pendingId = "pending-" + newRequestId();
    setData((d) => d && { ...d, items: [...d.items, { message_id: pendingId, seq: 1e9, role: "user", content: msg, content_blocks: null, status: "SENDING", created_at: new Date().toISOString() }] });
    setText("");
    if (taRef.current) taRef.current.style.height = "auto";
    scrollToEnd(true);
    try {
      const r = await api.post("/api/v1/agent/runs", { session_id: sid, text: msg, request_id: newRequestId(), choice, provider });
      setData((d) => d && { ...d, items: d.items.map((m) => m.message_id === pendingId ? { ...m, status: "COMPLETE" } : m) });
      setRun(r);
      follow(r.run_id, sid);
    } catch (e) {
      // 전송 실패: 말풍선에 실패 표시, 입력창에 원문 복원(재시도 가능)
      setData((d) => d && { ...d, items: d.items.map((m) => m.message_id === pendingId ? { ...m, status: "SEND_FAILED" } : m) });
      setText(msg);
      toast(errMsg(e), true);
    }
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
  // 새 메시지·도구 진행·첨부 처리 상태가 바뀔 때 하단 추적(읽는 중이면 버튼만)
  const itemCount = data?.items.length || 0;
  useEffect(() => { if (itemCount) scrollToEnd(); }, [itemCount, events.length, busy, scrollToEnd]);
  const st = data?.session?.settings || {};

  const openTab = (k: string) => { setTab(k); setSheet(true); };
  useEffect(() => {  // 모바일 좌측 상단 '업무 기록 펼치기' 버튼(Owner 결정 2026-11-27)
    const h = () => setSheet((v) => { if (!v) setTab("wr"); return !v; });
    window.addEventListener("lml:toggle-panel", h);
    return () => window.removeEventListener("lml:toggle-panel", h);
  }, []);
  useEffect(() => { if (wrVer > 0 && !sheet) window.dispatchEvent(new Event("lml:wr-updated")); }, [wrVer]); // eslint-disable-line react-hooks/exhaustive-deps
  const SUGG = [
    "7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?",
    "A병원 DPH20-1001 QC가 또 이상하대. 시약 교체했고 정상이라고 연락 받았어.",
    "가람내과의원 최근 서비스 이력 알려줘",
    "기억해: 다온의원은 오전 방문 선호",
  ];

  return (
    <ReportPopupProvider>
      <SideSlot>
        <div className="sessions" aria-label="세션 목록">
          <button className="newbtn" onClick={() => { newSession(); closeDrawer(); }}>＋ 새 대화</button>
          <div className="lbl">최근 대화</div>
          {sessions.map((s) => (
            <div key={s.session_id} className="sess-row">
              <button className={s.session_id === sid ? "on" : ""} onClick={() => { setSid(s.session_id); closeDrawer(); }}>
                <span>{s.title}</span><small>{s.code} · {kst(s.updated_at)}</small>
              </button>
              <button className="sess-del" aria-label={`대화 삭제: ${s.title}`} title="대화 삭제" onClick={() => deleteSession(s.session_id, s.title)}>×</button>
            </div>
          ))}
          {sessions.length === 0 && <div className="note" style={{ padding: "4px 10px" }}>세션이 없습니다.</div>}
        </div>
      </SideSlot>
      <div className="chat">
        <Splitter k="rpanel-w" axis="x" invert label="우측 패널 너비 조절" />
        <section className="convo" aria-label="대화">
          <div className="convo-head">
            <h1 className="t">{data?.session ? data.session.title : "AI 업무 채팅"}</h1>
            {data?.session && <span className="tag">{data.session.code}</span>}
            <LayoutControls />
            <Pill kind="p-info">{provider === "claude" ? "Claude" : "Gemini"}</Pill>
          </div>
          {!sid ? <div className="msgs"><div className="state">새 대화를 시작하세요.</div></div> : (
            <div className="msgs" ref={listRef} onScroll={onListScroll}>
              {loadErr && <div className="state err" role="alert">이 대화를 열 수 없습니다 — {loadErr}</div>}
              {!data && !loadErr && <div className="state">대화를 불러오는 중…</div>}
              {data && data.items.length === 0 && (
                <div className="hello">
                  <h2><span className="mark" aria-hidden="true" />{me.name}님, 무엇을 도와드릴까요?</h2>
                  <p className="note" style={{ margin: 0 }}>검색 명령 없이 자연스럽게 말하면 병원·장비를 식별해 승인 이력을 조회합니다. 대화 내용은 업무 기록(Staging)으로 정리됩니다.</p>
                  <div className="sugg">{SUGG.map((t) => <button key={t} onClick={() => { setText(t); taRef.current?.focus(); }}>{t}</button>)}</div>
                </div>
              )}
              {(data?.items || []).map((m) => <Bubble key={m.message_id + m.seq} m={m} selected={focus?.message_id === m.message_id}
                onSelect={() => setSelMsg(m.message_id)} onOpen={(k) => { setSelMsg(m.message_id); openTab(k); }} onChoice={(c, label) => send(label, c)} />)}
              {busy && (
                <div className="msg a" aria-live="polite">
                  <div className="meta">{liveText ? <Pill kind="p-info">AI 답변 작성 중</Pill> : <Pill kind="p-info">응답 준비 중</Pill>}</div>
                  {liveText ? <div className="ai" style={{ whiteSpace: "pre-wrap" }}>{liveText}<span className="thinking" aria-hidden="true"><i /><i /><i /></span></div> : (
                  <div className="progress">
                    {events.filter((e) => e.type !== "status" || ["RETRIEVING", "MODEL", "VERIFYING"].includes(e.data.status)).map((e, i) => (
                      <div key={i}><i className={`dot ${e.data.status === "ERROR" || e.data.status === "DENIED" ? "b" : e.data.status === "EMPTY" ? "g" : ""}`} />
                        {EV_LABEL[e.type]}: {e.type === "retrieval" ? `${e.data.tool} → ${e.data.status}${e.data.total_count != null ? ` (${e.data.total_count}건)` : ""}` : e.type === "plan" ? `${e.data.customer ? e.data.customer.name : "거래처 없음"} · ${e.data.status}` : e.type === "web" ? `${e.data.is_mock ? "MOCK " : ""}${e.data.status} (${e.data.count}건)` : e.type === "cbr" ? `${e.data.status}` : e.data.status || `v${e.data.version}`}
                      </div>
                    ))}
                    <div><span className="thinking" aria-hidden="true"><i /><i /><i /></span>{events.length === 0 ? "대기 중…" : "처리 중…"}</div>
                  </div>)}
                </div>
              )}
              <div ref={endRef} />
              {hasNew && <button className="jump-new" onClick={() => scrollToEnd(true)} aria-label="최신 메시지로 이동">↓ 새 메시지</button>}
            </div>
          )}
          {sid && (
            <div className="composer-wrap">
              <Splitter k="composer-h" axis="y" invert label="메시지 입력 영역 높이 조절" />
              {run?.status === "WAITING_MANUAL" && (
                <div className="manual">
                  <b>수동 Claude 교환 — 서버는 모델을 호출하지 않았습니다</b>
                  <div className="note">아래 요청을 복사해 <b>본인의 공식 Claude 세션</b>에서 직접 질의하고 응답을 붙여넣으세요. 합성·승인된 정보만 사용하세요. 붙여넣은 응답은 근거 대조 검증 후 표시됩니다.</div>
                  <pre className="code">{run.manual_prompt}</pre>
                  <div className="row"><button className="btn sm" onClick={() => navigator.clipboard.writeText(run.manual_prompt || "").then(() => toast("복사됨")).catch(() => toast("복사 실패 — 직접 선택해 복사하세요", true))}>수동 Claude 요청 복사</button></div>
                  <label className="note" htmlFor="manual">결과 가져오기</label>
                  <textarea id="manual" className="input" rows={4} value={manualText} onChange={(e) => setManualText(e.target.value)} />
                  <div className="row"><button className="btn pri sm" disabled={!manualText.trim()} onClick={submitManual}>결과 가져오기</button></div>
                </div>
              )}
              <div className="sheetbar" role="group" aria-label="패널 열기">
                {TABS.map(([k, l]) => <button key={k} className="chip" onClick={() => openTab(k)}>{l}</button>)}
              </div>
              <form className={`composer${drag ? " drop" : ""}`} onSubmit={(e) => { e.preventDefault(); send(text); }}
                onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
                onDrop={(e) => { e.preventDefault(); setDrag(false); stage(Array.from(e.dataTransfer.files || [])); }}>
                {(drag || uploading) && <div className="note">{uploading ? "첨부 올리는 중…" : "여기에 놓으세요(사진·PDF·Excel)"}</div>}
                {staged.length > 0 && <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
                  {staged.map((f, i) => <span key={i} className="chip">📎 {f.name} <button type="button" className="btn sm ghost" aria-label="첨부 빼기" onClick={() => setStaged((s) => s.filter((_, j) => j !== i))}>×</button></span>)}
                  <span className="note">무엇인지 한 줄 적고 보내면(예: “○○병원 CAL 결과야”) 유형을 알아서 판별해 OCR·DB 등록 절차로 넘깁니다</span></div>}
                <label htmlFor="q" className="sr-only">메시지 (검색 명령 없이 자연스럽게 입력 · “기억해: ○○병원은 …” 은 병원 특이사항(공용))</label>
                <textarea id="q" ref={taRef} rows={1} data-size="composer-h" onPaste={onPaste} placeholder="메시지 입력 · “기억해: ○○병원은 …” 은 병원 특이사항(공용)" value={text}
                  onChange={(e) => { setText(e.target.value); const t = e.target; t.style.height = "auto"; t.style.height = t.scrollHeight + "px"; }}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && !matchMedia("(pointer:coarse)").matches) { e.preventDefault(); send(text); } }} disabled={!!busy} />
                <div className="bar">
                  <input ref={fileRef} type="file" multiple hidden accept="image/*,.pdf,.xlsx,.xls" onChange={(e) => { stage(Array.from(e.target.files || [])); e.target.value = ""; }} />
                  <button type="button" className="icon-btn" aria-label="파일·사진 첨부" title="파일·사진 첨부 (붙여넣기·끌어놓기도 가능)" disabled={uploading || !sid} onClick={() => fileRef.current?.click()}>📎</button>
                  <select aria-label="검색 범위" value={st.search_mode || "AUTO"} onChange={(e) => patchSettings({ search_mode: e.target.value })}>
                    <option value="AUTO">자동(내부+웹)</option><option value="INTERNAL_ONLY">내부 DB 전용</option>
                  </select>
                  <label className="tg" htmlFor="webon"><input id="webon" type="checkbox" checked={st.web_enabled ?? true} disabled={st.search_mode === "INTERNAL_ONLY"} onChange={(e) => patchSettings({ web_enabled: e.target.checked })} />웹 검색</label>
                  <select aria-label="응답 방식" value={provider} onChange={(e) => setProvider(e.target.value)}>
                    {/* Owner 2026-12-01: 전 직원 AI 대화 — Gemini·Claude 구분 선택(규칙 엔진·DEMO 없음). 미연결 모델은 사유와 함께 비활성 */}
                    {(me?.ai_models || []).map((x) => <option key={x.provider} value={x.provider} disabled={!x.available}>{x.family} · {x.model}{x.available ? "" : ` (미연결: ${x.reason})`}</option>)}
                  </select>
                  <button className="send" type="submit" aria-label={busy ? "처리 중" : "보내기"} disabled={!!busy || (!text.trim() && !staged.length)}>
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
                  </button>
                </div>
              </form>
              <div className="foot-note">DEMO 응답은 실제 AI가 아닙니다<span className="opt"> · 수치·기록 ID는 SQL 근거와 대조 검증됩니다 · 음성 입력은 7단계 예정</span></div>
            </div>
          )}
        </section>
        {sheet && <div className="sheet-scrim" onClick={() => setSheet(false)} aria-hidden="true" />}
        <section className={`sidepanel${sheet ? " open" : ""}`} aria-label="업무 기록과 근거" data-size="rpanel-w">
          <div className="grabber" aria-hidden="true" />
          <div className="sp-head">
            <div className="tabs" role="tablist">
              {TABS.map(([k, l]) => (
                <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
              ))}
            </div>
            <button className="icon-btn sheet-close" aria-label="패널 닫기" onClick={() => setSheet(false)}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
            </button>
          </div>
          {!sid ? <div className="state">세션을 선택하세요.</div> : tab === "wr" ? <WorkRecordPanel sessionId={sid} version={wrVer} /> : tab === "ev" ? <EvidencePanel ev={ev} /> : tab === "cbr" ? <CbrPanel cbr={ev?.cbr} /> : <WebPanel web={ev?.web} />}
          {focus && tab !== "wr" && <div className="note">표시 중: {kst(focus.created_at)} 응답의 근거 (다른 응답을 누르면 해당 근거로 전환)</div>}
        </section>
      </div>
    </ReportPopupProvider>
  );
}

const TABS: [string, string][] = [["wr", "업무 기록 (Staging)"], ["ev", "근거·출처"], ["cbr", "사례 분석"], ["web", "외부 자료"]];

function Bubble({ m, selected, onSelect, onOpen, onChoice }: { m: Msg; selected: boolean; onSelect: () => void; onOpen: (k: string) => void; onChoice: (c: any, label: string) => void }) {
  const b = m.content_blocks || {};
  if (m.role === "user" && b.kind === "work_record_confirmation") return <div className="msg c"><div className="meta"><Pill kind="p-info">업무 기록 확인 제출</Pill> 원본 보존용 직원 확인 메시지</div>{m.content}</div>;
  if (b.kind === "attachment") return <AttachmentCard m={m} />;
  if (m.role === "user") return <div className="msg u">{m.content}
    {m.status === "SENDING" && <div className="send-state" aria-live="polite">전송 중…</div>}
    {m.status === "SEND_FAILED" && <div className="send-state err" role="alert">전송 실패 — 입력창의 문장을 다시 보내세요</div>}</div>;
  const v = b.verification;
  // Owner 2026-12-01: AI 직접 대화는 모델·DB 조회만 표시(제한 모드·AI-first·검색 경로·검증 표기 없음)
  const direct = b.execution_route === "DIRECT_AGENT" || b.execution_route === "DIRECT_AGENT_FAILED";
  if (direct) return (
    <div className={`msg a${selected ? " sel" : ""}`} onClick={onSelect}>
      <div className="meta">
        <Pill kind="p-info">AI · {b.model_id || b.provider}</Pill>
        {b.execution_route === "DIRECT_AGENT" && <Pill kind="p-info" title="AI가 필요한 회사 DB만 도구로 직접 조회(권한은 서버가 확인)">회사 DB 조회 {b.evidence?.direct_tools?.length || 0}회{b.web_available ? " · 웹 검색 가능" : ""}</Pill>}
        {b.execution_route === "DIRECT_AGENT_FAILED" && <Pill kind="p-bad">AI 응답 실패</Pill>}
        <span>{kst(m.created_at)}</span>
      </div>
      <div>{m.content}</div>
      {b.calendar_changes?.length > 0 && <div className="note">캘린더 실제 반영 {b.calendar_changes.length}건</div>}
      {b.calendar_changes?.map((change: {change_id: string}) => <ScheduleUndo key={change.change_id} changeId={change.change_id} />)}
      {b.calendar_proposal && <div className="acts">
        <button className="btn sm pri" onClick={e => { e.stopPropagation(); onChoice({schedule_confirm_id:b.calendar_proposal.proposal_id}, "일정 제안 확정"); }}>이 일정 변경 확정</button>
        <span className="note">완료·휴가 일정 변경이라 아직 반영되지 않았습니다.</span></div>}
      {Array.isArray(b.master_change_ids) && b.master_change_ids.map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {b.kind === "master_change" && (b.request_ids || (b.request_id ? [b.request_id] : [])).map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {Array.isArray(b.registration_proposals) && [...new Set(b.registration_proposals.map((x: any) => x.document_id || ""))].map((doc: any) =>
        <DirectSourcePanel key={doc || "session"} sessionId={new URLSearchParams(location.search).get("s") || ""} documentId={doc || undefined} />)}
      {b.evidence?.direct_tools?.length > 0 && <div className="row" style={{ marginTop: 6 }}>
        <button className="chip" onClick={(e) => { e.stopPropagation(); onOpen("ev"); }}>근거·출처 보기</button></div>}
    </div>
  );
  return (
    <div className={`msg a${selected ? " sel" : ""}`} onClick={onSelect}>
      <div className="meta">
        {b.planner_transport === "MOCK_HTTP" ? <Pill kind="p-warn">Gemini 모의 HTTP · 실제 AI 아님</Pill> : b.planner_transport === "BLOCKED" ? <Pill kind="p-warn">Gemini 요청 차단 · 외부 미호출</Pill> : b.planner_transport === "LIVE_FREE_TRIAL" ? <Pill kind="p-warn">Gemini 무료 시험 · {b.model_id}</Pill> : b.provider === "fixture" ? <DemoBadge /> : b.provider === "manual" ? <Pill kind="p-warn">수동 Claude 응답 (본인 세션)</Pill> : b.provider?.startsWith("test_") ? <Pill kind="p-warn" title={b.execution_route === "DIRECT_AGENT" ? "임시 시험용 외부 AI — 테스트 계정 전용, 답변 검증기 없음(권한은 도구 실행 시 서버 강제)" : "임시 시험용 외부 AI — 테스트 계정 전용, 근거 검증 적용"}>외부 AI 시험 · {b.model_id}</Pill> : <RuleBadge />}
        {b.execution_route === "DIRECT_AGENT" && <Pill kind="p-info" title="AI가 대화·일반 지식으로 답하고 필요한 회사 DB만 도구로 직접 조회">AI 직접 응답 · 회사 DB 조회 {b.evidence?.direct_tools?.length || 0}회{b.web_available ? " · 웹 검색 가능" : ""}{b.agent_usage?.latency_ms ? ` · ${(b.agent_usage.latency_ms / 1000).toFixed(1)}초` : ""}</Pill>}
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
      <div className={b.provider === "fixture" || b.provider === "manual" || b.provider?.startsWith("test_") ? "ai" : ""}>{m.content}</div>
      {b.kind === "master_change" && (b.request_ids || (b.request_id ? [b.request_id] : [])).map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {/* AI 업무 실행이 만든 정정 요청 초안 — 직원이 확인·제출(관리자 승인 후 반영) */}
      {Array.isArray(b.master_change_ids) && b.master_change_ids.map((id: string) => <MasterChangeCard key={id} id={id} />)}
      {/* AI 가 확인한 QC·Cal·서비스리포트 등록 후보 — 'DB 직접 등록' 버튼으로 직원이 확정 */}
      {Array.isArray(b.registration_proposals) && [...new Set(b.registration_proposals.map((x: any) => x.document_id || ""))].map((doc: any) =>
        <DirectSourcePanel key={doc || "session"} sessionId={new URLSearchParams(location.search).get("s") || ""} documentId={doc || undefined} />)}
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


function AttachmentCard({ m }: { m: Msg }) {
  const b = m.content_blocks || {};
  const me = useMe();
  const [st, setSt] = useState<any>(null);
  useEffect(() => {
    let alive = true;
    let timer: any;
    const sidm = new URLSearchParams(location.search).get("s");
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
  }, [b.document_id]);
  const c = st?.candidates || {};
  const preview = `/api/sessions/${new URLSearchParams(location.search).get("s")}/attachments/${b.document_id}/preview`;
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
        <DirectSourcePanel sessionId={new URLSearchParams(location.search).get("s")||""} documentId={b.document_id}
          onRegistered={()=>api.get("/api/sessions/"+new URLSearchParams(location.search).get("s")+"/attachments/"+b.document_id).then(setSt).catch(()=>{})}/>}
      {st && !["QUEUED", "PROCESSING"].includes(st.status) && !c.APPROVED && !c.REGISTERED && (
        <div className="row" style={{ gap: 4 }}><span className="note">유형이 틀렸으면:</span>
          {[["SERVICE_REPORT", "서비스리포트"], ["QC_CAL", "QC·Cal"], ["CONSULTATION", "상담"], ["MANUAL", "매뉴얼"]].filter(([k]) => k !== st.data_type).map(([k, l]) => (
            <button key={k} className="btn sm" onClick={async () => { try { setSt(await api.post(`/api/sessions/${new URLSearchParams(location.search).get("s")}/attachments/${b.document_id}/retype`, { data_type: k })); } catch (e: any) { alert(e?.message || e); } }}>{l}(으)로 다시</button>))}
        </div>)}
    </div>
  );
}


function ScheduleUndo({changeId}: {changeId: string}) {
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
