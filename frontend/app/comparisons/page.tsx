"use client";
// Owner 2026-12-08: 장비 비교검사(타 기관 결과 vs 원내 결과). 업로드: 데이터 통합 관리 → 유형 '장비 비교검사'.
// 최종 판독 = Hermes(양식이 매번 달라 Hermes 가 읽고 DB 구조로 변환), 승인 = 관리자. 승인 전 자료는 관리자에게만 보인다.
// 검체는 순번만 표시(환자 정보는 저장하지 않음). 차이 = 원내 − 외부, 차이율 = 차이 / 외부.
import { useState } from "react";
import { api, qs } from "@/lib/api";
import { errMsg, Guard, useApi, useToast } from "@/components/ui";
import { CustomerPicker, type CustomerSel } from "@/components/Pickers";

export default function Comparisons() {
  // Owner 2026-12-08: 장비별이 아니라 병원(원본 파일)에서 온 검체 전체를 한꺼번에 확인·승인.
  const [sel, setSel] = useState<string | null>(null);
  const [status, setStatus] = useState("PROPOSED");
  const [tick, setTick] = useState(0);
  const list = useApi<any>("/api/comparisons/documents" + qs({ status, t: tick }), [status, tick]);
  const admin = !!list.data?.can_approve;
  return (
    <>
      <div className="head"><div><h1>장비 비교검사</h1>
        <p>병원에서 보낸 비교검사 파일 단위로 검체 전체를 한 화면에서 확인합니다. Hermes 가 양식을 읽어 변환하고, 관리자가 병원을 지정한 뒤 승인하면 사내 DB 에 반영됩니다. 환자 정보는 저장하지 않고 검체 순번만 남깁니다.</p></div></div>
      {admin && <Convert onDone={() => { setStatus("PROPOSED"); setTick((t) => t + 1); }} />}
      <section className="panel" style={{ marginBottom: 12 }}>
        <div className="row">
          <h2 style={{ margin: 0 }}>병원별 비교검사</h2>
          {admin && <select className="input" aria-label="상태" value={status} onChange={(e) => { setStatus(e.target.value); setSel(null); }}>
            <option value="PROPOSED">승인 대기{list.data?.pending ? ` (검체 ${list.data.pending})` : ""}</option><option value="ACTIVE">승인됨</option>
            <option value="REJECTED">반려</option><option value="ALL">전체</option></select>}
        </div>
        <Guard q={list}>{(d) => d.items.length === 0 ? <div className="state">표시할 비교검사가 없습니다.</div> : (
          <div className="tbl"><table><thead><tr><th>병원</th><th>파일</th><th className="r">검체</th><th className="r">항목 결과</th><th>비교 기관</th><th className="r">확인 필요</th></tr></thead><tbody>
            {d.items.map((g: any) => (
              <tr key={g.document_id} className="click" onClick={() => setSel(g.document_id)} style={g.document_id === sel ? { outline: "2px solid var(--ink)" } : undefined}>
                <td>{g.customer || <span style={{ color: "var(--bad)" }}>병원 미지정</span>}</td>
                <td>{g.filename}<div className="note">DOC-{String(g.doc_no).padStart(4, "0")} · {(g.uploaded_at || "").slice(0, 10)}</div></td>
                <td className="r">{g.studies}</td><td className="r">{g.results}</td><td>{g.external_lab || "—"}</td>
                <td className="r" style={g.flagged_studies ? { color: "var(--bad)" } : undefined}>{g.flagged_studies ? `검체 ${g.flagged_studies}` : "—"}</td></tr>))}
          </tbody></table></div>)}</Guard>
      </section>
      {sel && <section className="panel"><DocDetail id={sel} status={status} onChange={() => setTick((t) => t + 1)} /></section>}
    </>
  );
}

function DocDetail({ id, status, onChange }: { id: string; status: string; onChange: () => void }) {
  const toast = useToast();
  const [tick, setTick] = useState(0);
  const d = useApi<any>(`/api/comparisons/documents/${id}` + qs({ status, t: tick }), [id, status, tick]);
  const [cust, setCust] = useState<CustomerSel>(null);
  const [lab, setLab] = useState("");
  const [day, setDay] = useState("");
  const [onlyFlag, setOnlyFlag] = useState(false);
  const refresh = () => { setTick((t) => t + 1); onChange(); };
  const act = async (fn: () => Promise<any>, msg: (r: any) => string) => { try { const r = await fn(); toast(msg(r)); refresh(); } catch (e) { toast(errMsg(e)); } };
  return <Guard q={d}>{(g) => {
    const studies = onlyFlag ? g.studies.filter((s: any) => (s.reader_note || "").includes("[서버 검증]")) : g.studies;
    const pending = g.studies.filter((s: any) => s.status === "PROPOSED").length;
    return (<>
      <header><h2>{g.customer || "병원 미지정"} · {g.document.filename}</h2>
        <span className="note">검체 {g.studies.length} · 항목 결과 {g.studies.reduce((n: number, s: any) => n + s.results.length, 0)}</span></header>
      {g.can_manage && <div className="row" style={{ margin: "6px 0", alignItems: "flex-end" }}>
        <div style={{ minWidth: 260 }}><CustomerPicker label={`병원 (${g.customer || "미지정"})`} value={cust} onChange={setCust} /></div>
        <input className="input" placeholder={`비교 기관 (${g.studies[0]?.external_lab || "미기재"})`} value={lab} onChange={(e) => setLab(e.target.value)} />
        <input className="input" type="date" value={day} onChange={(e) => setDay(e.target.value)} aria-label="검사일" />
        <button className="btn sm" onClick={() => act(() => api.put(`/api/comparisons/documents/${id}`, {
          ...(cust ? { customer_id: cust.customer_id } : {}), ...(lab ? { external_lab: lab } : {}), ...(day ? { study_date: day } : {}) }),
          (r) => `검체 ${r.updated}개에 저장했습니다`)} disabled={!cust && !lab && !day}>검체 전체에 저장</button></div>}
      {g.can_approve && pending > 0 && <div className="row" style={{ margin: "6px 0" }}>
        <button className="btn sm pri" disabled={!g.customer_id} title={g.customer_id ? "" : "병원을 먼저 지정하세요"}
          onClick={() => confirm(`승인 대기 검체 ${pending}개를 모두 승인할까요? 승인하면 사내 DB 에 반영됩니다.`) && act(() => api.post(`/api/comparisons/documents/${id}/approve`, {}), (r) => `검체 ${r.approved}개 승인 — 사내 DB 반영`)}>
          원본과 대조 후 전체 승인 ({pending})</button>
        <button className="btn sm" onClick={() => { const note = prompt("전체 반려 사유"); if (note !== null) act(() => api.post(`/api/comparisons/documents/${id}/reject`, { note: note || "관리자 반려" }), (r) => `검체 ${r.rejected}개 반려`); }}>전체 반려</button>
        <button className="btn sm" onClick={() => confirm("이 파일을 Hermes 로 다시 판독할까요? 승인 대기 검체는 새 판독으로 바뀝니다(승인된 검체는 유지).") && act(() => api.post(`/api/comparisons/documents/${id}/reread`), (r) => `Hermes 다시 판독 요청(시트 ${r.queued_sheets}개) — 몇 분 뒤 새로고침`)}>Hermes 다시 판독</button>
        {!g.customer_id && <span className="note" style={{ color: "var(--bad)" }}>승인 전에 어느 병원 자료인지 지정하세요.</span>}</div>}
      <label className="note"><input type="checkbox" checked={onlyFlag} onChange={(e) => setOnlyFlag(e.target.checked)} /> 확인 필요(서버 검증 경고) 검체만 보기</label>
      <div className="tbl"><table><thead><tr><th>검체</th><th>장비</th><th>검사명</th><th className="r">외부</th><th className="r">원내</th><th>단위</th><th>참고치</th><th className="r">차이</th><th className="r">차이율</th><th>HL</th></tr></thead><tbody>
        {studies.map((s: any) => [
          <tr key={s.study_id + "h"} style={{ background: "var(--soft, rgba(127,127,127,.08))" }}>
            <td colSpan={10}><b>{s.sample_label}</b> <span className="note">{s.sheet} · {s.instrument || "장비 미기재"} · {({ PROPOSED: "승인 대기", ACTIVE: "승인됨", REJECTED: "반려" } as any)[s.status] || s.status}</span>
              {s.status === "PROPOSED" && g.can_approve && <>
                {" "}<button className="btn sm" onClick={() => act(() => api.post(`/api/comparisons/${s.study_id}/approve`, {}), () => `${s.sample_label} 승인`)} disabled={!g.customer_id}>이 검체만 승인</button>
                {" "}<button className="btn sm" onClick={() => { const note = prompt(`${s.sample_label} 반려 사유`); if (note !== null) act(() => api.post(`/api/comparisons/${s.study_id}/reject`, { note: note || "관리자 반려" }), () => `${s.sample_label} 반려`); }}>이 검체 반려</button></>}
              {s.reader_note && <div className="note" style={s.reader_note.includes("[서버 검증]") ? { color: "var(--bad)" } : undefined}>{s.reader_note}</div>}</td></tr>,
          ...s.results.map((r: any) => (
            <tr key={s.study_id + r.seq}>
              <td className="note">{s.sample_label}</td><td className="note">{s.instrument || ""}</td><td>{r.analyte}</td>
              <td className="r" style={r.external_in_range === false ? { color: "var(--bad)" } : undefined}>{r.external ?? "—"}</td>
              <td className="r" style={r.internal_in_range === false ? { color: "var(--bad)" } : undefined}>{r.internal ?? "—"}</td>
              <td>{r.unit || "—"}</td><td className="note">{r.reference || "—"}</td>
              <td className="r">{r.diff ?? "—"}</td><td className="r">{r.diff_pct != null ? `${r.diff_pct}%` : "—"}</td><td>{r.hl || ""}</td></tr>))])}
      </tbody></table></div>
      <div className="note">빨간 값 = 참고치 밖. 숫자가 아닌 값(예: &lt;0.01)은 원문만 표시하고 차이를 계산하지 않습니다. 원내·외부 칸에 장비명이 들어온 경우 서버가 비우고 검체 메모에 [서버 검증]으로 남깁니다.</div>
    </>);
  }}</Guard>;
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
