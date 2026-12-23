"use client";
import { Markdown } from "@/components/Markdown";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useApi, useToast } from "@/components/ui";
import { HermesLearning } from "@/components/HermesLearning";

/** Hermes 중앙 AI(Owner 전용). Owner 2026-12-09 화면 구성: 왼쪽 대화(일반 AI 채팅처럼) · 오른쪽 처리 목록 · 아래 서버 처리 흐름 원형 그래프.
 *  Owner 가 대화창에서 요청한 일은 Hermes 가 바로 실행(owner_action, 지시 처리 중에만) — 스스로는 실행하지 않고 제안만. */
export default function HermesConsole() {
  const toast = useToast();
  const st = useApi<any>("/api/admin/hermes/status");
  const tasks = useApi<any>("/api/admin/hermes/tasks");
  const ov = useApi<any>("/api/admin/hermes/overview");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  type Att = { type: string; url: string; doc?: string; page?: number; candidate_id?: string | null; caption?: string };
  const [msgs, setMsgs] = useState<{ role: "user" | "assistant"; content: string; meta?: string; images?: string[]; atts?: Att[] }[]>([]);
  const [pics, setPics] = useState<string[]>([]);   // 보낼 사진(Owner 2026-12-14)
  const [upl, setUpl] = useState(false);
  const [big, setBig] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const addPics = async (files: FileList | File[] | null) => {
    if (!files || upl) return;
    if (files.length > 4 - pics.length) toast("사진은 한 번에 최대 4장입니다");
    setUpl(true);
    try {
      for (const f of Array.from(files).slice(0, 4 - pics.length)) {
        const fd = new FormData(); fd.append("file", f);
        const r = await api.form<{ image_id: string }>("/api/admin/hermes/upload", fd);
        setPics((p) => [...p, r.image_id].slice(0, 4));
      }
    } catch (e) { toast(errMsg(e)); } finally { setUpl(false); if (fileRef.current) fileRef.current.value = ""; }
  };
  const onPaste = (e: React.ClipboardEvent) => {   // 캡처한 화면을 Ctrl+V 로 첨부(Owner 2026-12-23). 엑셀 칸처럼 글자가 함께 복사된 것은 글자로 붙인다
    const shots = Array.from(e.clipboardData?.files || []).filter((f) => f.type.startsWith("image/"));
    if (!shots.length || e.clipboardData.getData("text/plain").trim()) return;
    e.preventDefault(); addPics(shots);
  };
  const end = useRef<HTMLDivElement>(null);
  const CUT = "lml-hermes-cut";   // '새 대화' 기준 시각(이 브라우저 표시용, 서버 기록은 유지)
  const [items, setItems] = useState<any[]>([]);
  const toMsgs = (xs: any[]) => xs.filter((x: any) => (x.question || "").trim()).flatMap((x: any) => [{ role: "user" as const, content: x.question || "", images: x.images || [] },
    ...(x.status === "SUCCEEDED" && !x.answer && !x.error ? [{ role: "assistant" as const, content: "(빈 응답 — 다시 물어봐 주세요)", atts: x.attachments || [] }]
      : x.answer ? [{ role: "assistant" as const, content: x.answer, atts: x.attachments || [], meta: `${x.masked ? `가린 항목 ${x.masked}개 · ` : ""}토큰 ${x.usage?.total_tokens ?? "?"}` }]
      : x.error ? [{ role: "assistant" as const, content: "⚠ " + x.error }]
      : ["QUEUED", "RUNNING"].includes(x.status) ? ((x.attachments || []).length ? [{ role: "assistant" as const, content: "같이 확인해 주세요 — 원본 사진을 띄웠습니다(답변 작성 중).", atts: x.attachments }] : [])
      : [{ role: "assistant" as const, content: `⚠ 처리 실패(${x.status}) — 다시 보내 주세요` }])]);
  const refreshSide = () => { st.reload(); tasks.reload(); ov.reload(); };
  const load = async () => {
    try {
      const r = await api.get("/api/admin/hermes/conversation?limit=40");
      let cut = ""; try { cut = localStorage.getItem(CUT) || ""; } catch { /* 저장소 없음 */ }
      const xs = r.items.filter((x: any) => !cut || (x.created_at || "") > cut);
      setItems(xs); setMsgs(toMsgs(xs));
      const pending = xs.some((x: any) => ["QUEUED", "RUNNING"].includes(x.status));
      setBusy(pending);
      return pending;
    } catch { return false; }
  };
  useEffect(() => { load(); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(async () => { ov.reload(); if (!(await load())) refreshSide(); }, 3000);
    return () => clearInterval(t);
  }, [busy]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [msgs]);
  const newChat = () => { try { localStorage.setItem(CUT, new Date().toISOString()); } catch { /* 저장소 없음 */ } setItems([]); setMsgs([]); };
  const send = async (q0?: string) => {
    const q = (q0 ?? text).trim() || (pics.length ? "첨부한 사진을 확인해 줘" : "");
    if (!q || busy || upl) return;   // 사진이 올라가는 중에는 보내지 않는다(사진 누락 방지)
    const history = items.filter((x: any) => x.answer).flatMap((x: any) => [{ role: "user", content: x.question || "" }, { role: "assistant", content: x.answer }]).slice(-20);
    const imgs = pics;
    setMsgs(m => [...m, { role: "user", content: q, images: imgs }]); setText(""); setPics([]); setBusy(true);
    try { await api.post("/api/admin/hermes/instruct", { text: q, history, images: imgs }); await load(); }
    catch (e) { setMsgs(m => [...m, { role: "assistant", content: "⚠ " + errMsg(e) }]); setBusy(false); }
  };
  const decide = async (id: string, decision: string) => {
    try { await api.post(`/api/admin/hermes/tasks/${id}/decide`, { decision }); refreshSide(); } catch (e) { toast(errMsg(e)); }
  };
  const kill = async (on: boolean) => {
    if (on && !confirm("Hermes 를 비상 중지합니다. 지시와 도구 호출이 모두 막힙니다.")) return;
    try { await api.post("/api/admin/hermes/kill", { on, reason: on ? "관리자 비상 중지" : "관리자 재개" }); st.reload(); } catch (e) { toast(errMsg(e)); }
  };
  const WIDE = "lml-hermes-wide";   // 처리 목록 접고 대화 넓게(이 브라우저 표시용)
  const [wide, setWide] = useState(false);
  useEffect(() => { try { setWide(localStorage.getItem(WIDE) === "1"); } catch { /* 저장소 없음 */ } }, []);
  const toggleWide = () => { const v = !wide; setWide(v); try { localStorage.setItem(WIDE, v ? "1" : "0"); } catch { /* 저장소 없음 */ } };
  const s = st.data;
  const label: Record<string, string> = { AWAITING_APPROVAL: "승인 대기", APPROVED: "승인됨", REJECTED: "거절", CANCELLED: "중지" };
  const open = (tasks.data?.items || []).filter((t: any) => ["AWAITING_APPROVAL", "APPROVED"].includes(t.status));
  const QUICK = ["검수 통과된 후보 전부 일괄 승인해줘", "보완 필요한 업로드 자료 전부 판독해서 채워줘", "처리 실패 문서 중 저장 공간 부족 외에는 재시도해줘", "현재 처리 대기·실패 현황 요약해줘"];

  return <div className="page hermes-page">
    <div className="page-head" style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
      <h1 style={{ margin: 0 }}>중앙 AI (Hermes)</h1>
      {s && <span className="note">연결 <b>{!s.enabled ? "꺼짐" : s.health?.reachable ? "정상" : "응답 없음"}</b> · 회로 <b>{s.circuit === "OPEN" ? "차단" : "닫힘"}</b> · 비상 중지 <b>{s.killed ? "중지됨" : "아니오"}</b>{s.health?.detail?.version ? ` · Hermes ${s.health.detail.version}` : ""}</span>}
      <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
        <button className="btn sm hermes-wide-btn" aria-pressed={wide} onClick={toggleWide}>{wide ? "처리 목록 보기" : "대화 넓게"}</button>
        <button className="btn sm" onClick={() => { refreshSide(); load(); }}>새로고침</button>
        <button className="btn sm" onClick={newChat}>새 대화</button>
        {s && <button className="btn sm" onClick={() => kill(!s.killed)}>{s.killed ? "재개" : "비상 중지"}</button>}
      </span>
    </div>
    <div className={`hermes-grid${wide ? " wide" : ""}`}>
      <section className="hermes-chat">
        <div className="msgs">
          {!msgs.length && <div className="state">무엇이든 요청하세요. 예: &ldquo;검수 통과된 매뉴얼 전부 승인해줘&rdquo; · &ldquo;실패 문서 정리해줘&rdquo;. Hermes 는 Owner 가 요청한 일만 실행하고, 스스로 판단한 변경은 오른쪽 &lsquo;제안&rsquo;으로만 올립니다.
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10, justifyContent: "center" }}>{QUICK.map((q) => <button key={q} className="btn sm" onClick={() => send(q)}>{q}</button>)}</div></div>}
          {msgs.map((m, i) => m.role === "user"
            ? <div key={i} className="msg u">{m.content}
                {!!m.images?.length && <div className="hermes-pics">{m.images.map((id) => <img key={id} src={`/api/admin/hermes/image/${id}`} alt="보낸 사진" onClick={() => setBig(`/api/admin/hermes/image/${id}`)} />)}</div>}</div>
            : <div key={i} className="msg a"><div className="meta">Hermes{m.meta ? ` · ${m.meta}` : ""}</div><Markdown text={m.content} idPrefix={`h${i}`} actions filename="Hermes답변" />
                {!!m.atts?.length && <div className="hermes-att-list">{m.atts.map((a, k) => (
                  <div key={k} className="hermes-att-item">
                    {/* 글자(확인 요청 내용)는 채팅 글자 그대로 위에, 사진은 아래 따로 — Owner 2026-12-14 "글자와 이미지를 같이 보기 쉽게" */}
                    <div className="hermes-att-text"><b>📷 {k + 1}. {a.doc} · {a.page}쪽</b>{a.caption ? <div>{a.caption}</div> : null}</div>
                    <img className="hermes-att-img" src={a.url} alt={`${a.doc ?? "원본"} ${a.page ?? ""}쪽`} loading="lazy" onClick={() => setBig(a.url)} />
                    <div className="row" style={{ gap: 6, flexWrap: "wrap" }}><button className="btn sm" onClick={() => setBig(a.url)}>크게 보기</button>
                      {a.candidate_id && <a className="btn sm" href={`/review/${a.candidate_id}`} target="_blank" rel="noreferrer">검수 화면 열기</a>}</div>
                  </div>))}</div>}</div>)}
          {busy && <div className="msg a"><div className="meta">Hermes</div><span className="note">처리 중… 화면을 닫아도 서버에서 계속 처리됩니다.</span></div>}
          <div ref={end} />
        </div>
        <div className="composer-wrap">
          <form className="composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <textarea rows={2} value={text} onPaste={onPaste} onChange={e => setText(e.target.value)} aria-label="Hermes 에게 요청"
              onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
              placeholder="요청 입력 (Enter 전송 · Shift+Enter 줄바꿈 · 캡처한 화면은 Ctrl+V) — 승인·반려·재시도·정리 등은 말하면 바로 처리합니다" />
            {!!pics.length && <div className="hermes-pics">{pics.map((id) => <span key={id} className="hermes-pic">
              <img src={`/api/admin/hermes/image/${id}`} alt="보낼 사진" /><button type="button" aria-label="사진 빼기" onClick={() => setPics((p) => p.filter((x) => x !== id))}>×</button></span>)}</div>}
            <div className="bar">
              <input ref={fileRef} type="file" accept="image/*" multiple hidden onChange={(e) => addPics(e.target.files)} />
              <button type="button" className="btn sm" disabled={upl || pics.length >= 4} onClick={() => fileRef.current?.click()} title="사진 첨부(최대 4장) — 캡처한 화면은 입력칸에 Ctrl+V">{upl ? "올리는 중…" : "📎 사진"}</button>
              <span className="note">대화는 서버 보관(Owner 전용) · 개인정보 형태는 가림</span>
              <button className="send" disabled={busy || upl || !s?.enabled || s?.killed || (!text.trim() && !pics.length)} aria-label="보내기">↑</button></div>
          </form>
        </div>
      </section>
      <aside className="hermes-side">
        <h3>처리 목록</h3>
        {(ov.data?.stages || []).filter((x: any) => x.waiting || x.running || x.problem).map((x: any) => (
          <div key={x.key} className="src" style={{ marginBottom: 6 }}>
            <b>{x.label}</b> <span className="note">{x.hint}</span>
            <div className="note">{x.waiting ? `대기 ${x.waiting} ` : ""}{x.running ? `· 처리 중 ${x.running} ` : ""}{x.problem ? <span style={{ color: "var(--bad)" }}>· 문제 {x.problem}</span> : null}</div>
            {x.key === "review" && x.waiting > 0 && <button className="btn sm" disabled={busy} onClick={() => send("검수 통과(VERIFIED)된 후보 전부 일괄 승인해줘")}>Hermes 에게 일괄 승인 요청</button>}
            {x.key === "review" && x.problem > 0 && <button className="btn sm" disabled={busy} onClick={() => send("보완 필요한 업로드 자료 전부 이미지까지 보고 판독해서 채워줘 (hermes_read all_pending)")}>Hermes 판독 요청</button>}
            {x.key === "failed" && x.problem > 0 && <button className="btn sm" disabled={busy} onClick={() => send("처리 실패 문서 중 저장 공간 부족 외에는 재시도하고, 결과를 알려줘")}>재시도 요청</button>}
          </div>))}
        <h3 style={{ marginTop: 12 }}>제안 작업 {open.length ? `(${open.length})` : ""}</h3>
        {open.map((t: any) => <div key={t.task_id} className="src" style={{ marginBottom: 6 }}>
          <b>#{t.no} {t.title}</b> <span className="note">{t.action_type} · 위험 {t.risk} · {label[t.status] || t.status}</span>
          <div className="note" style={{ maxHeight: 90, overflow: "auto" }}>{t.description}</div>
          <div style={{ display: "flex", gap: 4, marginTop: 4 }}>
            {t.status === "AWAITING_APPROVAL" && <><button className="btn sm" onClick={() => send(`제안 #${t.no} 내용대로 지금 실행해줘`)} disabled={busy}>Hermes 에게 실행 요청</button>
              <button className="btn sm" onClick={() => decide(t.task_id, "REJECT")}>거절</button></>}
            {t.status === "APPROVED" && <button className="btn sm" onClick={() => decide(t.task_id, "STOP")}>중지</button>}
          </div></div>)}
        {!open.length && <p className="note">대기 중인 제안이 없습니다.</p>}
      </aside>
    </div>
    <ProcessRing data={ov.data} />
    <HermesChanges />
    <HermesLearning />
    <Cleanup onDone={refreshSide} />
    {big && <div className="hermes-lightbox" role="dialog" aria-label="사진 크게 보기" onClick={() => setBig(null)}>
      <img src={big} alt="크게 보기" /><span className="note">아무 곳이나 누르면 닫힘 · <a href={big} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>새 창</a></span></div>}
  </div>;
}

/** 서버 처리 흐름 원형 그래프: 단계가 원을 따라 이어지고, 각 단계 원 크기·색 = 남은 일(대기)·처리 중·문제. 가운데 = Hermes 기억(서버 보관분). */
function ProcessRing({ data }: { data: any }) {
  const [sel, setSel] = useState<string | null>(null);
  if (!data) return null;
  const st: any[] = data.stages || [];
  const m = data.memory || {};
  const W = 640, H = 420, cx = W / 2, cy = H / 2, R = 160;
  const pos = st.map((_, i) => { const a = -Math.PI / 2 + (i * 2 * Math.PI) / st.length; return [cx + R * Math.cos(a), cy + R * Math.sin(a)]; });
  const size = (x: any) => 18 + Math.min(26, Math.sqrt((x.waiting || 0) + (x.running || 0) + (x.problem || 0)) * 4);
  const color = (x: any) => (x.problem ? "var(--bad, #d9534f)" : x.running ? "var(--warn, #e0a030)" : x.waiting ? "var(--accent, #3a8fd8)" : "var(--ok, #3aa76d)");
  const cur = st.find((x) => x.key === sel);
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h3 style={{ marginTop: 0 }}>현재 서버 처리 과정</h3>
      <p className="note">원을 따라 업로드 → 추출 → 검수 → 승인 순서로 흐릅니다. 원 크기 = 남은 일의 양, 색 = <span style={{ color: "var(--accent, #3a8fd8)" }}>대기</span> · <span style={{ color: "var(--warn, #e0a030)" }}>처리 중</span> · <span style={{ color: "var(--bad, #d9534f)" }}>문제 있음</span> · <span style={{ color: "var(--ok, #3aa76d)" }}>남은 일 없음</span>. 단계를 누르면 자세히 봅니다.</p>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 2fr) minmax(0, 1fr)", gap: 12, alignItems: "start" }} className="ring-wrap">
        <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label="서버 처리 흐름 원형 그래프">
          <circle cx={cx} cy={cy} r={R} fill="none" stroke="var(--line, #444)" strokeDasharray="4 6" />
          {pos.map(([x, y], i) => { const [x2, y2] = pos[(i + 1) % pos.length]; const mx = (x + x2) / 2, my = (y + y2) / 2;
            return <path key={"e" + i} d={`M${x},${y} Q${cx + (mx - cx) * 1.12},${cy + (my - cy) * 1.12} ${x2},${y2}`} fill="none" stroke="var(--line-2, #666)" strokeWidth={1.5} markerEnd="url(#arr)" />; })}
          <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="var(--line-2, #666)" /></marker></defs>
          <circle cx={cx} cy={cy} r={74} fill="var(--sunk, rgba(127,127,127,.12))" stroke="var(--line-2, #888)" />
          <text x={cx} y={cy - 30} textAnchor="middle" fontSize="15" fontWeight="700" fill="currentColor">Hermes 기억</text>
          <text x={cx} y={cy - 8} textAnchor="middle" fontSize="11" fill="currentColor">대화 {m.conversations ?? 0} · 공용 기억 {m.shared_memory_versions ?? 0}</text>
          <text x={cx} y={cy + 10} textAnchor="middle" fontSize="11" fill="currentColor">매뉴얼 {m.manuals ?? 0} · 장애 사례 {m.cbr_cases ?? 0}</text>
          <text x={cx} y={cy + 28} textAnchor="middle" fontSize="11" fill="currentColor">제안 대기 {m.proposals_waiting ?? 0}</text>
          {st.map((x, i) => { const [px, py] = pos[i]; const r = size(x); const busy = x.running > 0;
            return <g key={x.key} onClick={() => setSel(sel === x.key ? null : x.key)} style={{ cursor: "pointer" }}>
              <circle cx={px} cy={py} r={r} fill={color(x)} fillOpacity={sel === x.key ? 0.95 : 0.75} stroke={sel === x.key ? "var(--ink, #fff)" : "none"} strokeWidth={2}>
                {busy && <animate attributeName="r" values={`${r};${r + 4};${r}`} dur="1.6s" repeatCount="indefinite" />}</circle>
              <text x={px} y={py + 4} textAnchor="middle" fontSize="12" fontWeight="700" fill="#fff">{(x.waiting || 0) + (x.running || 0) + (x.problem || 0) || "✓"}</text>
              <text x={px} y={py + r + 14} textAnchor="middle" fontSize="12" fill="currentColor">{x.label}</text>
            </g>; })}
        </svg>
        <div>
          {cur ? <div className="src"><b>{cur.label}</b><div className="note">{cur.hint}</div>
            <div className="note">대기 {cur.waiting} · 처리 중 {cur.running} · 문제 {cur.problem}{cur.done != null ? ` · 완료 ${cur.done}` : ""}</div></div>
            : <div className="note">단계를 누르면 남은 일·처리 중·문제 건수를 보여 줍니다.</div>}
          <div className="note" style={{ marginTop: 8 }}>Owner 지시 실행: <b>{m.owner_actions_enabled ? "켜짐" : "꺼짐"}</b> — 대화창에서 요청한 일만 실행합니다.</div>
          <div className="note">마지막 대화: {m.last_conversation ? String(m.last_conversation).slice(0, 16).replace("T", " ") : "—"}</div>
          <div className="note">Hermes 자체 장기 기억(Hermes 서버 안)은 이 화면에서 읽지 않습니다. 위 숫자는 사이트 DB 에 남아 Hermes 가 도구로 참조하는 자료입니다.</div>
        </div>
      </div>
    </div>);
}

/** Owner 2026-12-09: 처리 실패 문서·격리 작업을 골라 'Owner 승인 삭제'(보존형 — 원본·이력은 남기고 상태만 정리). */
function Cleanup({ onDone }: { onDone: () => void }) {
  const toast = useToast();
  const q = useApi<any>("/api/admin/hermes/cleanup");
  const [sel, setSel] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const docs = q.data?.documents || [], jobs = q.data?.jobs || [];
  if (!docs.length && !jobs.length) return <div className="card" style={{ marginTop: 16 }}><h3>실패·격리 정리</h3><p className="note">정리할 실패 문서·격리 작업이 없습니다.</p></div>;
  const tg = (k: string) => setSel({ ...sel, [k]: !sel[k] });
  const picked = Object.keys(sel).filter((k) => sel[k]);
  const go = async () => {
    if (!picked.length || !confirm(`선택한 ${picked.length}건을 'Owner 승인 삭제'로 정리할까요? 원본 파일과 이력은 남고 목록에서만 빠집니다.`)) return;
    setBusy(true);
    try {
      const r = await api.post("/api/admin/hermes/cleanup", { document_ids: picked.filter((k) => k.startsWith("d:")).map((k) => k.slice(2)),
        job_ids: picked.filter((k) => k.startsWith("j:")).map((k) => k.slice(2)), note: "Hermes 화면에서 Owner 지시" });
      toast(`정리 완료 — 문서 ${r.documents.length}건 · 작업 ${r.jobs.length}건${r.skipped.length ? ` · 건너뜀 ${r.skipped.length}` : ""}`);
      setSel({}); q.reload(); onDone();
    } catch (e) { toast(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h3>실패·격리 정리 (Owner 승인 삭제)</h3>
      <p className="note">고른 항목만 정리합니다. 원본 파일·추출 내용·작업 이력은 지우지 않고 &lsquo;[Owner 승인 삭제 날짜]&rsquo; 표시를 남깁니다. 저장 공간 부족으로 실패한 문서는 볼륨 확장 후 &lsquo;재시도&rsquo;할 수 있으니 필요하면 남겨 두세요.</p>
      <div className="tbl"><table><thead><tr><th></th><th>항목</th><th>유형</th><th>오류</th></tr></thead><tbody>
        {docs.map((d: any) => <tr key={d.document_id}><td><input type="checkbox" aria-label={`${d.code} 선택`} checked={!!sel["d:" + d.document_id]} onChange={() => tg("d:" + d.document_id)} /></td>
          <td>{d.code} {d.filename}{d.pages ? <span className="note"> · {d.pages}쪽</span> : null}</td><td className="note">{d.data_type}</td>
          <td className="note">{d.storage_full ? "저장 공간 부족(K2)" : d.error || "—"}</td></tr>)}
        {jobs.map((j: any) => <tr key={j.job_id}><td><input type="checkbox" aria-label={`${j.code} 선택`} checked={!!sel["j:" + j.job_id]} onChange={() => tg("j:" + j.job_id)} /></td>
          <td>{j.code} 작업</td><td className="note">{j.kind} · {j.status}</td><td className="note">{j.error || "—"}</td></tr>)}
      </tbody></table></div>
      <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
        <button className="btn" onClick={() => setSel(Object.fromEntries([...docs.filter((d: any) => !d.storage_full).map((d: any) => ["d:" + d.document_id, true]), ...jobs.map((j: any) => ["j:" + j.job_id, true])]))}>저장 공간 부족 외 전체 선택</button>
        <button className="btn primary" disabled={busy || !picked.length} onClick={go}>{busy ? "정리 중…" : `선택 ${picked.length}건 Owner 승인 삭제`}</button>
      </div>
    </div>);
}


/** Owner 2026-12-15 D4: Hermes 가 바꾼 것 한 곳에 모아 보기 + 되돌리기(이전 값이 남는 리포트 수정만, 그 뒤 다른 수정이 있으면 자동 되돌리기 안 함). */
function HermesChanges() {
  const toast = useToast();
  const q = useApi<any>("/api/admin/hermes/changes?days=14");
  const [busy, setBusy] = useState<number | null>(null);
  const items: any[] = q.data?.items || [];
  const undo = async (id: number) => {
    if (!confirm("이 변경을 이전 값으로 되돌릴까요? (새 개정으로 기록됩니다)")) return;
    setBusy(id);
    try { await api.post(`/api/admin/hermes/changes/${id}/undo`, {}); toast("되돌렸습니다"); q.reload(); }
    catch (e) { toast(errMsg(e)); } finally { setBusy(null); }
  };
  return <div className="card" style={{ marginTop: 16 }}>
    <h3>Hermes가 바꾼 것 (최근 14일)</h3>
    {!items.length ? <p className="note">{q.loading ? "불러오는 중…" : "Hermes 가 바꾼 기록이 없습니다."}</p> :
      <div className="tbl"><table><thead><tr><th>시각</th><th>무엇을</th><th>대상</th><th>내용</th><th></th></tr></thead><tbody>
        {items.map((x) => <tr key={x.audit_id}>
          <td className="note">{String(x.at).slice(5, 16).replace("T", " ")}</td>
          <td>{x.label}<div className="note">{x.through === "site_api" ? "사이트 실행" : x.through || ""}{x.hermes_job ? ` · 작업 #${x.hermes_job}` : ""}</div></td>
          <td>{x.report_code || (x.target_type ? `${x.target_type}` : "-")}</td>
          <td className="note">{x.changed ? Object.entries(x.changed).map(([f, v]: any) => <div key={f}>{f}: {String(v.before ?? "∅").slice(0, 40)} → {String(v.after ?? "∅").slice(0, 40)}</div>) : ""}</td>
          <td>{x.undone ? <span className="pill p-ok">되돌림</span> : x.undo?.available
            ? <button className="btn sm" disabled={busy === x.audit_id} onClick={() => undo(x.audit_id)}>되돌리기</button>
            : <span className="note">{x.undo?.reason}</span>}</td>
        </tr>)}
      </tbody></table></div>}
  </div>;
}
