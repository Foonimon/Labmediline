"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useMe } from "@/components/Shell";
import { errMsg, Guard, Pager, Pill, SqlBadge, St, useApi, useToast } from "@/components/ui";

const LIMIT = 30;

export default function Records() {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const list = useApi<any>("/api/customers");  // 한 번만 불러오고 검색은 화면에서 즉시 좁힘
  const key = (s: string) => (s || "").toLowerCase().replace(/[\s()\[\]*·.,_\-]/g, "");
  const shown = useMemo(() => {
    const items: any[] = list.data?.items || [];
    const k = key(q);
    const hit = k ? items.filter((c) => key(c.canonical_name).includes(k) || key(c.region).includes(k) || c.aliases.some((a: string) => key(a).includes(k))) : items;
    return { total: hit.length, rows: hit.slice(0, LIMIT) };
  }, [list.data, q]);
  const cid = sel || shown.rows[0]?.customer_id || null;
  const det = useApi<any>(cid ? `/api/customers/${cid}` : null);
  const master = useApi<any>(cid ? `/api/integration/master/customers/${cid}` : null);
  const [sp, setSp] = useState(1);
  const [note, setNote] = useState("");
  const sales = useApi<any>(cid ? `/api/customers/${cid}/sales?page_size=15&page=${sp}` : null);
  const toast = useToast();
  const admin = useMe()?.role === "ADMIN";
  const ask = (target_type: "CUSTOMER" | "DEVICE", target_id: string | null, kind = "UPDATE") =>
    api.post("/api/master-changes", { kind, target_type, target_id, changes: kind === "CREATE" && cid ? { customer_id: cid } : {} })
      .then((r) => (location.href = `/changes?id=${r.request_id}`)).catch((e) => toast(errMsg(e), true));
  return (
    <>
      <div className="head"><div><h1>거래처·장비 이력</h1><p>승인 정본만 표시 · 접근 권한 범위 내 거래처 · 거래처 Master 는 고객사 등록 자료 기준</p>
          <div className="note mc-banner">거래처·장비 정보는 <b>초안</b>(2026-02-06 작성)입니다. 틀린 정보는 채팅에서 “다온의원 LX7180-02 시리얼 잘못됐어, 실제는 ○○야”처럼 말하거나 아래 <b>거래처 편집</b>·<b>새 장비 등록</b> 버튼으로 모든 직원이 바로 고칠 수 있습니다(이전 값·변경자 이력 보존, Hermes 가 Owner 에게 변경 보고).</div></div>
        </div>
      <div className="split" style={{ gridTemplateColumns: "minmax(0,.8fr) minmax(0,1.6fr)" }}>
        <section className="panel"><header><h2>거래처</h2><button className="btn sm" onClick={() => ask("CUSTOMER", null, "CREATE")} title="중복 검사 후 바로 등록(관리자 사전 승인 없음)">＋ 새 거래처 등록</button><SqlBadge /></header>
          <input className="input" style={{ width: "100%" }} autoFocus placeholder="거래처명·별칭·지역 입력 (예: 본베스트, 삼성바른)" aria-label="거래처 검색" value={q}
            onChange={(e) => { setQ(e.target.value); setSel(null); }} />
          <Guard q={list}>{(d) => d.items.length === 0 ? <div className="state">등록된 거래처가 없습니다(또는 접근 권한 없음).</div> : shown.total === 0 ? <div className="state">“{q}”와 맞는 거래처가 없습니다.</div> : (
            <>
              <div className="note" style={{ margin: "6px 0" }}>{q ? `검색 결과 ${shown.total}곳` : `전체 ${d.items.length}곳`}{shown.total > LIMIT ? ` · 상위 ${LIMIT}곳 표시 — 검색어를 더 입력하세요` : ""}</div>
              <div className="tbl" style={{ maxHeight: "60vh", overflow: "auto" }}><table><thead><tr><th>거래처</th><th className="r">장비</th><th className="r">리포트</th><th>최근 방문</th></tr></thead><tbody>
                {shown.rows.map((c: any) => {
                  const other = c.aliases.filter((a: string) => a !== c.canonical_name);
                  return (
                    <tr key={c.customer_id} className="click" onClick={() => { setSel(c.customer_id); setSp(1); }} style={c.customer_id === cid ? { outline: "2px solid var(--ink)" } : undefined}>
                      <td><b>{c.canonical_name}</b>{(c.region || other.length > 0) && <div className="note">{[c.region, other.slice(0, 2).join(", ")].filter(Boolean).join(" · ")}</div>}</td>
                      <td className="r">{c.device_count}</td><td className="r">{c.report_count}</td><td className="num">{c.last_visit || "—"}</td></tr>
                  );
                })}
              </tbody></table></div>
            </>)}</Guard>
        </section>
        <section className="panel">
          {!cid ? <div className="state">거래처를 선택하세요.</div> : (
            <Guard q={det}>{(d) => (
              <>
                <header><h2>{d.customer.canonical_name} <span className="muted" style={{ fontWeight: 400 }}>{d.customer.region} · {master.data?.customer.code}</span></h2>
                  <div className="row"><button className="btn sm" onClick={() => ask("CUSTOMER", d.customer.customer_id)}>거래처 편집</button><button className="btn sm" onClick={() => ask("DEVICE", null, "CREATE")}>새 장비 등록</button><a className="btn sm" href="/api/devices/source-check.csv" title="원본 장비구분·장비명 불일치 장비 전체 목록(엑셀)">원본 확인 목록</a><SqlBadge /></div></header>
                <LocationRow c={d.customer} reload={det.reload} />
                <div className="note">별칭: {d.customer.aliases.join(" · ") || "—"} {master.data?.name_history?.length > 0 && `· 명칭 변경: ${master.data.name_history.map((n: any) => `${n.old_name} → ${n.new_name}${n.changed_on ? ` (${n.changed_on})` : ""}`).join(", ")}`}</div>
                <div className="tbl"><table><thead><tr><th>장비 ID</th><th>모델 (제조사)</th><th>시리얼</th><th>상태</th><th className="r">QC</th><th className="r">Cal</th><th></th></tr></thead><tbody>
                  {d.devices.map((v: any) => {
                    const m = master.data?.devices?.find((x: any) => x.device_id === v.device_id);
                    return (
                      <tr key={v.device_id}><td className="mono">{m?.code || "—"}</td><td>{v.model} <span className="muted">{m?.manufacturer || ""}</span>
                        {v.source_check && <div><Pill kind="p-warn" title={v.source_check.message}>원본 확인 필요 · 장비구분 '{v.source_check.category}'</Pill></div>}</td><td className="mono">{v.serial_no}</td><td><St s={v.status === "ACTIVE" ? "OK" : v.status} /></td>
                        <td className="r">{v.qc_count}</td><td className="r">{v.cal_count}</td><td><div className="row"><Link className="btn sm" href={`/reports?tab=qc&device_id=${v.device_id}`}>QC·Cal</Link><button className="btn sm" onClick={() => ask("DEVICE", v.device_id)}>{admin ? "편집" : "정정 요청"}</button></div></td></tr>
                    );
                  })}
                  {d.devices.length === 0 && <tr><td colSpan={7} className="muted">등록 장비 없음</td></tr>}
                </tbody></table></div>
                <h3>특이사항 <span className="muted" style={{ fontWeight: 400, fontSize: 13 }}>공용 · 직원 기록(검증 정본 아님) · 채팅 “기억해: ○○병원은 …” 로도 저장</span></h3>
                {(d.notes || []).map((n: any) => (
                  <div key={n.note_id} className="row" style={{ justifyContent: "space-between" }}><span>· {n.content} <span className="note">— {n.author} · {n.created_at.slice(0, 10)}</span></span>
                    {(n.mine || admin) && <button className="btn sm" onClick={() => api.del(`/api/customers/${cid}/notes/${n.note_id}`).then(() => det.reload()).catch((e) => toast(errMsg(e), true))}>삭제</button>}</div>))}
                <div className="row"><input className="input" style={{ flex: 1 }} aria-label="특이사항 추가" placeholder="특이사항 추가 (예: 오전 방문 선호, 주차는 지하 2층)" value={note} onChange={(e) => setNote(e.target.value)} />
                  <button className="btn sm" disabled={!note.trim()} onClick={() => api.post(`/api/customers/${cid}/notes`, { content: note }).then(() => { setNote(""); det.reload(); }).catch((e) => toast(errMsg(e), true))}>추가</button></div>
                {master.data?.device_events?.length > 0 && (
                  <div className="note">장비 이전·교체·폐기: {master.data.device_events.map((e: any) => `${e.event_date} ${e.serial_no} ${e.event_type}`).join(" · ")}</div>
                )}
                {sales.data?.total_count > 0 && (
                  <>
                    <h3>매출 품목 <span className="muted" style={{ fontWeight: 400, fontSize: 13 }}>참고 자료 · 검증·승인 대상 아님 · {sales.data.summary.from} ~ {sales.data.summary.to} · {sales.data.total_count}건 · 공급가액 {Number(sales.data.summary.supply_amount || 0).toLocaleString()}원</span></h3>
                    <div className="tbl"><table><thead><tr><th>매출일</th><th>제품명</th><th>규격</th><th className="r">수량</th><th className="r">공급가액</th><th>제조번호</th><th>구분(추정)</th></tr></thead><tbody>
                      {sales.data.items.map((s: any, i: number) => (
                        <tr key={i}><td className="num">{s.sale_date}</td><td>{s.product_name}</td><td className="note">{s.spec}</td><td className="r">{s.quantity}</td>
                          <td className="r">{s.supply_amount != null ? Number(s.supply_amount).toLocaleString() : "—"}</td><td className="mono note">{s.lot_no || ""}</td><td className="note">{s.category}</td></tr>
                      ))}
                    </tbody></table></div>
                    <Pager page={sales.data.page} pages={sales.data.pages} total={sales.data.total_count} onPage={setSp} />
                  </>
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


/** 거래처 위치(v2.4 엔지니어 배정 추천 거리 계산용) — 지도 앱에서 확인한 '위도, 경도'를 붙여 넣는다. 주소로 좌표를 추정하지 않는다. */
function LocationRow({ c, reload }: { c: any; reload: () => void }) {
  const toast = useToast();
  const [edit, setEdit] = useState(false);
  const [v, setV] = useState("");
  const [near, setNear] = useState<any>(null);
  const findNear = () => api.get<any>(`/api/customers/${c.customer_id}/nearby-same-model`).then(setNear).catch((e) => toast(errMsg(e)));
  const save = async () => {
    const m = v.match(/(-?\d+(?:\.\d+)?)\s*[,\s]\s*(-?\d+(?:\.\d+)?)/);
    if (!m) { toast("'37.5665, 126.9780' 형식으로 넣어 주세요"); return; }
    try { await api.put(`/api/customers/${c.customer_id}/location`, { lat: Number(m[1]), lng: Number(m[2]) }); toast("위치를 저장했습니다"); setEdit(false); reload(); }
    catch (e) { toast(errMsg(e)); }
  };
  return <div className="note row" style={{ gap: 6, alignItems: "center", flexWrap: "wrap" }}>
    📍 위치: {c.location ? `${c.location.lat}, ${c.location.lng}` : "미입력(배정 추천 거리 계산에 필요)"}
    {!edit ? <button className="btn sm ghost" onClick={() => { setV(c.location ? `${c.location.lat}, ${c.location.lng}` : ""); setEdit(true); }}>{c.location ? "수정" : "입력"}</button> : <>
      <input className="input" style={{ maxWidth: 220 }} placeholder="위도, 경도 (지도 앱에서 복사)" value={v} onChange={(e) => setV(e.target.value)} />
      <button className="btn sm pri" onClick={save}>저장</button><button className="btn sm ghost" onClick={() => setEdit(false)}>취소</button></>}
    <button className="btn sm ghost" onClick={findNear} title="같은 모델 장비를 쓰는 가까운 거래처(직선거리 추정)">같은 모델 가까운 거래처</button>
    {near && <div style={{ flexBasis: "100%" }}>{near.items?.length ? near.items.map((x: any) => <div key={x.customer_id}>· {x.customer} — {x.km}km·약 {x.minutes}분 ({x.models.join(", ")})</div>)
      : <span>{near.note}</span>}{near.without_location ? <div>좌표 없는 같은 모델 거래처 {near.without_location}곳(거리 계산 안 함)</div> : null}</div>}
  </div>;
}
