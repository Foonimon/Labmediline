"use client";
// Owner 2026-12-08: 장비 비교검사(타 기관 결과 vs 원내 결과). 업로드: 데이터 통합 관리 → 유형 '장비 비교검사'.
// 최종 판독 = Hermes(양식이 매번 달라 Hermes 가 읽고 DB 구조로 변환), 승인 = 관리자. 승인 전 자료는 관리자에게만 보인다.
// 검체는 순번만 표시(환자 정보는 저장하지 않음). 차이 = 원내 − 외부, 차이율 = 차이 / 외부.
import { useState } from "react";
import { api, qs } from "@/lib/api";
import { errMsg, Guard, useApi, useToast } from "@/components/ui";

export default function Comparisons() {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const [status, setStatus] = useState("ACTIVE");
  const [tick, setTick] = useState(0);
  const list = useApi<any>("/api/comparisons" + qs({ q: term, status, t: tick }), [term, status, tick]);
  return (
    <>
      <div className="head"><div><h1>장비 비교검사</h1>
        <p>타 기관(외부) 결과와 원내 결과를 항목별로 비교합니다. 데이터 통합 관리에서 유형 &lsquo;장비 비교검사&rsquo;로 올리면 Hermes 가 양식을 읽어 변환하고, 관리자가 승인하면 사내 DB 에 반영됩니다. 환자 정보는 저장하지 않고 검체 순번만 남깁니다.</p></div></div>
      {list.data?.can_approve && <Convert onDone={() => { setStatus("PROPOSED"); setTick((t) => t + 1); }} />}
      <div className="split" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1.6fr)" }}>
        <section className="panel">
          <form className="row" onSubmit={(e) => { e.preventDefault(); setTerm(q); }}>
            <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="검사명·장비 검색 (예: Albumin)" aria-label="검색" />
            <button className="btn sm">검색</button>
            {list.data?.can_approve && <select className="input" aria-label="상태" value={status} onChange={(e) => { setStatus(e.target.value); setSel(null); }}>
              <option value="ACTIVE">승인됨</option><option value="PROPOSED">승인 대기{list.data?.pending ? ` (${list.data.pending})` : ""}</option>
              <option value="REJECTED">반려</option><option value="ALL">전체</option></select>}
          </form>
          <Guard q={list}>{(d) => d.items.length === 0 ? <div className="state">비교검사 자료가 없습니다.</div> : (
            <div className="tbl"><table><thead><tr><th>검체</th><th>장비</th><th>비교 기관</th><th>판독</th><th>원본</th></tr></thead><tbody>
              {d.items.map((s: any) => (
                <tr key={s.study_id} className="click" onClick={() => setSel(s.study_id)} style={s.study_id === sel ? { outline: "2px solid var(--ink)" } : undefined}>
                  <td>{s.sample_label}<div className="note">{s.study_date || s.created_at.slice(0, 10)}</div></td>
                  <td>{s.instrument || "—"}{s.customer && <div className="note">{s.customer}</div>}</td>
                  <td>{s.external_lab || "—"}</td>
                  <td className="note">{s.reader === "HERMES" ? "Hermes" : "열 매핑"} · {({ PROPOSED: "승인 대기", ACTIVE: "승인됨", REJECTED: "반려", VOID: "대체됨" } as any)[s.status] || s.status}</td>
                  <td className="note">{s.document?.filename || "—"}</td></tr>))}
            </tbody></table></div>)}</Guard>
        </section>
        <section className="panel">{sel ? <Detail id={sel} onChange={() => setTick((t) => t + 1)} /> : <div className="state">왼쪽에서 검체를 고르세요.</div>}</section>
      </div>
    </>
  );
}

function Detail({ id, onChange }: { id: string; onChange: () => void }) {
  const toast = useToast();
  const [tick, setTick] = useState(0);
  const d = useApi<any>(`/api/comparisons/${id}` + qs({ t: tick }), [id, tick]);
  const [lab, setLab] = useState("");
  const [day, setDay] = useState("");
  const save = async (s: any) => {
    try { await api.put(`/api/comparisons/${id}`, { external_lab: lab || s.external_lab, study_date: day || s.study_date || null }); setTick((t) => t + 1); toast("저장했습니다"); }
    catch (e) { toast(errMsg(e)); }
  };
  return <Guard q={d}>{(s) => (
    <>
      <header><h2>{s.sample_label} · {s.instrument || "장비 미기재"}</h2><span className="note">{s.title || ""} · 비교 기관 {s.external_lab || "미기재"} · {s.reader === "HERMES" ? "Hermes 판독" : "열 매핑 판독"}</span></header>
      {s.reader_note && <div className="note">Hermes 메모: {s.reader_note}</div>}
      {s.status === "PROPOSED" && s.can_approve && <div className="row" style={{ margin: "6px 0" }}>
        <button className="btn sm pri" onClick={async () => { try { await api.post(`/api/comparisons/${id}/approve`, {}); toast("승인했습니다 — 사내 DB 반영"); onChange(); setTick((t) => t + 1); } catch (e) { toast(errMsg(e)); } }}>원본과 대조 후 승인</button>
        <button className="btn sm" onClick={async () => { const note = prompt("반려 사유") || "관리자 반려"; try { await api.post(`/api/comparisons/${id}/reject`, { note }); toast("반려했습니다"); onChange(); setTick((t) => t + 1); } catch (e) { toast(errMsg(e)); } }}>반려</button>
        {s.document && <button className="btn sm" onClick={async () => { try { const r = await api.post(`/api/comparisons/documents/${s.document.document_id}/reread`); toast(`Hermes 다시 판독 요청(${r.queued_sheets}개 시트)`); } catch (e) { toast(errMsg(e)); } }}>Hermes 다시 판독</button>}
        <span className="note">승인 대기 — 값은 원본 시트와 대조한 뒤 승인하세요.</span></div>}
      {s.status === "REJECTED" && <div className="note">반려: {s.review_note}</div>}
      <div className="tbl"><table><thead><tr><th>검사명</th><th className="r">{s.external_lab || "외부"}</th><th className="r">원내</th><th>단위</th><th>참고치</th><th className="r">차이</th><th className="r">차이율</th><th>HL</th></tr></thead><tbody>
        {s.results.map((r: any) => (
          <tr key={r.seq}>
            <td>{r.analyte}</td>
            <td className="r" style={r.external_in_range === false ? { color: "var(--bad)" } : undefined}>{r.external ?? "—"}</td>
            <td className="r" style={r.internal_in_range === false ? { color: "var(--bad)" } : undefined}>{r.internal ?? "—"}</td>
            <td>{r.unit || "—"}</td><td className="note">{r.reference || "—"}</td>
            <td className="r">{r.diff ?? "—"}</td><td className="r">{r.diff_pct != null ? `${r.diff_pct}%` : "—"}</td><td>{r.hl || ""}</td></tr>))}
      </tbody></table></div>
      <div className="note">빨간 값 = 참고치 밖. 숫자가 아닌 값(예: &lt;0.01)은 원문만 표시하고 차이를 계산하지 않습니다.</div>
      {s.can_manage && <div className="row" style={{ marginTop: 8 }}>
        <input className="input" placeholder={`비교 기관 (${s.external_lab || "미기재"})`} value={lab} onChange={(e) => setLab(e.target.value)} />
        <input className="input" type="date" value={day || s.study_date || ""} onChange={(e) => setDay(e.target.value)} aria-label="검사일" />
        <button className="btn sm" onClick={() => save(s)}>정보 저장</button></div>}
    </>)}</Guard>;
}


// 다른 유형(예: QC 및 Calibration)으로 올라간 비교검사 엑셀 → 비교검사로 전환(관리자). 원본·추출 행은 보존, Hermes 판독 → 승인 대기.
function Convert({ onDone }: { onDone: () => void }) {
  const toast = useToast();
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const d = useApi<any>("/api/comparisons/convertible" + qs({ t: tick }), [tick]);
  const items = (d.data?.items || []).filter((x: any) => x.suggested);
  if (!items.length) return null;
  const go = async (x: any) => {
    if (!confirm(`'${x.filename}'을(를) 비교검사로 전환할까요?\n기존 유형(${x.data_type})의 미승인 후보는 대체 처리(보존)되고 Hermes 가 다시 판독합니다.`)) return;
    setBusy(x.document_id);
    try {
      const r = await api.post(`/api/comparisons/documents/${x.document_id}/convert`, {});
      toast(r.reader === "HERMES" ? `전환했습니다 — Hermes 판독 ${r.hermes_jobs}건 대기(시트 ${r.sheets}개). 잠시 뒤 '승인 대기'에 나타납니다.` : `전환했습니다 — 열 매핑 판독 ${r.mapped_results}행`);
      setTick((t) => t + 1); onDone();
    } catch (e) { toast(errMsg(e)); } finally { setBusy(null); }
  };
  return (
    <section className="panel" style={{ marginBottom: 12 }}>
      <header><h2>비교검사로 전환할 엑셀</h2><span className="note">파일명에 &lsquo;비교&rsquo;가 있는데 다른 유형으로 올라간 원본입니다.</span></header>
      <div className="tbl"><table><thead><tr><th>파일</th><th>현재 유형</th><th></th></tr></thead><tbody>
        {items.map((x: any) => (
          <tr key={x.document_id}><td>{x.filename}<div className="note">DOC-{String(x.doc_no).padStart(4, "0")}</div></td><td className="note">{x.data_type}</td>
            <td><button className="btn sm pri" disabled={busy === x.document_id} onClick={() => go(x)}>{busy === x.document_id ? "전환 중…" : "비교검사로 전환·판독"}</button></td></tr>))}
      </tbody></table></div>
    </section>
  );
}
