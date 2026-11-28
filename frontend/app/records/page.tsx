"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { errMsg, Guard, SqlBadge, St, useApi, useToast } from "@/components/ui";

export default function Records() {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const list = useApi<any>(`/api/customers${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  const cid = sel || list.data?.items?.[0]?.customer_id || null;
  const det = useApi<any>(cid ? `/api/customers/${cid}` : null);
  const master = useApi<any>(cid ? `/api/integration/master/customers/${cid}` : null);
  const toast = useToast();
  const ask = (target_type: "CUSTOMER" | "DEVICE", target_id: string | null, kind = "UPDATE") =>
    api.post("/api/master-changes", { kind, target_type, target_id, changes: kind === "CREATE" && cid ? { customer_id: cid } : {} })
      .then((r) => (location.href = `/changes?id=${r.request_id}`)).catch((e) => toast(errMsg(e), true));
  return (
    <>
      <div className="head"><div><h1>거래처·장비 이력</h1><p>승인 정본만 표시 · 접근 권한 범위 내 거래처 · 거래처 Master 는 고객사 등록 자료 기준</p>
          <div className="note mc-banner">거래처·장비 정보는 <b>초안</b>(2026-02-06 작성)입니다. 틀린 정보는 채팅에서 “다온의원 LX7180-02 시리얼 잘못됐어, 실제는 ○○야”처럼 말하거나 아래 <b>정정 요청</b> 버튼으로 고칠 수 있습니다(관리자 승인 후 반영, 이전 값 보존).</div></div>
        <div className="row"><input className="input" placeholder="거래처·별칭·지역 검색" aria-label="거래처 검색" value={q} onChange={(e) => setQ(e.target.value)} /></div></div>
      <div className="split" style={{ gridTemplateColumns: "minmax(0,.8fr) minmax(0,1.6fr)" }}>
        <section className="panel"><header><h2>거래처</h2><SqlBadge /></header>
          <Guard q={list}>{(d) => d.items.length === 0 ? <div className="state">해당 거래처가 없습니다(또는 접근 권한 없음).</div> : (
            <div className="tbl"><table><thead><tr><th>거래처</th><th className="r">장비</th><th className="r">리포트</th><th>최근 방문</th></tr></thead><tbody>
              {d.items.map((c: any) => (
                <tr key={c.customer_id} className="click" onClick={() => setSel(c.customer_id)} style={c.customer_id === cid ? { outline: "2px solid var(--ink)" } : undefined}>
                  <td><b>{c.canonical_name}</b><div className="note">{c.region} · {c.aliases.filter((a: string) => a !== c.canonical_name).join(", ")}</div></td>
                  <td className="r">{c.device_count}</td><td className="r">{c.report_count}</td><td className="num">{c.last_visit || "—"}</td></tr>
              ))}
            </tbody></table></div>)}</Guard>
        </section>
        <section className="panel">
          {!cid ? <div className="state">거래처를 선택하세요.</div> : (
            <Guard q={det}>{(d) => (
              <>
                <header><h2>{d.customer.canonical_name} <span className="muted" style={{ fontWeight: 400 }}>{d.customer.region} · {master.data?.customer.code}</span></h2>
                  <div className="row"><button className="btn sm" onClick={() => ask("CUSTOMER", d.customer.customer_id)}>거래처 정보 정정</button><button className="btn sm" onClick={() => ask("DEVICE", null, "CREATE")}>장비 추가 요청</button><SqlBadge /></div></header>
                <div className="note">별칭: {d.customer.aliases.join(" · ") || "—"} {master.data?.name_history?.length > 0 && `· 명칭 변경: ${master.data.name_history.map((n: any) => `${n.old_name} → ${n.new_name}${n.changed_on ? ` (${n.changed_on})` : ""}`).join(", ")}`}</div>
                <div className="tbl"><table><thead><tr><th>장비 ID</th><th>모델 (제조사)</th><th>시리얼</th><th>상태</th><th className="r">QC</th><th className="r">Cal</th><th></th></tr></thead><tbody>
                  {d.devices.map((v: any) => {
                    const m = master.data?.devices?.find((x: any) => x.device_id === v.device_id);
                    return (
                      <tr key={v.device_id}><td className="mono">{m?.code || "—"}</td><td>{v.model} <span className="muted">{m?.manufacturer || ""}</span></td><td className="mono">{v.serial_no}</td><td><St s={v.status === "ACTIVE" ? "OK" : v.status} /></td>
                        <td className="r">{v.qc_count}</td><td className="r">{v.cal_count}</td><td><div className="row"><Link className="btn sm" href={`/reports?tab=qc&device_id=${v.device_id}`}>QC·Cal</Link><button className="btn sm" onClick={() => ask("DEVICE", v.device_id)}>정정 요청</button></div></td></tr>
                    );
                  })}
                  {d.devices.length === 0 && <tr><td colSpan={7} className="muted">등록 장비 없음</td></tr>}
                </tbody></table></div>
                {master.data?.device_events?.length > 0 && (
                  <div className="note">장비 이전·교체·폐기: {master.data.device_events.map((e: any) => `${e.event_date} ${e.serial_no} ${e.event_type}`).join(" · ")}</div>
                )}
                <h3>업무 타임라인</h3>
                {d.timeline.length === 0 ? <div className="state">승인된 서비스 이력이 없습니다.</div> : (
                  <div className="timeline">
                    {d.timeline.map((r: any) => (
                      <div key={r.report_id} className="ev"><span className="d">{r.occurred_at}</span><span className="ln" />
                        <div className="b"><Link href={`/reports/${r.report_id}`}><b>{r.code}</b></Link> {r.device_model ? `${r.device_model} ${r.serial_no}` : "장비 미확정"} — {r.symptom || "증상 미기재"}
                          <div className="note">조치: {r.action || "미기재"} · 결과: {r.outcome || "미기재"} · 출처 {r.source_type === "CHAT" ? "채팅(직원 보고)" : "원본 문서"}</div></div></div>
                    ))}
                  </div>
                )}
              </>
            )}</Guard>
          )}
        </section>
      </div>
    </>
  );
}
