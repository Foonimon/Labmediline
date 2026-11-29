"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { qs } from "@/lib/api";
import { Guard, Pager, Pill, SqlBadge, useApi } from "@/components/ui";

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
  const devices = useApi<any>("/api/devices");
  const customers = useApi<any>("/api/customers");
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
          <select className="input" aria-label="거래처" value={f.customer_id || ""} onChange={(e) => set("customer_id", e.target.value)}>
            <option value="">전체 거래처</option>{customers.data?.items.map((c: any) => <option key={c.customer_id} value={c.customer_id}>{c.canonical_name}{c.region ? ` (${c.region})` : ""}</option>)}
          </select>
          <select className="input" aria-label="장비" value={f.device_id || ""} onChange={(e) => set("device_id", e.target.value)}>
            <option value="">전체 장비</option>{devices.data?.items.filter((d: any) => !f.customer_id || d.customer_id === f.customer_id).map((d: any) => <option key={d.device_id} value={d.device_id}>{d.model} {d.serial_no} · {d.customer_name}</option>)}
          </select>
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
                    <td>{r.report_id ? <Link className="tag" href={`/reports/${r.report_id}`}>{r.report_code}</Link> : <span className="tag">Excel {r.source_row ? `R${r.source_row}` : ""}</span>}</td></tr>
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
