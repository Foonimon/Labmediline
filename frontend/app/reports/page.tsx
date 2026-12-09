"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { qs } from "@/lib/api";
import { Guard, Pager, Pill, SqlBadge, useApi } from "@/components/ui";
import { CustomerPicker, CustomerSel, DevicePicker, DeviceSel } from "@/components/Pickers";

export default function Reports() {
  const [tab, setTab] = useState("sr");
  const [f, setF] = useState<Record<string, string>>({});
  const [page, setPage] = useState(1);
  useEffect(() => {
    const p = new URLSearchParams(location.search);
    if (p.get("tab")) setTab(p.get("tab")!);
    const init: Record<string, string> = {};
    ["device_id", "customer_id"].forEach((k) => p.get(k) && (init[k] = p.get(k)!));
    setF(init);
  }, []);
  // A33 §15: 전체 거래처·장비 목록을 내려받지 않고 서버 검색형 선택 사용
  const [cust, setCust] = useState<CustomerSel>(null);
  const [dev, setDev] = useState<DeviceSel>(null);
  useEffect(() => {
    if (f.customer_id && !cust) setCust({ customer_id: f.customer_id, label: "선택된 거래처" });
    if (f.device_id && !dev) setDev({ device_id: f.device_id, customer_id: f.customer_id || "", label: "선택된 장비" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f.customer_id, f.device_id]);
  const path = tab === "sr" ? "/api/reports" : tab === "qc" ? "/api/qc" : "/api/cal";
  const q = useApi<any>(path + qs({ ...f, page, page_size: 20 }));
  const set = (k: string, v: string) => { setF({ ...f, [k]: v }); setPage(1); };
  return (
    <>
      <div className="head"><div><h1>서비스리포트·QC·Cal</h1><p>승인 정본 전체 조회 · 필터·총건수·페이지네이션 · 미승인 후보는 표시되지 않음</p></div><div className="row"><Link href="/direct-records" className="btn pri">직원 등록 자료·업로드</Link><SqlBadge /></div></div>
      <div className="tabs" role="tablist">
        {[["sr", "서비스리포트"], ["qc", "QC 결과"], ["cal", "Calibration"]].map(([k, l]) => <button key={k} role="tab" className={tab === k ? "on" : ""} aria-selected={tab === k} onClick={() => { setTab(k); setPage(1); }}>{l}</button>)}
      </div>
      <section className="panel">
        <div className="row">
          <CustomerPicker value={cust} onChange={(v) => { setCust(v); setF((x) => { const n = { ...x }; if (v) n.customer_id = v.customer_id; else delete n.customer_id; return n; }); setPage(1); }} />
          <DevicePicker value={dev} customerId={cust?.customer_id} includeInactive
            onChange={(v) => { setDev(v); setF((x) => { const n = { ...x }; if (v) n.device_id = v.device_id; else delete n.device_id; return n; }); setPage(1); }} />
          {tab === "qc" && <select className="input" aria-label="항목" value={f.analyte || ""} onChange={(e) => set("analyte", e.target.value)}><option value="">전체 항목</option>{q.data?.analytes?.map((a: string) => <option key={a}>{a}</option>)}</select>}
          <label className="note" htmlFor="df">기간</label><input id="df" className="input" type="date" value={f.date_from || ""} onChange={(e) => set("date_from", e.target.value)} />
          <span className="note">~</span><input aria-label="기간 끝" className="input" type="date" value={f.date_to || ""} onChange={(e) => set("date_to", e.target.value)} />
          {tab === "sr" && <input className="input" placeholder="증상·조치·원인 검색" aria-label="키워드" value={f.q || ""} onChange={(e) => set("q", e.target.value)} />}
          {tab === "qc" && <a className="btn" href={"/api/qc/export.csv" + qs(f)}>CSV 내보내기</a>}
        </div>
        <Guard q={q}>{(d) => (
          <>
            {d.total_count === 0 ? <div className="state">조건에 맞는 승인 기록이 없습니다 (자료 없음).</div> : tab === "sr" ? (
              <div className="tbl"><table><thead><tr><th>코드</th><th>방문일</th><th>거래처</th><th>장비</th><th>증상</th><th>조치 / 결과</th><th>출처</th></tr></thead><tbody>
                {d.items.map((r: any) => (
                  <tr key={r.report_id} className="click" onClick={() => (location.href = `/reports/${r.report_id}`)}>
                    <td className="mono">{r.code}</td><td className="num">{r.occurred_at}</td><td>{r.customer_name}<div className="note">{r.customer_region}</div></td>
                    <td>{r.device_model ? <>{r.device_model}<div className="note mono">{r.serial_no}</div></> : <span className="muted">미확정</span>}</td>
                    <td>{r.symptom || <span className="muted">미기재</span>}</td><td>{r.action || "—"}<div className="note">{r.outcome || "결과 미기재"}</div></td>
                    <td>{r.source_type === "CHAT" ? <Pill kind="p-warn">채팅·직원 보고</Pill> : <Pill kind="p-ink">원본 문서</Pill>}</td></tr>
                ))}
              </tbody></table></div>
            ) : tab === "qc" ? (
              <div className="tbl"><table><thead><tr><th>측정일</th><th>거래처·장비</th><th>항목</th><th>Level</th><th>Lot</th><th className="r">측정값</th><th>단위</th><th>기준 범위</th><th>출처</th></tr></thead><tbody>
                {d.items.map((r: any) => (
                  <tr key={r.qc_id}><td className="num">{r.measured_at}</td><td>{r.customer_name}<div className="note mono">{r.device_model} {r.serial_no}</div></td><td>{r.analyte}</td><td>{r.level || "—"}</td><td className="mono">{r.lot || "—"}</td>
                    <td className="r">{r.value_raw}</td><td>{r.unit || "—"}</td><td className="note">{r.reference_low != null ? `${r.reference_low}~${r.reference_high}` : "원문 기준 없음"}</td>
                    <td>{r.report_id ? <Link className="tag" href={`/reports/${r.report_id}`}>{r.report_code}</Link> : <span className="tag">Excel {r.source_row ? `R${r.source_row}` : ""}</span>}{r.report_revised && <span className="note" style={{ color: "var(--bad)" }} title="원 리포트가 정본 개정됨 — QC 행 재확인 필요"> 개정됨</span>}</td></tr>
                ))}
              </tbody></table></div>
            ) : (
              <div className="tbl"><table><thead><tr><th>수행일</th><th>거래처·장비</th><th>항목</th><th>Lot</th><th>결과</th><th>출처</th></tr></thead><tbody>
                {d.items.map((r: any) => (
                  <tr key={r.cal_id}><td className="num">{r.performed_at}</td><td>{r.customer_name}<div className="note mono">{r.device_model} {r.serial_no}</div></td><td>{r.analyte}</td><td className="mono">{r.lot || "—"}</td><td>{r.result}</td>
                    <td>{r.report_id ? <Link className="tag" href={`/reports/${r.report_id}`}>{r.report_code}</Link> : <span className="tag">Excel</span>}</td></tr>
                ))}
              </tbody></table></div>
            )}
            <Pager page={d.page} pages={d.pages} total={d.total_count} onPage={setPage} />
          </>
        )}</Guard>
      </section>
    </>
  );
}
