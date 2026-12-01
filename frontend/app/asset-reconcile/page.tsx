"use client";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useToast } from "@/components/ui";

/** AR-01 자산 대장 대조(관리자): 대장 업로드 → DB 와 행별 대조(읽기 전용) → 고른 조치만 반영(정정 이력·감사, 삭제 없음). */
const ORDER = ["MOVE", "NEW", "MATCH", "NEW_UNRESOLVED", "MOVE_UNRESOLVED", "OWN_SITE", "DUP_SN", "DB_MULTI", "NO_SN"];

export default function AssetReconcile() {
  const toast = useToast();
  const [rep, setRep] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [cat, setCat] = useState("MOVE");
  const [sel, setSel] = useState<Record<string, boolean>>({});
  const [result, setResult] = useState<any>(null);
  const upload = async (f: File) => {
    setBusy(true); setResult(null);
    try {
      const fd = new FormData(); fd.append("file", f, f.name);
      const r = await api.form("/api/admin/asset-reconcile/preview", fd);
      const s: Record<string, boolean> = {};
      r.items.forEach((it: any) => it.actions.forEach((a: any) => { s[a.key] = a.default !== false; }));
      setRep(r); setSel(s); setCat(r.summary.MOVE.count ? "MOVE" : r.summary.NEW.count ? "NEW" : "NEW_UNRESOLVED");
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const chosen = Object.entries(sel).filter(([, v]) => v).map(([k]) => k);
  const rows = useMemo(() => (rep?.items || []).filter((i: any) => i.category_code === cat || (cat === "ACTIONS" && i.actions.length)), [rep, cat]);
  const apply = async () => {
    if (!rep || !chosen.length) return;
    if (!window.confirm(`선택한 조치 ${chosen.length}건을 DB 에 반영합니다.\n정정 요청 이력과 감사 기록이 남고, 반영 직전 DB 값이 미리보기와 다르면 그 행은 반영하지 않습니다. 계속할까요?`)) return;
    setBusy(true);
    try { setResult(await api.post("/api/admin/asset-reconcile/apply", { token: rep.token, keys: chosen })); toast("반영 완료"); }
    catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  return (
    <>
      <div className="head"><div><h1>자산 대장 대조</h1>
        <p>고객지원부 자산 대장(Excel)을 올리면 S/N 기준으로 DB 장비와 비교합니다. 비교는 읽기 전용이고, 고른 조치만 정정 요청 이력으로 반영합니다. 장비·거래처를 지우거나 거래처를 자동으로 만들지 않습니다.</p></div>
        <label className="btn pri">{busy ? "처리 중…" : "대장 파일 올리기"}<input type="file" accept=".xlsx" hidden disabled={busy} onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} /></label></div>
      {rep && <>
        <section className="panel"><header><h2>대조 결과 · {rep.filename} ({rep.sheet} 시트 {rep.rows}행)</h2></header>
          <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
            <button className={`chip${cat === "ACTIONS" ? " on" : ""}`} onClick={() => setCat("ACTIONS")}>조치 가능 전체 {rep.items.filter((i: any) => i.actions.length).length}</button>
            {ORDER.map((k) => <button key={k} className={`chip${cat === k ? " on" : ""}`} onClick={() => setCat(k)}>{rep.summary[k].label} {rep.summary[k].count}</button>)}
          </div>
          <p className="note">모델명 차이 {rep.model_diff}건(기본 해제) · 도입 형태(임대/판매) 차이 {rep.acquisition_diff}건 · 대장에 없는 DB 장비 {rep.db_only.count}건(삭제 안 함)</p>
          <div className="row" style={{ gap: 6 }}>
            <button className="btn sm" onClick={() => { const s = { ...sel }; rows.forEach((i: any) => i.actions.forEach((a: any) => { s[a.key] = true; })); setSel(s); }}>이 목록 조치 모두 선택</button>
            <button className="btn sm" onClick={() => { const s = { ...sel }; rows.forEach((i: any) => i.actions.forEach((a: any) => { s[a.key] = false; })); setSel(s); }}>이 목록 선택 해제</button>
            <button className="btn sm pri" disabled={busy || !chosen.length} onClick={apply}>선택 {chosen.length}건 DB 반영</button>
          </div>
          <div className="tbl" style={{ maxHeight: "60vh", overflow: "auto", marginTop: 8 }}><table><thead><tr><th>행</th><th>S/N</th><th>모델(대장)</th><th>현위치(대장)</th><th>DB 현재</th><th>조치</th></tr></thead><tbody>
            {rows.slice(0, 1000).map((i: any) => <tr key={i.row}><td>{i.row}</td><td>{i.sn_raw || <span className="note">없음</span>}{i.sn_issue && <div className="note">⚠ {i.sn_issue}</div>}</td><td>{i.model_raw}<div className="note">{i.category} · {i.note}</div></td>
              <td>{i.location}{i.location_match && i.location_match.status !== "OK" && <div className="note">{i.location_match.status === "AMBIGUOUS" ? `동명 후보: ${i.location_match.candidates.join(", ")}` : i.location_match.status === "FUZZY" ? `유사 이름: ${i.location_match.candidates.join(", ")} (자동 반영 안 함)` : i.location_match.status === "OWN_SITE" ? "자사 보관" : "DB 거래처 없음"}</div>}</td>
              <td>{i.device_id ? <>{i.db_customer}<div className="note">{i.db_model} · {i.db_status}{i.db_acquisition ? ` · ${i.db_acquisition}` : ""}</div></> : <span className="note">DB 에 없음</span>}</td>
              <td>{i.actions.length ? i.actions.map((a: any) => <label key={a.key} className="tg" style={{ display: "block" }}><input type="checkbox" checked={!!sel[a.key]} onChange={(e) => setSel({ ...sel, [a.key]: e.target.checked })} /> {a.label}</label>) : <span className="note">—</span>}</td></tr>)}
          </tbody></table>{rows.length > 1000 && <div className="note">앞 1000행만 표시</div>}</div>
        </section>
        {rep.unresolved_locations.length > 0 && <section className="panel"><header><h2>DB 에서 찾지 못한 현위치(거래처 먼저 등록·정정 필요)</h2></header>
          <p className="note">거래처는 자동으로 만들지 않습니다. 실제 거래처면 거래처를 등록(또는 별칭 정정)한 뒤 다시 대조하세요.</p>
          {rep.unresolved_locations.map(([n, c]: [string, number]) => <div className="src" key={n}>{n} · {c}대</div>)}</section>}
        <section className="panel"><header><h2>대장에 없는 DB 장비 {rep.db_only.count}건</h2></header><p className="note">{rep.db_only.note}</p>
          <div className="tbl" style={{ maxHeight: "40vh", overflow: "auto" }}><table><thead><tr><th>S/N</th><th>모델</th><th>거래처</th><th>상태</th></tr></thead><tbody>
            {rep.db_only.items.map((d: any) => <tr key={d.device_id}><td>{d.sn}</td><td>{d.model}</td><td>{d.customer}</td><td>{d.status}</td></tr>)}</tbody></table></div></section>
      </>}
      {result && <section className="panel"><header><h2>반영 결과 · 성공 {result.applied}건</h2></header>
        {result.results.filter((r: any) => r.status !== "APPLIED").map((r: any) => <div className="src" key={r.key}>{r.key} · {r.status} · {r.reason}</div>)}
        <p className="note">반영 내역은 '정보 정정 요청' 화면에서 MC 번호로 확인할 수 있습니다.</p></section>}
    </>
  );
}
