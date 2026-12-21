"use client";
// Owner 2026-12-18: 장비 매뉴얼·SOP·시약 파라미터를 전 직원이 등록. 탭이 여러 개인 엑셀은 탭마다 캡처한 것 같은 이미지로 본다.
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Guard, Modal, Pill, errMsg, useApi, useToast } from "@/components/ui";

const STATE: Record<string, [string, string]> = {
  PROCESSING: ["글자 추출·검수 중", "p-gray"], READY: ["검수 통과 — 등록 가능", "p-ok"], NEEDS_ADMIN: ["관리자 확인 필요", "p-warn"],
  REGISTERED: ["등록됨", "p-ink"], FAILED: ["처리 실패", "p-bad"],
};

function PageView({ doc, no }: { doc: string; no: number }) {
  const [text, setText] = useState<string | null>(null);
  const [imgOk, setImgOk] = useState(true);
  const src = `/api/sources/documents/${doc}/pages/${no}/image`;
  useEffect(() => {
    if (!imgOk && text === null) api.get<any>(`/api/sources/documents/${doc}/pages/${no}`).then((r) => setText(r.page.ocr_text || "")).catch(() => setText("(이 쪽을 불러오지 못했습니다)"));
  }, [imgOk, text, doc, no]);
  return (
    <figure className="mv-page">
      <figcaption className="note">{no}쪽</figcaption>
      {imgOk ? <a href={src} target="_blank" rel="noreferrer" title="원래 크기로 보기"><img src={src} alt={`${no}쪽`} loading="lazy" onError={() => setImgOk(false)} /></a>
        : <pre className="mv-text">{text ?? "불러오는 중…"}</pre>}
    </figure>
  );
}

function Viewer({ v, onClose }: { v: { doc: string; title: string; pages: number; kid?: string }; onClose: () => void }) {
  const n = Math.max(1, v.pages || 1);
  return (
    <Modal title={v.title} onClose={onClose} extra={v.kid ? <a className="btn sm" href={`/api/manuals/${v.kid}/original`} target="_blank" rel="noreferrer">원본 파일</a> : undefined}>
      <div className="mv-pages">{Array.from({ length: Math.min(n, 200) }, (_, i) => <PageView key={i} doc={v.doc} no={i + 1} />)}</div>
    </Modal>
  );
}

export default function Manuals() {
  const toast = useToast();
  const [tick, setTick] = useState(0);
  const q = useApi<any>(`/api/manuals?t=${tick}`, [tick]);
  const [files, setFiles] = useState<File[]>([]);
  const [att, setAtt] = useState(false);
  const [busy, setBusy] = useState(false);
  const [kind, setKind] = useState("ALL");
  const [find, setFind] = useState("");
  const [view, setView] = useState<{ doc: string; title: string; pages: number; kid?: string } | null>(null);
  const inp = useRef<HTMLInputElement>(null);
  const processing = (q.data?.mine || []).some((m: any) => m.state === "PROCESSING");
  useEffect(() => { if (!processing) return; const t = setTimeout(() => setTick((x) => x + 1), 5000); return () => clearTimeout(t); }, [processing, tick]);

  const upload = async () => {
    setBusy(true);
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      fd.append("attested", String(att));
      const r = await api.form<any>("/api/manuals", fd);
      const ok = r.results.filter((x: any) => x.outcome === "REGISTERED").length;
      const dup = r.results.filter((x: any) => x.outcome === "DUPLICATE").length;
      const bad = r.results.filter((x: any) => x.outcome === "REJECTED");
      toast(`${ok}건 올림 — 글자 추출·검수가 끝나면 '등록'을 눌러 주세요${dup ? ` · ${dup}건은 이미 올라온 같은 파일` : ""}${bad.length ? ` · ${bad.length}건 거부(${bad.map((b: any) => b.detail).join(", ")})` : ""}`, bad.length > 0 || dup > 0);
      setFiles([]); if (inp.current) inp.current.value = "";
      setTick((x) => x + 1);
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const register = async (m: any) => {
    try { const r = await api.post<any>(`/api/manuals/${m.document_id}/register`); toast(`등록했습니다: ${r.title || m.filename}`); setTick((x) => x + 1); }
    catch (e) { toast(errMsg(e), true); setTick((x) => x + 1); }
  };
  const items = useMemo(() => {
    const k = find.trim().toLowerCase();
    return (q.data?.items || []).filter((i: any) => (kind === "ALL" || i.kind === kind)
      && (!k || [i.title, i.filename, i.manufacturer, ...(i.models || [])].some((s: any) => (s || "").toLowerCase().includes(k))));
  }, [q.data, kind, find]);

  return (
    <>
      <div className="head"><div><h1>장비 매뉴얼·파라미터</h1>
        <p>매뉴얼·SOP·시약 파라미터를 누구나 올릴 수 있습니다. 글자 추출과 자동 검수를 통과하면 <b>자동으로 등록</b>되고(자동 등록이 꺼져 있으면 올린 사람이 <b>등록</b>을 누름), 표지 등 확인이 필요한 것은 Hermes 가 이미지를 읽어 보완합니다. 등록된 자료는 이 목록과 AI 채팅(Gemini)의 매뉴얼 검색·쪽 읽기에 바로 쓰입니다. 탭이 여러 개인 엑셀은 탭마다 캡처한 것 같은 이미지로 보입니다.</p></div></div>

      <section className="panel"><header><h2>올리기</h2><span className="note">PDF · DOCX · HWP · XLSX · XLS · 한 번에 20개까지</span></header>
        <input ref={inp} type="file" multiple accept=".pdf,.docx,.hwp,.xlsx,.xls" aria-label="매뉴얼 파일 고르기" onChange={(e) => setFiles(Array.from(e.target.files || []))} />
        {files.length > 0 && <div className="note">{files.map((f) => f.name).join(", ")}</div>}
        <label className="tg"><input type="checkbox" checked={att} onChange={(e) => setAtt(e.target.checked)} />회사에서 사용이 허락된 자료입니다(고객 개인정보가 들어 있지 않음)</label>
        <div className="row"><button className="btn pri" disabled={busy || !files.length || !att} onClick={upload}>{busy ? "올리는 중…" : "올리기"}</button>
          <span className="note">파일명에 ‘파라미터’ 또는 ‘parameter’가 있으면 시약 파라미터로 분류됩니다. 엑셀은 파일명이 제목이 됩니다.</span></div>
      </section>

      <Guard q={q}>{(d: any) => <>
        {d.mine.length > 0 && <section className="panel"><header><h2>내가 올린 자료</h2>{processing && <span className="note">처리 중 — 자동으로 새로 고칩니다</span>}</header>
          <ul className="mv-list">{d.mine.map((m: any) => {
            const [label, cls] = STATE[m.state] || [m.state, "p-gray"];
            return <li key={m.document_id}>
              <div className="row" style={{ justifyContent: "space-between", gap: 6 }}>
                <span><b>{m.filename}</b> <span className="note">{m.uploaded_at.slice(0, 10)}{m.page_count ? ` · ${m.page_count}쪽` : ""}{m.is_excel ? " · 엑셀(탭별 이미지)" : ""}</span></span>
                <Pill kind={cls}>{label}</Pill></div>
              {m.error && <div className="note" style={{ color: "var(--bad)" }}>{m.error}</div>}
              {m.state === "NEEDS_ADMIN" && <div className="note">자동 검수에서 확인할 항목이 있어 관리자가 검수 화면에서 처리합니다.</div>}
              <div className="row">
                {m.state === "READY" && <button className="btn sm pri" onClick={() => register(m)}>등록</button>}
                {m.page_count > 0 && <button className="btn sm" onClick={() => setView({ doc: m.document_id, title: m.filename, pages: m.page_count })}>미리보기</button>}
              </div></li>;
          })}</ul></section>}

        <section className="panel"><header><h2>등록된 자료 <span className="muted num">{d.items.length}</span></h2></header>
          <div className="row">
            <div className="tabs" role="tablist">{[["ALL", "전체"], ["MANUAL", "매뉴얼"], ["SOP", "SOP"], ["PARAMETER", "시약 파라미터"]].map(([k, l]) =>
              <button key={k} role="tab" aria-selected={kind === k} className={kind === k ? "on" : ""} onClick={() => setKind(k)}>{l}</button>)}</div>
            <input className="input" style={{ flex: "1 1 180px", minWidth: 0 }} placeholder="제목·장비 모델·파일명 검색" value={find} onChange={(e) => setFind(e.target.value)} />
          </div>
          {items.length ? <ul className="mv-list">{items.map((i: any) => (
            <li key={i.knowledge_id}>
              <div className="row" style={{ gap: 6 }}><b>{i.title}</b><Pill kind={i.kind === "PARAMETER" ? "p-info" : "p-gray"}>{i.kind_label}</Pill>
                {i.validity_status && i.validity_status !== "CURRENT" && <Pill kind="p-warn">{i.validity_status}</Pill>}</div>
              <div className="note">{[i.models?.length ? `모델 ${i.models.join(", ")}` : "", i.doc_version ? `버전 ${i.doc_version}` : "", i.manufacturer || "",
                `${(i.approved_at || "").slice(0, 10)} 등록${i.registered_by ? ` · ${i.registered_by}` : ""}`, i.page_count ? `${i.page_count}쪽` : ""].filter(Boolean).join(" · ")}</div>
              <div className="row"><button className="btn sm" onClick={() => setView({ doc: i.document_id, title: i.title, pages: i.page_count, kid: i.knowledge_id })}>{i.is_excel ? "탭별 이미지 보기" : "보기"}</button>
                <a className="btn sm ghost" href={`/api/manuals/${i.knowledge_id}/original`} target="_blank" rel="noreferrer">원본 파일</a></div>
            </li>))}</ul> : <div className="state">{d.items.length ? "조건에 맞는 자료가 없습니다" : "아직 등록된 매뉴얼이 없습니다"}</div>}
        </section>
      </>}</Guard>
      {view && <Viewer v={view} onClose={() => setView(null)} />}
    </>
  );
}
