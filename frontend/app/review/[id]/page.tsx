"use client";
import Link from "next/link";
import { use, useEffect, useMemo, useState } from "react";
import { useMe } from "@/components/Shell";
import { api, kst } from "@/lib/api";
import { SourceViewer, type Box } from "@/components/SourceViewer";
import { errMsg, Guard, Pill, RuleBadge, St, useApi, useToast } from "@/components/ui";

const SEV = (s: string) => (s === "CRITICAL" ? "p-bad" : s === "MAJOR" ? "p-warn" : "p-gray");
const ROW_COLS = [["measured_at", "일자"], ["analyte", "항목"], ["level", "Level"], ["lot", "Lot"], ["value", "값"], ["unit", "단위"], ["result", "결과"]];

export default function ReviewDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const toast = useToast();
  const q = useApi<any>(`/api/candidates/${id}`);
  const c = q.data;
  const doc = useApi<any>(c?.document_id && !c?.sheet_name ? `/api/documents/${c.document_id}` : null, [c?.document_id]);
  const opts = useApi<any>(c ? `/api/candidates/${id}/customers` : null);
  const [page, setPage] = useState(1);
  const [focus, setFocus] = useState<string | null>(null);
  const [fe, setFe] = useState<Record<string, { value: string; verified_against_original: boolean }>>({});
  const [re, setRe] = useState<Record<number, any>>({});
  const [reason, setReason] = useState("");
  const [cust, setCust] = useState<string>("");
  const [dev, setDev] = useState<string>("");
  const [decision, setDecision] = useState<string>("");
  const [verdict, setVerdict] = useState("AGREE");
  const [score, setScore] = useState("");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setFe({}); setRe({}); setReason(""); setCust(c?.customer_id || ""); setDev(c?.device_id || ""); setDecision(""); }, [c?.candidate_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const items = c?.latest_case?.items || [];
  const boxes: Box[] = useMemo(() => {
    if (!c) return [];
    const bad = new Set(items.map((i: any) => i.target));
    const out: Box[] = [];
    c.fields.forEach((f: any) => { if (f.bbox && (focus === `field:${f.field_name}` || bad.has(`field:${f.field_name}`))) out.push({ page_no: f.page_no, bbox: f.bbox, bad: bad.has(`field:${f.field_name}`), label: f.field_name }); });
    c.rows.forEach((r: any) => { const t = `${r.kind.toLowerCase()}:${r.row_no}`; if (r.bbox && (focus === t || bad.has(t))) out.push({ page_no: r.page_no, bbox: r.bbox, bad: bad.has(t), label: t }); });
    return out;
  }, [c, focus, items]);

  const editable = c && !["APPROVED", "REJECTED", "SUPERSEDED"].includes(c.status);
  const dirty = Object.keys(fe).length > 0 || Object.keys(re).length > 0 || cust !== (c?.customer_id || "") || dev !== (c?.device_id || "") || !!decision;
  const go = (cid: string) => (location.href = `/review/${cid}`);
  const me = useMe();
  const [custQ, setCustQ] = useState("");
  const force = async (all: boolean) => {
    const why = reason.trim() || "Owner 강제 승인(원본 대조 후 리포트 화면에서 수정)";
    if (!window.confirm(all ? "이 원본의 보완 필요·검증 통과 SR 후보를 모두 Owner 결정으로 승인할까요?\n거래처·방문일을 정할 수 없는 건은 건너뜁니다." : "이 후보를 Owner 결정으로 승인할까요?")) return;
    setBusy(true);
    try {
      const r = await api.post<any>("/api/admin/sr/force-approve", all ? { document_id: c.document_id, reason: why } : { candidate_ids: [c.candidate_id], reason: why });
      const sk = r.skipped as any[];
      toast(`강제 승인 ${r.approved}건` + (sk.length ? ` · 건너뜀 ${sk.length}건: ${[...new Set(sk.map((x) => x.message))].join(" / ")}` : ""), sk.length > 0);
      q.reload();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };

  const revise = async () => {
    if (!reason.trim()) { toast("정정 사유를 입력하세요", true); return; }
    setBusy(true);
    try {
      const body: any = { fields: fe, rows: Object.entries(re).map(([n, v]) => ({ row_no: Number(n), ...v })), reason };
      if (cust !== (c.customer_id || "")) body.customer_id = cust;
      if (dev !== (c.device_id || "")) body.device_id = dev;
      if (decision) body.decision = decision === "CREATE_NEW" ? { action: "CREATE_NEW" } : { action: "LINK_EXISTING", target_customer_id: decision };
      const n = await api.patch(`/api/candidates/${id}`, body);
      toast(`새 후보 v${n.version} 저장 → 재검증: ${n.status}`);
      go(n.candidate_id);
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const action = async (kind: string) => {
    setBusy(true);
    try {
      if (kind === "approve") { const r = await api.post(`/api/candidates/${id}/approve`, { expected_version: c.version }); toast(`승인 완료 ${r.code || r.record_type}`); }
      if (kind === "validate") { await api.post(`/api/candidates/${id}/validate`); toast("재검증 완료"); }
      if (kind === "reject") { if (!reason.trim()) { toast("반려 사유를 입력하세요", true); return; } await api.post(`/api/candidates/${id}/reject`, { reason }); toast("반려됨 (원본·후보는 보존)"); }
      if (kind === "discard") { if (!window.confirm("이 후보를 중복·불필요 항목으로 삭제할까요?\n검수 목록에서 빠지며 '삭제됨' 필터에서 확인할 수 있습니다(원본·이력 보존).")) return; await api.post(`/api/candidates/${id}/discard`, { reason: reason.trim() || "중복 삭제" }); toast("삭제됨 (원본·후보 이력은 보존)"); }
      if (kind === "review") { await api.post(`/api/quality/cases/${c.latest_case.case_id}/reviews`, { verdict, score: score ? Number(score) : null, comment }); toast("관리자 평가 저장 (규칙 점수와 별도 저장)"); }
      q.reload();
    } catch (e) { toast(errMsg(e), true); q.reload(); } finally { setBusy(false); }
  };

  return (
    <Guard q={q} what="후보 불러오는 중">{(c: any) => (
      <>
        <div className="head">
          <div><h1>{c.record_type} 검수 {c.document ? `· ${c.document.filename}` : c.source_type === "CHAT" ? "· 채팅 업무 기록" : ""}</h1>
            <p>{c.document?.code} {c.sheet_name && `· ${c.sheet_name}!R${c.row_no}`} · 후보 v{c.version} · {c.schema_version} · {c.extractor_version} · {kst(c.created_at)}</p></div>
          <div className="row"><St s={c.status} />{c.latest_case && <Pill kind={c.latest_case.blocking ? "p-warn" : "p-ok"}>{c.latest_case.code}</Pill>}{!c.is_latest && <Link className="btn" href={`/review/${c.latest_candidate_id}`}>최신 버전으로</Link>}<Link className="btn" href="/review">대기열</Link></div>
        </div>
        {c.approved_report && <div className="src">승인되어 정본 <Link href={`/reports/${c.approved_report.report_id}`}>{c.approved_report.code}</Link> 로 반영되었습니다.</div>}
        <div className="split" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)" }}>
          <section className="panel"><header><h2>원본</h2></header>
            {c.sheet_name ? (
              <div className="col"><div className="note">Excel/PDF 표 원본 행 — {c.sheet_name}!R{c.row_no}</div>
                <div className="tbl"><table><thead><tr><th>셀</th><th>원본 값</th></tr></thead><tbody>
                  {Object.entries(c.source_cells || {}).map(([k, v]: any) => <tr key={k} style={c.fields.some((f: any) => f.source_ref === k && focus === `field:${f.field_name}`) ? { outline: "2px solid var(--amber)" } : undefined}><td className="mono">{k}</td><td>{v || <span className="muted">(빈칸)</span>}</td></tr>)}
                </tbody></table></div>
                <a className="btn sm" href={`/api/sources/documents/${c.document_id}/original`} target="_blank" rel="noreferrer">원본 파일 열기</a></div>
            ) : c.document_id ? (
              doc.data ? <SourceViewer documentId={c.document_id} pageCount={doc.data.document.page_count || 1} pages={doc.data.pages} boxes={boxes} page={page} onPage={setPage} admin /> : <div className="state">원본 불러오는 중…</div>
            ) : <div className="state">채팅 원문: 검증 사례 상세에서 관련 메시지를 확인하세요. {c.latest_case && <Link href={`/quality/${c.latest_case.case_id}`}>사례 보기</Link>}</div>}
          </section>
          <section className="panel"><header><h2>추출 필드</h2><span className="note">미기재는 비워 둠(null) · 수정 = 새 후보 버전</span></header>
            <div className="tbl fields"><table><thead><tr><th>필드</th><th>값</th><th>위치</th><th className="r">신뢰도</th><th>원본 확인</th></tr></thead><tbody>
              {c.fields.map((f: any) => {
                const bad = items.find((i: any) => i.target === `field:${f.field_name}`);
                const e = fe[f.field_name];
                return (
                  <tr key={f.field_name} onClick={() => { setFocus(`field:${f.field_name}`); if (f.page_no) setPage(f.page_no); }}>
                    <td>{c.field_labels?.[f.field_name] || f.field_name}{c.required_fields?.includes(f.field_name) && " *"}<div className="note">{f.origin === "MANUAL" ? (f.manual_verified ? "관리자 원본 확인" : "수기 정정") : ""}</div></td>
                    <td><input aria-label={f.field_name} disabled={!editable} value={e ? e.value : f.normalized_value ?? ""} placeholder="미기재"
                      style={bad ? { borderColor: bad.severity === "CRITICAL" ? "var(--bad)" : "var(--warn)" } : undefined}
                      onChange={(ev) => setFe({ ...fe, [f.field_name]: { value: ev.target.value, verified_against_original: e?.verified_against_original || false } })} />
                      {f.raw_value && f.raw_value !== f.normalized_value && <div className="note">원문: “{f.raw_value}”</div>}</td>
                    <td className="mono note">{f.source_ref || (f.page_no ? `p${f.page_no}` : "—")}</td><td className="r note">{f.confidence ?? "—"}</td>
                    <td>{e && <label className="note"><input type="checkbox" checked={e.verified_against_original} onChange={(ev) => setFe({ ...fe, [f.field_name]: { ...e, verified_against_original: ev.target.checked } })} /> 확인</label>}</td>
                  </tr>
                );
              })}
            </tbody></table></div>
            {c.origin_compare && (<><h3>처리 버전 비교 (같은 원본 쪽)</h3>
              <div className="note">{Object.values(c.origin_compare.versions).map((v: any) => `${v.label} v${v.version} · ${v.status}`).join("  /  ")} — 불일치 {c.origin_compare.mismatches.filter((m: any) => m.kind === "DIFFERENT").length}건 · 한쪽만 있음 {c.origin_compare.mismatches.filter((m: any) => m.kind === "MISSING").length}건. 원본 쪽 이미지와 대조해 고르세요(자동 선택 없음).</div>
              {c.origin_compare.mismatches.length > 0 && <div className="tbl fields"><table><thead><tr><th>필드</th>{Object.entries(c.origin_compare.versions).map(([o, v]: any) => <th key={o}>{v.label}</th>)}<th></th></tr></thead><tbody>
                {c.origin_compare.mismatches.map((m: any) => (
                  <tr key={m.field} style={m.kind === "DIFFERENT" ? { background: "var(--warn-bg, rgba(255,170,0,.08))" } : undefined}>
                    <td>{c.field_labels?.[m.field] || m.field}<div className="note">{m.kind === "DIFFERENT" ? "값 다름" : "한쪽만 있음"}</div></td>
                    {Object.keys(c.origin_compare.versions).map((o) => <td key={o}>{m.values[o] ?? <span className="muted">(없음)</span>}
                      {editable && m.values[o] && <div><button className="btn sm" onClick={() => setFe({ ...fe, [m.field]: { value: String(m.values[o]), verified_against_original: false } })}>이 값 사용</button></div>}</td>)}
                    <td />
                  </tr>))}
              </tbody></table></div>}</>)}
            {c.rows.length > 0 && (<><h3>QC·Cal 행 (원본 수치)</h3>
              <div className="tbl fields"><table><thead><tr><th>#</th>{ROW_COLS.map(([k, l]) => <th key={k}>{l}</th>)}<th>원본 확인</th></tr></thead><tbody>
                {c.rows.map((r: any) => {
                  const t = `${r.kind.toLowerCase()}:${r.row_no}`;
                  const bad = items.find((i: any) => i.target === t);
                  const e = re[r.row_no] || {};
                  return (
                    <tr key={r.row_no} onClick={() => { setFocus(t); if (r.page_no) setPage(r.page_no); }} style={bad ? { background: bad.severity === "CRITICAL" ? "var(--bad-soft)" : "var(--warn-soft)" } : undefined}>
                      <td className="mono">{r.kind}{r.row_no > 1000 ? r.row_no - 1000 : r.row_no}</td>
                      {ROW_COLS.map(([k]) => <td key={k}><input aria-label={`${t} ${k}`} disabled={!editable} value={e[k] ?? (k === "value" ? r.value_raw ?? "" : r[k] ?? "")} onChange={(ev) => setRe({ ...re, [r.row_no]: { ...e, [k]: ev.target.value } })} /></td>)}
                      <td>{re[r.row_no] && <label className="note"><input type="checkbox" checked={!!e.verified_against_original} onChange={(ev) => setRe({ ...re, [r.row_no]: { ...e, verified_against_original: ev.target.checked } })} /> 확인</label>}</td>
                    </tr>
                  );
                })}
              </tbody></table></div><div className="note">원본 행: {c.rows.map((r: any) => r.source_text).filter(Boolean).slice(0, 2).join(" / ")}</div></>)}
            {editable && opts.data && (
              <div className="row">
                <label className="note" htmlFor="custq">거래처</label>
                <input id="custq" className="input" placeholder="거래처 이름 검색(일부만 입력)" value={custQ} onChange={(e) => {
                  const v = e.target.value; setCustQ(v);
                  const k = v.replace(/\s+/g, "").toLowerCase();
                  const hit = k ? opts.data.items.filter((o: any) => (o.name + (o.region || "")).replace(/\s+/g, "").toLowerCase().includes(k)) : [];
                  if (hit.length === 1 && hit[0].customer_id !== cust) { setCust(hit[0].customer_id); setDev(""); }
                }} />
                <select id="cust" className="input" value={cust} onChange={(e) => { setCust(e.target.value); setDev(""); }}><option value="">(미식별)</option>{opts.data.items
                  .filter((o: any) => !custQ.trim() || o.customer_id === cust || (o.name + (o.region || "")).replace(/\s+/g, "").toLowerCase().includes(custQ.replace(/\s+/g, "").toLowerCase()))
                  .map((o: any) => <option key={o.customer_id} value={o.customer_id}>{o.name} ({o.region})</option>)}</select>
                {custQ.trim() && !cust && (() => {
                  const k = custQ.replace(/\s+/g, "").toLowerCase();
                  const hit = opts.data.items.filter((o: any) => (o.name + (o.region || "")).replace(/\s+/g, "").toLowerCase().includes(k));
                  return <div className="row" style={{ flexWrap: "wrap", width: "100%" }}>
                    {hit.length === 0 ? <><span className="note">'{custQ}' 와 맞는 등록 거래처가 없습니다 — 새로 등록한 뒤 여기서 고르세요.
                        대리점(에이엔바이오·지티바이오 등)을 거친 병원은 <b>대리점명(병원명)</b> 형식으로 등록합니다.</span>
                      <button type="button" className="btn sm pri" onClick={async () => {
                        try {
                          const r = await api.post<any>("/api/master-changes", { kind: "CREATE", target_type: "CUSTOMER", changes: { canonical_name: custQ.trim() } });
                          window.open(`/changes?id=${r.request_id}`, "_blank");
                        } catch (e) { toast(errMsg(e), true); }
                      }}>＋ '{custQ.trim()}' 새 거래처 등록</button></>
                      : <><span className="note">{hit.length}곳 — 골라 주세요:</span>{hit.slice(0, 12).map((o: any) => <button key={o.customer_id} type="button" className="btn sm"
                        onClick={() => { setCust(o.customer_id); setDev(""); }}>{o.name} ({o.region}) · 장비 {o.devices.length}대</button>)}</>}
                  </div>;
                })()}
                <label className="note" htmlFor="dev">장비</label>
                <select id="dev" className="input" value={dev} onChange={(e) => setDev(e.target.value)}><option value="">(미식별)</option>{opts.data.items.find((o: any) => o.customer_id === cust)?.devices.map((d: any) => <option key={d.device_id} value={d.device_id}>{d.model} {d.serial_no}</option>)}</select>
              </div>
            )}
            {editable && c.record_type === "CUSTOMER" && (
              <div className="row"><label className="note" htmlFor="dec">동명 거래처 결정</label>
                <select id="dec" className="input" value={decision} onChange={(e) => setDecision(e.target.value)}>
                  <option value="">(결정 안 함)</option><option value="CREATE_NEW">별개 거래처로 신규 등록</option>
                  {[...(c.identification?.customer?.exact_existing || []), ...(c.identification?.customer?.similar_existing || [])].map((x: any) => <option key={x.customer_id} value={x.customer_id}>기존 {x.name}({x.region})에 연결·별칭 추가</option>)}
                </select><span className="note">이름만 같다는 이유로 자동 병합하지 않습니다</span></div>
            )}
            {editable && (
              <>
                <input className="input" placeholder="정정·반려 사유 (필수)" aria-label="사유" value={reason} onChange={(e) => setReason(e.target.value)} />
                <div className="row">
                  <button className="btn" disabled={busy || !dirty} onClick={revise}>정정 저장 → 재검증</button>
                  <button className="btn" disabled={busy} onClick={() => action("validate")}>재검증</button>
                  <button className="btn warn" disabled={busy} onClick={() => action("reject")}>반려</button>
                  <button className="btn warn" disabled={busy} onClick={() => action("discard")} title="중복으로 올라온 후보를 검수 목록에서 삭제(보존형)">중복 삭제</button>
                  <button className="btn pri" disabled={busy || c.status !== "VERIFIED" || dirty} onClick={() => action("approve")} title={c.status !== "VERIFIED" ? "차단 오류가 남아 있으면 승인할 수 없습니다" : ""}>승인</button>
                </div>
                {me?.is_owner && c.record_type === "SERVICE_REPORT" && ["VERIFIED", "NEEDS_INPUT"].includes(c.status) && (
                  <div className="row">
                    <button className="btn pri" disabled={busy || dirty} onClick={() => force(false)} title="보완 필요 소견을 넘기고 정본 등록(거래처·방문일 필요)">Owner 강제 승인</button>
                    {c.document_id && <button className="btn" disabled={busy || dirty} onClick={() => force(true)}>이 원본 SR 전체 강제 승인</button>}
                    <span className="note">등록 후 모든 직원이 리포트 화면에서 수정할 수 있습니다. 치명 소견·거래처 미정 건은 건너뜁니다.</span>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
        {c.latest_case && (
          <div className="split">
            <section className="panel"><header><h2>검증 결과 {c.latest_case.code}</h2><RuleBadge /></header>
              {items.length === 0 ? <div className="state">차단·경고 항목 없음</div> : items.map((i: any) => (
                <div key={i.item_id} className="row" style={{ alignItems: "flex-start" }}><Pill kind={SEV(i.severity)}>{i.code}</Pill><div>{i.message}{(i.expected || i.actual) && <div className="note">기대: {i.expected || "—"} · 실제: {i.actual || "—"}{i.page_no ? ` · p.${i.page_no}` : ""}</div>}</div></div>
              ))}
              {c.latest_case.scores.map((s: any) => (
                <div key={s.scorer} className="note"><b>{s.scorer === "RULE" ? "규칙 점수" : s.scorer === "AI" ? "AI 평가" : "관리자 점수"}</b>: {s.status === "NOT_RUN" ? "미실행 (6단계)" : `${s.total ?? "—"} / 100`} {s.breakdown?.grade && `· ${s.breakdown.grade}`} · {s.criteria_version}</div>
              ))}
              <div className="note">치명(CRITICAL)·중대(MAJOR) 항목이 있으면 승인 불가 · 관리자 점수로 우회할 수 없습니다 · {c.latest_case.rule_version}</div>
            </section>
            <section className="panel"><header><h2>관리자 평가 · 이력</h2></header>
              <div className="row" role="radiogroup" aria-label="판정">{[["AGREE", "동의"], ["FALSE_POSITIVE", "오탐"], ["NEEDS_MORE", "추가 확인(보완 요청)"]].map(([k, l]) => <label key={k} className="note"><input type="radio" name="verdict" checked={verdict === k} onChange={() => setVerdict(k)} /> {l}</label>)}</div>
              <div className="row"><input className="input" style={{ width: 90 }} type="number" min={0} max={100} placeholder="점수" aria-label="관리자 점수" value={score} onChange={(e) => setScore(e.target.value)} /><input className="input" style={{ flex: 1 }} placeholder="의견 · 올바른 결과" aria-label="의견" value={comment} onChange={(e) => setComment(e.target.value)} /><button className="btn pri" onClick={() => action("review")}>평가 저장</button></div>
              {c.latest_case.reviews.map((r: any) => <div key={r.review_id} className="note">{kst(r.created_at)} {r.reviewer} · {r.verdict} · {r.score ?? "—"} · {r.comment}</div>)}
              <h3>버전 · 정정 이력</h3>
              {c.versions.map((v: any) => <div key={v.candidate_id} className="note"><Link href={`/review/${v.candidate_id}`}>v{v.version}</Link> <St s={v.status} /> {v.change_reason || ""}</div>)}
              {c.corrections.map((x: any, i: number) => <div key={i} className="note">{x.target}: “{x.old_value ?? "—"}” → “{x.new_value ?? "—"}” · {x.by} · {x.reason}</div>)}
            </section>
          </div>
        )}
      </>
    )}</Guard>
  );
}
