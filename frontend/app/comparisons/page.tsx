"use client";
// Owner 2026-12-08: 장비 비교검사(타 기관 결과 vs 원내 결과). 업로드: 데이터 통합 관리 → 유형 '장비 비교검사' → 열 매핑 저장·재적용.
// 검체는 순번만 표시(환자 정보는 저장하지 않음). 차이 = 원내 − 외부, 차이율 = 차이 / 외부.
import { useState } from "react";
import { api, qs } from "@/lib/api";
import { errMsg, Guard, useApi, useToast } from "@/components/ui";

export default function Comparisons() {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const list = useApi<any>("/api/comparisons" + qs({ q: term }), [term]);
  return (
    <>
      <div className="head"><div><h1>장비 비교검사</h1>
        <p>타 기관(외부) 결과와 원내 결과를 항목별로 비교합니다. 업로드는 데이터 통합 관리에서 유형 &lsquo;장비 비교검사&rsquo;로 올린 뒤 열 매핑을 저장하면 저장됩니다. 환자 정보는 저장하지 않고 검체 순번만 남깁니다.</p></div></div>
      <div className="split" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1.6fr)" }}>
        <section className="panel">
          <form className="row" onSubmit={(e) => { e.preventDefault(); setTerm(q); }}>
            <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="검사명·장비 검색 (예: Albumin)" aria-label="검색" />
            <button className="btn sm">검색</button>
          </form>
          <Guard q={list}>{(d) => d.items.length === 0 ? <div className="state">비교검사 자료가 없습니다.</div> : (
            <div className="tbl"><table><thead><tr><th>검체</th><th>장비</th><th>비교 기관</th><th>원본</th></tr></thead><tbody>
              {d.items.map((s: any) => (
                <tr key={s.study_id} className="click" onClick={() => setSel(s.study_id)} style={s.study_id === sel ? { outline: "2px solid var(--ink)" } : undefined}>
                  <td>{s.sample_label}<div className="note">{s.study_date || s.created_at.slice(0, 10)}</div></td>
                  <td>{s.instrument || "—"}{s.customer && <div className="note">{s.customer}</div>}</td>
                  <td>{s.external_lab || "—"}</td>
                  <td className="note">{s.document?.filename || "—"}</td></tr>))}
            </tbody></table></div>)}</Guard>
        </section>
        <section className="panel">{sel ? <Detail id={sel} /> : <div className="state">왼쪽에서 검체를 고르세요.</div>}</section>
      </div>
    </>
  );
}

function Detail({ id }: { id: string }) {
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
      <header><h2>{s.sample_label} · {s.instrument || "장비 미기재"}</h2><span className="note">{s.title || ""} · 비교 기관 {s.external_lab || "미기재"}</span></header>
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
