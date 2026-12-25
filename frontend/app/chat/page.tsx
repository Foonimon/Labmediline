"use client";
import { Markdown } from "@/components/Markdown";
import { QuestionsCard } from "@/components/QuestionsCard";
import { ReportPopupProvider } from "@/components/ReportPopup";
import { LayoutControls, Splitter } from "@/components/Layout";
import { Bubble, useHermesWait, type Msg } from "@/components/ChatBubble";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, kst, newRequestId } from "@/lib/api";
import { EvidencePanel, WebPanel } from "@/components/Evidence";
import { CbrPanel } from "@/components/Cbr";
import { WorkRecordPanel } from "@/components/WorkRecord";
import { closeDrawer, SideSlot, useMe } from "@/components/Shell";
import { errMsg, Pill, useToast } from "@/components/ui";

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
  const [ended, setEnded] = useState<{ status: string; text: string } | null>(null);   // 지시서 §17.3 중단·실패 후 재시도·이어쓰기
  const lastSent = useRef("");
  const [events, setEvents] = useState<{ type: string; data: any }[]>([]);
  const [tab, setTab] = useState("wr");
  const [wrVer, setWrVer] = useState(0);
  const [selMsg, setSelMsg] = useState<string | null>(null);
  const [chips, setChips] = useState<Record<string, string[]>>({});  // Google 검색 제안: 응답 시점에만 받아 화면 메모리에만 둠(저장 안 함)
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
        if (sp.get("new")) { if (newOnce.current) return; newOnce.current = true; setText(sp.get("q") || ""); const s = await api.post("/api/sessions", {}); await loadSessions(); setSid(s.session_id); return; }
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
      if (r.assistant_message_id && r.search_suggestions?.length) setChips((c) => ({ ...c, [r.assistant_message_id]: r.search_suggestions }));
      setRun(r.status === "WAITING_MANUAL" ? r : null);
      setEnded(r.status === "FAILED" || r.status === "CANCELLED" ? { status: r.status, text: lastSent.current } : null);
      await loadMessages(runSid);
      setLiveText("");
      setWrVer((v) => v + 1);
      if (r.status === "FAILED") toast(`실행 실패: ${r.error_code || ""}`, true);
    };
    es.addEventListener("done", finish as EventListener);
    es.onerror = () => { es.close(); setTimeout(finish, 1200); };
  };
  followRef.current = follow;
  const hermesWaiting = useHermesWait(data?.items, () => sidRef.current && loadMessages(sidRef.current).catch(() => {}));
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
      lastSent.current = msg;
      setEnded(null);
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



  const patchSettings = async (p: any) => {
    if (!sid) return;
    try {
      const s = await api.patch(`/api/sessions/${sid}`, p);
      setData((d) => d && { ...d, session: s });
    } catch (e) { toast(errMsg(e), true); }
  };

  const assistantMsgs = useMemo(() => (data?.items || []).filter((m) => m.role === "assistant" && m.content_blocks?.evidence), [data]);
  const focus = useMemo(() => assistantMsgs.find((m) => m.message_id === selMsg) || assistantMsgs[assistantMsgs.length - 1], [assistantMsgs, selMsg]);
  const ev0 = focus?.content_blocks?.evidence;
  const ev = ev0?.web ? { ...ev0, web: { ...ev0.web, search_suggestions: chips[focus.message_id] } } : ev0;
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
          <QuestionsCard />
          {!sid ? <div className="msgs"><div className="state">새 대화를 시작하세요.</div></div> : (
            <div className="msgs" ref={listRef} onScroll={onListScroll}>
              {loadErr && <div className="state err" role="alert">이 대화를 열 수 없습니다 — {loadErr}</div>}
              {(() => { const sm = sessions.find((x) => x.session_id === sid)?.context?.summary; return sm?.text ? (
                <details className="ctx-summary">
                  <summary>🗜 이전 대화 요약 — 앞선 대화 {sm.covered}건을 압축했습니다(원문은 그대로 보관, 아래 목록에서 볼 수 있음)</summary>
                  <div className="note" style={{ whiteSpace: "pre-wrap" }}>{sm.text}</div>
                  <div className="note">{sm.method === "MODEL" ? "AI 요약" : "핵심 발췌 요약"} · {String(sm.updated_at || "").slice(0, 16).replace("T", " ")}
                    {sm.refs && <> · 원문 메시지 #{sm.refs.from_seq}~#{sm.refs.upto_seq} · 거래처 {sm.refs.customers?.length || 0}곳 · 리포트 {sm.refs.reports?.length || 0}건 · 공용 지식 {Object.keys(sm.refs.knowledge || {}).length}건{sm.refs.web ? " · 웹 근거 포함(같은 AI 제공자만)" : ""}</>}
                    {sm.invalidated?.length > 0 && <> · 최신 정보·권한 변경으로 다시 만든 요약({({ SCOPE_CHANGED: "권한 변경", KNOWLEDGE_CHANGED: "공용 지식 수정", REPORT_REVISED: "리포트 수정", WEB_NOT_ALLOWED_FOR_PROVIDER: "웹 근거 제외", NO_REFS: "근거 연결" } as Record<string, string>)[sm.invalidated[sm.invalidated.length - 1].reason] || sm.invalidated[sm.invalidated.length - 1].reason})</>}</div>
                </details>) : null; })()}
              {!data && !loadErr && <div className="state">대화를 불러오는 중…</div>}
              {data && data.items.length === 0 && (
                <div className="hello">
                  <h2><span className="mark" aria-hidden="true" />{me.name}님, 무엇을 도와드릴까요?</h2>
                  <p className="note" style={{ margin: 0 }}>검색 명령 없이 자연스럽게 말하면 병원·장비를 식별해 승인 이력을 조회합니다. 대화 내용은 업무 기록(Staging)으로 정리됩니다.</p>
                  <p className="note" style={{ margin: 0 }}>더 나은 답을 위해 Hermes 가 이름·연락처를 가린 업무 대화를 검토합니다. 다른 직원에게는 보이지 않습니다. 답이 틀리면 그대로 말하거나 답변 아래 '문제 알리기'를 눌러 주세요.</p>
                  <div className="sugg">{SUGG.map((t) => <button key={t} onClick={() => { setText(t); taRef.current?.focus(); }}>{t}</button>)}</div>
                </div>
              )}
              {(data?.items || []).map((m) => <Bubble key={m.message_id + m.seq} m={m} selected={focus?.message_id === m.message_id}
                onSelect={() => setSelMsg(m.message_id)} onOpen={(k) => { setSelMsg(m.message_id); openTab(k); }} onChoice={(c, label) => send(label, c)} />)}
              {hermesWaiting && !busy && <div className="note" role="status">Hermes 가 요청한 자료를 만들고 있습니다 — 완성되면 여기에 자동으로 표시됩니다.</div>}
              {busy && (
                <div className="msg a" aria-live="polite">
                  <div className="meta">{liveText ? <Pill kind="p-info">AI 답변 작성 중</Pill> : <Pill kind="p-info">응답 준비 중</Pill>}
                    {run?.run_id && <button type="button" className="btn sm" onClick={async () => {
                      try { await api.post(`/api/v1/agent/runs/${run.run_id}/cancel`, {}); toast("생성을 중단했습니다(이미 실행된 등록·변경은 그대로 — 다시 실행되지 않음)"); }
                      catch (e) { toast(errMsg(e), true); }
                    }}>■ 생성 중단</button>}</div>
                  {liveText ? <div className="ai"><Markdown text={liveText} idPrefix="live" /><span className="thinking" aria-hidden="true"><i /><i /><i /></span></div> : (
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
              {!busy && ended && <div className="row" style={{ gap: 6, margin: "6px 0" }} role="group" aria-label="이어서 하기">
                <span className="note">{ended.status === "CANCELLED" ? "생성을 중단한 답변입니다(부분 답변)." : "답변 생성에 실패했습니다."}</span>
                {ended.text && <button type="button" className="btn sm" onClick={() => send(ended.text)}>↻ 다시 시도</button>}
                {ended.status === "CANCELLED" && <button type="button" className="btn sm" onClick={() => send("방금 중단된 답변을 이어서 계속 써줘")}>이어서 쓰기</button>}
              </div>}
              <div ref={endRef} />
              {hasNew && <button className="jump-new" onClick={() => scrollToEnd(true)} aria-label="최신 메시지로 이동">↓ 새 메시지</button>}
            </div>
          )}
          {sid && (
            <div className="composer-wrap">
              <Splitter k="composer-h" axis="y" invert label="메시지 입력 영역 높이 조절" />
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
                  <select aria-label="답변 모드" title="답변 형식만 바뀝니다 — 회사 DB 조회·사실 대조는 모드와 관계없이 같습니다" value={st.answer_mode || "AUTO"} onChange={(e) => patchSettings({ answer_mode: e.target.value })}>
                    <option value="AUTO">답변: 자동</option><option value="QUICK">빠른 답변</option><option value="DETAILED">상세 답변</option><option value="REPORT">보고서</option>
                  </select>
                  <select aria-label="응답 방식" value={provider} onChange={(e) => setProvider(e.target.value)}>
                    {/* Owner 2026-12-01: 전 직원 AI 대화 — Gemini·Claude 구분 선택(규칙 엔진·DEMO 없음). 미연결 모델은 사유와 함께 비활성 */}
                    {(me?.ai_models || []).map((x) => <option key={x.provider} value={x.provider} disabled={!x.available}>{x.family} · {x.model}{x.available ? "" : ` (미연결: ${x.reason})`}</option>)}
                  </select>
                  <button className="send" type="submit" aria-label={busy ? "처리 중" : "보내기"} disabled={!!busy || (!text.trim() && !staged.length)}>
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
                  </button>
                </div>
              </form>
              <div className="foot-note">AI 답변은 틀릴 수 있습니다<span className="opt"> · 등록·변경은 “실제 반영” 표시가 있을 때만 완료입니다</span></div>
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
