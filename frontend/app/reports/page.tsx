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
  // Owner 2026-12-09: 휴대폰에서 필터가 화면을 다 차지 → 검색 한 줄 + 필터 접기, 목록은 카드
  const [showF, setShowF] = useState(false);
  const nF = [cust, dev, f.date_from, f.date_to, tab === "qc" ? f.analyte : null].filter(Boolean).length;
  const clearAll = () => { setCust(null); setDev(null); setF((x) => { const n = { ...x }; ["customer_id", "device_id", "date_from", "date_to", "analyte"].forEach((k) => delete n[k]); return n; }); setPage(1); };
  const outcomeTag = (o?: string) => !o ? null : /RESOLVED|해결|정상/i.test(o) && !/미해결|UNRESOLVED/i.test(o) ? <span className="rc-ok">해결</span> : /UNRESOLVED|미해결/i.test(o) ? <span className="rc-bad">미해결</span> : null;
  return (
    <>
      <div className="rp-head">
        <h1>서비스리포트·QC</h1>
        <Link href="/direct-records" className="btn sm">업로드</Link>
        <span className="rp-wide"><SqlBadge /></span>
      </div>
      <p className="note rp-wide" style={{ marginTop: -4 }}>승인된 기록만 보입니다. 검수 전 후보는 &lsquo;직원 등록 업무 자료&rsquo;에 있습니다.</p>
      <div className="tabs rp-tabs" role="tablist">
        {[["sr", "서비스리포트"], ["qc", "QC 결과"], ["cal", "Calibration"]].map(([k, l]) => <button key={k} role="tab" className={tab === k ? "on" : ""} aria-selected={tab === k} onClick={() => { setTab(k); setPage(1); }}>{l}</button>)}
      </div>
      <section className="panel rp-panel">
        <div className="rp-search">
          {tab === "sr" ? <input className="input" type="search" placeholder="증상·조치·원인 검색" aria-label="키워드" value={f.q || ""} onChange={(e) => set("q", e.target.value)} />
            : <span className="note" style={{ flex: 1 }}>{tab === "qc" ? "QC 측정 결과" : "Calibration 수행 기록"}</span>}
          <button type="button" className={`btn${nF ? " pri" : ""}`} aria-expanded={showF} onClick={() => setShowF(!showF)}>필터{nF ? ` ${nF}` : ""}</button>
          <Link href="/direct-records" className="btn rp-narrow" aria-label="업로드">업로드</Link>
          {tab === "qc" && <a className="btn rp-wide" href={"/api/qc/export.csv" + qs(f)}>CSV</a>}
        </div>
        {nF > 0 && !showF && <div className="rp-chips">
          {cust && <span className="chip">{cust.label}</span>}{dev && <span className="chip">{dev.label}</span>}
          {(f.date_from || f.date_to) && <span className="chip">{f.date_from || "처음"} ~ {f.date_to || "오늘"}</span>}
          {tab === "qc" && f.analyte && <span className="chip">{f.analyte}</span>}
          <button type="button" className="btn sm" onClick={clearAll}>필터 지우기</button></div>}
        {showF && <div className="rp-filters">
          <CustomerPicker value={cust} onChange={(v) => { setCust(v); setF((x) => { const n = { ...x }; if (v) n.customer_id = v.customer_id; else delete n.customer_id; return n; }); setPage(1); }} />
          <DevicePicker value={dev} customerId={cust?.customer_id} includeInactive
            onChange={(v) => { setDev(v); setF((x) => { const n = { ...x }; if (v) n.device_id = v.device_id; else delete n.device_id; return n; }); setPage(1); }} />
          {tab === "qc" && <select className="input" aria-label="항목" value={f.analyte || ""} onChange={(e) => set("analyte", e.target.value)}><option value="">전체 항목</option>{q.data?.analytes?.map((a: string) => <option key={a}>{a}</option>)}</select>}
          <div className="rp-dates"><input aria-label="기간 시작" className="input" type="date" value={f.date_from || ""} onChange={(e) => set("date_from", e.target.value)} />
            <span className="note">~</span><input aria-label="기간 끝" className="input" type="date" value={f.date_to || ""} onChange={(e) => set("date_to", e.target.value)} /></div>
          <div className="row"><button type="button" className="btn sm pri" onClick={() => setShowF(false)}>적용</button>{nF > 0 && <button type="button" className="btn sm" onClick={clearAll}>지우기</button>}</div>
        </div>}
        <Guard q={q}>{(d) => (
          <>
            {d.total_count === 0 ? <div className="state">조건에 맞는 승인 기록이 없습니다.{nF ? " 필터를 줄여 보세요." : ""}</div> : tab === "sr" ? (
              <>
              <ul className="rcards">{d.items.map((r: any) => (
                <li key={r.report_id}><Link href={`/reports/${r.report_id}`} className="rcard">
                  <div className="rc-top"><b>{r.customer_name || "거래처 미확정"}</b><span className="num">{r.occurred_at}</span></div>
                  <div className="rc-dev">{r.device_model ? <>{r.device_model} <span className="mono">{r.serial_no}</span></> : "장비 미확정"}</div>
                  {r.symptom && <div className="rc-body">{r.symptom}</div>}
                  <div className="rc-foot"><span className="mono">{r.code}</span>{outcomeTag(r.outcome)}{r.source_type === "CHAT" && <span className="rc-src">직원 보고</span>}</div>
                </Link></li>))}</ul>
              <div className="tbl rp-wide"><table><thead><tr><th>코드</th><th>방문일</th><th>거래처</th><th>장비</th><th>증상</th><th>조치 / 결과</th><th>출처</th></tr></thead><tbody>
                {d.items.map((r: any) => (
                  <tr key={r.report_id} className="click" onClick={() => (location.href = `/reports/${r.report_id}`)}>
                    <td className="mono">{r.code}</td><td className="num">{r.occurred_at}</td><td>{r.customer_name}<div className="note">{r.customer_region}</div></td>
                    <td>{r.device_model ? <>{r.device_model}<div className="note mono">{r.serial_no}</div></> : <span className="muted">미확정</span>}</td>
                    <td>{r.symptom || <span className="muted">미기재</span>}</td><td>{r.action || "—"}<div className="note">{r.outcome || "결과 미기재"}</div></td>
                    <td>{r.source_type === "CHAT" ? <Pill kind="p-warn">채팅·직원 보고</Pill> : <Pill kind="p-ink">원본 문서</Pill>}</td></tr>
                ))}
              </tbody></table></div>
              </>
            ) : tab === "qc" ? (
              <>
              <ul className="rcards">{d.items.map((r: any) => (
                <li key={r.qc_id}><div className="rcard">
                  <div className="rc-top"><b>{r.analyte}{r.level ? ` ${r.level}` : ""}</b><span className="rc-val">{r.value_raw} <small>{r.unit || ""}</small></span></div>
                  <div className="rc-dev">{r.customer_name} · {r.device_model} <span className="mono">{r.serial_no}</span></div>
                  <div className="rc-foot"><span className="num">{r.measured_at}</span>{r.lot && <span className="mono">Lot {r.lot}</span>}
                    {r.reference_low != null && <span>기준 {r.reference_low}~{r.reference_high}</span>}{r.report_revised && <span className="rc-bad">개정됨</span>}</div>
                </div></li>))}</ul>
              <div className="tbl rp-wide"><table><thead><tr><th>측정일</th><th>거래처·장비</th><th>항목</th><th>Level</th><th>Lot</th><th className="r">측정값</th><th>단위</th><th>기준 범위</th><th>출처</th></tr></thead><tbody>
                {d.items.map((r: any) => (
                  <tr key={r.qc_id}><td className="num">{r.measured_at}</td><td>{r.customer_name}<div className="note mono">{r.device_model} {r.serial_no}</div></td><td>{r.analyte}</td><td>{r.level || "—"}</td><td className="mono">{r.lot || "—"}</td>
                    <td className="r">{r.value_raw}</td><td>{r.unit || "—"}</td><td className="note">{r.reference_low != null ? `${r.reference_low}~${r.reference_high}` : "원문 기준 없음"}</td>
                    <td>{r.report_id ? <Link className="tag" href={`/reports/${r.report_id}`}>{r.report_code}</Link> : <span className="tag">Excel {r.source_row ? `R${r.source_row}` : ""}</span>}{r.report_revised && <span className="note" style={{ color: "var(--bad)" }} title="원 리포트가 정본 개정됨 — QC 행 재확인 필요"> 개정됨</span>}</td></tr>
                ))}
              </tbody></table></div>
              </>
            ) : (
              <>
              <ul className="rcards">{d.items.map((r: any) => (
                <li key={r.cal_id}><div className="rcard">
                  <div className="rc-top"><b>{r.analyte}</b><span className="num">{r.performed_at}</span></div>
                  <div className="rc-dev">{r.customer_name} · {r.device_model} <span className="mono">{r.serial_no}</span></div>
                  <div className="rc-foot"><span>{r.result}</span>{r.lot && <span className="mono">Lot {r.lot}</span>}</div>
                </div></li>))}</ul>
              <div className="tbl rp-wide"><table><thead><tr><th>수행일</th><th>거래처·장비</th><th>항목</th><th>Lot</th><th>결과</th><th>출처</th></tr></thead><tbody>
                {d.items.map((r: any) => (
                  <tr key={r.cal_id}><td className="num">{r.performed_at}</td><td>{r.customer_name}<div className="note mono">{r.device_model} {r.serial_no}</div></td><td>{r.analyte}</td><td className="mono">{r.lot || "—"}</td><td>{r.result}</td>
                    <td>{r.report_id ? <Link className="tag" href={`/reports/${r.report_id}`}>{r.report_code}</Link> : <span className="tag">Excel</span>}</td></tr>
                ))}
              </tbody></table></div>
              </>
            )}
            <Pager page={d.page} pages={d.pages} total={d.total_count} onPage={setPage} />
          </>
        )}</Guard>
      </section>
    </>
  );
}
