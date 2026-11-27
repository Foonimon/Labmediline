"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { api, qs } from "@/lib/api";
import { errMsg, Guard, Pager, Pill, St, useApi, useToast } from "@/components/ui";

export default function FileDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const toast = useToast();
  const q = useApi<any>(`/api/integration/files/${id}`);
  const meta = useApi<any>("/api/integration/meta");
  const [sheet, setSheet] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [map, setMap] = useState<Record<string, number | null>>({});
  const [rt, setRt] = useState<string>("");
  const [hdr, setHdr] = useState<number | null>(null);
  const cur = q.data?.sheets.find((s: any) => s.sheet_name === sheet) || q.data?.sheets[0];
  useEffect(() => {
    if (!cur) return;
    setSheet(cur.sheet_name);
    setMap(cur.current.mapping || {});
    setRt(cur.current.record_type || q.data?.allowed_record_types[0]);
    setHdr(cur.current.header_row);
  }, [cur?.current?.mapping_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const rows = useApi<any>(cur ? `/api/integration/files/${id}/rows` + qs({ sheet: cur.sheet_name, page, page_size: 15 }) : null);
  const specs = (meta.data?.field_specs?.[rt] || []) as { field: string; label: string; required: boolean }[];
  const headers: string[] = cur?.current.headers || [];
  const colOf = (i: number) => Object.entries(map).find(([, c]) => c === i)?.[0] || "";

  const saveMap = async () => {
    try {
      const r = await api.put(`/api/integration/mappings/${cur.current.mapping_id}`, { record_type: rt, header_row: hdr, mapping: map });
      toast(r.mapping.status === "INCOMPLETE" ? `저장됨 — 필수 필드 누락: ${r.mapping.missing_required.join(", ")}` : `매핑 v${r.mapping.version} 적용 — 후보 ${r.candidates_created}건 재생성`);
      q.reload(); rows.reload();
    } catch (e) { toast(errMsg(e), true); }
  };
  const act = async (path: string, label: string) => {
    try {
      const r = await api.post(path);
      toast(label + (r.approved != null ? ` 승인 ${r.approved}건, 차단 ${r.blocked.length}건` : ` ${r.revalidated}건 (통과 ${r.PASS})`));
      q.reload();
    } catch (e) { toast(errMsg(e), true); }
  };
  return (
    <Guard q={q} what="파일 분석 결과 불러오는 중">{(d) => (
      <>
        <div className="head"><div><h1>{d.document.filename}</h1><p>{d.document.code} · {d.document_type_label || d.document.data_type_label} · SHA-256 <span className="mono">{d.document.sha256.slice(0, 12)}…</span> · <St s={d.document.status} /></p></div>
          <div className="row"><a className="btn" href={`/api/sources/documents/${id}/original`} target="_blank" rel="noreferrer">원본 파일</a><button className="btn" onClick={() => act(`/api/integration/files/${id}/revalidate`, "재검증")}>파일 전체 재검증</button>
            <button className="btn pri" onClick={() => act(`/api/integration/files/${id}/approve-verified`, "일괄 승인:")}>검증 통과 행 일괄 승인</button><Link className="btn" href="/integration">목록</Link></div></div>
        <div className="grid g4">
          <div className="kpi"><span className="l">등록 행</span><span className="v">{d.stats.rows}</span><span className="s">시트 {d.sheets.length}</span></div>
          <div className="kpi"><span className="l">추출 성공률</span><span className="v">{d.stats.extraction_rate ?? "—"}%</span><span className="s">후보 {d.stats.candidates}</span></div>
          <div className="kpi"><span className="l">검증 실패율</span><span className="v">{d.stats.validation_fail_rate ?? "—"}%</span><span className="s">미연결 {d.stats.unlinked}</span></div>
          <div className="kpi"><span className="l">승인</span><span className="v">{d.stats.approved}</span><span className="s">대기 {d.stats.pending_approval}</span></div>
        </div>
        {d.sheets.length === 0 ? <div className="state">표 형식 데이터가 아닌 문서입니다 (라벨 문서·매뉴얼). 아래 후보 목록에서 검수하세요.</div> : (
          <section className="panel">
            <header><h2>열 매핑 · 미리보기</h2>
              <div className="tabs">{d.sheets.map((s: any) => <button key={s.sheet_name} className={s.sheet_name === cur?.sheet_name ? "on" : ""} onClick={() => { setSheet(s.sheet_name); setPage(1); }}>{s.sheet_name} ({s.rows})</button>)}</div></header>
            <div className="row">
              <label className="note" htmlFor="rt">기록 유형</label>
              <select id="rt" className="input" value={rt} onChange={(e) => { setRt(e.target.value); setMap({}); }}>{d.allowed_record_types.map((t: string) => <option key={t}>{t}</option>)}</select>
              <label className="note" htmlFor="hdr">머리글 행</label><input id="hdr" className="input" type="number" style={{ width: 80 }} value={hdr ?? ""} onChange={(e) => setHdr(e.target.value ? Number(e.target.value) : null)} />
              <St s={cur.current.status === "APPLIED" ? "OK" : cur.current.status === "INCOMPLETE" ? "NEEDS_INPUT" : "VERIFIED"} /><span className="note">매핑 v{cur.current.version} · {cur.current.status}{cur.current.missing_required?.length ? ` · 누락: ${cur.current.missing_required.join(", ")}` : ""}</span>
              <button className="btn pri" onClick={saveMap}>매핑 저장·재적용</button>
            </div>
            <div className="tbl"><table><thead><tr><th>행</th>
              {(headers.length ? headers : Array.from({ length: Math.max(...(rows.data?.items || []).map((r: any) => r.cells.length), 1) }, () => "")).map((h, i) => (
                <th key={i}><select className="input" aria-label={`${i + 1}열 매핑`} value={colOf(i)} onChange={(e) => {
                  const m = { ...map };
                  Object.keys(m).forEach((k) => m[k] === i && delete m[k]);
                  if (e.target.value) m[e.target.value] = i;
                  setMap(m);
                }}><option value="">(매핑 안 함)</option>{specs.map((s) => <option key={s.field} value={s.field}>{s.label}{s.required ? " *" : ""}</option>)}</select>
                  <div className="note">{String.fromCharCode(65 + i)} · {h || "—"}</div></th>
              ))}</tr></thead>
              <tbody>{rows.data?.items.map((r: any) => (
                <tr key={r.row_no} style={r.is_header ? { opacity: 0.6 } : undefined}><td className="mono">{r.row_no}{r.is_header && " (머리글)"}</td>{r.cells.map((c: any, i: number) => <td key={i}>{c ?? <span className="muted">(빈칸)</span>}</td>)}</tr>
              ))}</tbody></table></div>
            {rows.data && <Pager page={rows.data.page} pages={rows.data.pages} total={rows.data.total_count} onPage={setPage} />}
            <div className="note">재적용 시 미승인 후보만 새 후보로 교체(이전 후보는 SUPERSEDED 로 보존)되고 이미 승인된 행은 유지됩니다. * 필수 필드</div>
          </section>
        )}
        <section className="panel"><header><h2>행별 후보 · 검증 결과</h2></header>
          {d.candidates.length === 0 ? <div className="state">후보가 없습니다 (매핑 미완료 또는 처리 대기).</div> : (
            <div className="tbl"><table><thead><tr><th>위치</th><th>유형</th><th>주요 값</th><th>상태</th><th>검증</th></tr></thead><tbody>
              {d.candidates.map((c: any) => (
                <tr key={c.candidate_id} className="click" onClick={() => (location.href = `/review/${c.candidate_id}`)}>
                  <td className="mono">{c.sheet_name ? `${c.sheet_name}!R${c.row_no}` : "문서"}</td><td className="note">{c.record_type}</td>
                  <td>{Object.entries(c.values).filter(([, v]) => v).slice(0, 4).map(([k, v]) => <span key={k} className="note">{k}: <b>{String(v).slice(0, 30)}</b> · </span>)}</td>
                  <td><St s={c.status} />{!c.customer_id && ["SERVICE_REPORT", "QC", "CAL", "CONSULTATION"].includes(c.record_type) && <Pill>미연결</Pill>}</td>
                  <td>{c.case ? <><span className="mono note">{c.case.code}</span> {c.case.codes.map((x: string) => <Pill key={x} kind={x.startsWith("ENT-07") ? "p-gray" : "p-warn"}>{x}</Pill>)}</> : "—"}</td></tr>
              ))}
            </tbody></table></div>
          )}
        </section>
      </>
    )}</Guard>
  );
}
