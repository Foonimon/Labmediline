"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, Guard, Pill, SqlBadge, St, useApi, useToast } from "@/components/ui";

export default function Integration() {
  const toast = useToast();
  const ov = useApi<any>("/api/integration/overview");
  const meta = useApi<any>("/api/integration/meta");
  const folders = useApi<any>("/api/integration/folders");
  const [dt, setDt] = useState("CUSTOMER");
  const [att, setAtt] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [drag, setDrag] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const inp = useRef<HTMLInputElement>(null);

  const refresh = () => { ov.reload(); folders.reload(); };
  const upload = async () => {
    setBusy(true);
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      fd.append("data_type", dt);
      fd.append("attested", String(att));
      fd.append("batch_name", "웹 업로드");
      const r = await api.form("/api/imports", fd);
      setResult(r); setFiles([]);
      toast(`${r.batch_code} 등록 — worker 가 OCR·파싱을 처리합니다`);
      refresh();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const folderImport = async (data_type: string) => {
    if (!att) { toast("합성 데이터 또는 사용 승인된 자료임을 먼저 확인하세요", true); return; }
    try {
      const r = await api.post("/api/integration/folders/import", { data_type, attested: true });
      setResult(r); toast(`${r.batch_code} 폴더 등록 완료`); refresh();
    } catch (e) { toast(errMsg(e), true); }
  };
  const revalidate = async () => {
    try {
      const r = await api.post("/api/integration/revalidate-unlinked");
      toast(`미연결 재검증 ${r.revalidated}건 — 통과 ${r.PASS} · 보완 ${r.NEEDS_INPUT} · 실패 ${r.FAIL}`); refresh();
    } catch (e) { toast(errMsg(e), true); }
  };
  const types = meta.data?.data_types || {};

  return (
    <>
      <div className="head"><div><h1>데이터 통합 관리</h1><p>기준 데이터(거래처·장비)가 승인되기 전에는 과거 이력을 연결하지 않습니다 · 원본 파일은 수정·삭제하지 않습니다</p></div>
        <div className="row"><button className="btn" onClick={revalidate}>미연결 이력 재검증</button><button className="btn" onClick={refresh}>새로고침</button></div></div>
      <Guard q={ov}>{(d) => (
        <>
          <div className="steps">
            {d.steps.map((s: any) => (
              <div key={s.data_type} className="step"><span className="o">{String(s.order).padStart(2, "0")} · {s.label}</span><b className="num">{s.approved} 승인</b>
                <span className="row">{s.pending > 0 ? <Pill kind="p-warn">대기 {s.pending}</Pill> : <Pill kind="p-ok">대기 없음</Pill>}<span className="note">파일 {s.files}</span></span></div>
            ))}
          </div>
          <div className="grid g4">
            <div className="kpi"><span className="l">거래처 / 장비 Master</span><span className="v">{d.customers} / {d.devices}</span><span className="s">{d.master_ready ? "기준 데이터 준비됨" : `기준 데이터 대기 ${d.master_pending}`}</span></div>
            <div className="kpi"><span className="l">DB 연결 완료율</span><span className="v">{d.link_rate ?? "—"}{d.link_rate != null && "%"}</span><span className="s">이력 {d.history_candidates} 중 {d.linked}</span></div>
            <div className="kpi"><span className="l">미연결 · 검증 실패</span><span className="v">{d.unlinked} · {d.validation_failed}</span><span className="s">삭제 없이 사유·점수와 함께 보존</span></div>
            <Link className="kpi" href="/review"><span className="l">승인 대기 (검증 통과)</span><span className="v">{d.pending_approval}</span><span className="s">관리자 승인 필요</span></Link>
          </div>
        </>
      )}</Guard>
      <div className="split">
        <section className="panel"><header><h2>일괄 업로드</h2><span className="note">Excel(.xlsx, .xls) · PDF · 스캔 이미지 · 한글(.hwp) · 워드(.docx) · 압축(.zip, 안의 파일을 풀어 각각 등록) — 여러 파일 한 번에 선택 가능</span></header>
          <div className="row"><label className="note" htmlFor="dt">데이터 유형</label>
            <select id="dt" className="input" value={dt} onChange={(e) => setDt(e.target.value)}>
              {Object.entries(types).sort((a: any, b: any) => a[1].order - b[1].order).map(([k, v]: any) => <option key={k} value={k}>{String(v.order).padStart(2, "0")} {v.label} ({v.formats.join("/")})</option>)}
            </select></div>
          <div className={`drop ${drag ? "on" : ""}`} onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); setFiles([...files, ...Array.from(e.dataTransfer.files)]); }} onClick={() => inp.current?.click()} role="button" tabIndex={0}>
            {files.length ? files.map((f) => f.name).join(", ") : "파일을 끌어다 놓거나 눌러서 선택하세요 · 동일 파일은 SHA-256 으로 중복 차단"}
          </div>
          <input ref={inp} id="files" type="file" multiple className="sr-only" aria-label="업로드 파일 선택" accept=".xlsx,.xls,.pdf,.png,.jpg,.jpeg,.docx,.hwp,.zip"
            onChange={(e) => { const picked = Array.from(e.target.files || []); setFiles((f) => [...f, ...picked]); }} />
          <label className="row note" htmlFor="att"><input id="att" type="checkbox" checked={att} onChange={(e) => setAtt(e.target.checked)} /> 합성 데이터 또는 사용 승인된 회사 자료임을 확인합니다 (필수, 감사 로그 기록)</label>
          <div className="row"><button className="btn pri" disabled={busy || !files.length || !att} onClick={upload}>{busy ? "등록 중…" : "등록"}</button>{files.length > 0 && <button className="btn" onClick={() => setFiles([])}>선택 취소</button>}</div>
          <ManualBulk />
          {result && (
            <div className="src"><b>{result.batch_code}</b> 제출 {result.reconciliation.submitted} = 등록 {result.reconciliation.registered_events} + 중복 {result.reconciliation.duplicates} + 거부 {result.reconciliation.rejected_files} {result.reconciliation.reconciled ? <Pill kind="p-ok">대사 일치</Pill> : <Pill kind="p-bad">대사 불일치</Pill>}
              {result.results.map((r: any, i: number) => <div key={i} className="note">{r.filename} → <St s={r.outcome === "REGISTERED" ? "QUEUED" : r.outcome === "DUPLICATE" ? "AMBIGUOUS" : "REJECTED"} /> {r.outcome} {r.detail || ""}</div>)}
            </div>
          )}
        </section>
        <section className="panel"><header><h2>원본 폴더 (data_import)</h2><span className="note">Git 제외 · 읽기만 하고 수정·삭제하지 않음</span></header>
          <Guard q={folders}>{(d) => (
            <div className="col">{d.items.map((f: any) => (
              <div key={f.data_type} className="row" style={{ justifyContent: "space-between", borderBottom: "1px solid var(--line)", paddingBottom: 6 }}>
                <div><span className="mono">{f.folder}</span><div className="note">{f.files.length}개 파일 · 등록 {f.files.filter((x: any) => x.registered).length}</div></div>
                <button className="btn sm" disabled={!f.files.some((x: any) => !x.registered)} onClick={() => folderImport(f.data_type)}>미등록 파일 등록</button>
              </div>
            ))}</div>
          )}</Guard>
        </section>
      </div>
      <section className="panel"><header><h2>파일별 처리 현황</h2><SqlBadge /></header>
        <Guard q={ov}>{(d) => d.files.length === 0 ? <div className="state">등록된 파일이 없습니다.</div> : (
          <div className="tbl"><table><thead><tr><th>파일</th><th>유형</th><th>상태</th><th className="r">등록 행</th><th className="r">추출 성공률</th><th className="r">검증 실패율</th><th className="r">승인 대기</th><th className="r">미연결</th><th>원본</th></tr></thead><tbody>
            {d.files.map((f: any) => (
              <tr key={f.document_id} className="click" onClick={() => (location.href = f.data_type === "SERVICE_REPORT" && !f.mime?.includes("sheet") && !f.filename.endsWith(".xls") ? `/review?doc=${f.document_id}` : `/integration/${f.document_id}`)}>
                <td>{f.filename}<div className="note mono">{f.code} · {f.origin}</div></td><td className="note">{f.data_type_label}</td><td><St s={f.status} />{f.last_error && <div className="note" style={{ color: "var(--bad)" }}>{f.last_error.slice(0, 60)}</div>}</td>
                <td className="r">{f.stats.rows || f.stats.candidates}</td><td className="r">{f.stats.extraction_rate ?? "—"}{f.stats.extraction_rate != null && "%"}</td>
                <td className="r">{f.stats.validation_fail_rate ?? "—"}{f.stats.validation_fail_rate != null && "%"}</td><td className="r">{f.stats.pending_approval}</td><td className="r">{f.stats.unlinked}</td>
                <td>{f.status === "FAILED" ? <button className="btn sm" onClick={async (e) => { e.stopPropagation(); try { await api.post(`/api/imports/documents/${f.document_id}/retry`); toast("재시도 대기열 등록"); ov.reload(); } catch (er) { toast(errMsg(er), true); } }}>재시도</button> : <a className="btn sm" href={`/api/sources/documents/${f.document_id}/original`} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>열람</a>}</td></tr>
            ))}
          </tbody></table></div>
        )}</Guard>
        <div className="note">추출 성공률 = 후보로 만든 행 / 등록 행 · 검증 실패율 = (실패+보완) / 후보 · 실패 데이터는 삭제하지 않습니다</div>
      </section>
    </>
  );
}


/** Owner 2026-12-09: 매뉴얼·SOP 를 여러 개 올린 뒤 한 건씩 승인하지 않도록 — 검수 통과(VERIFIED) 매뉴얼만 일괄 승인. 소견 있는 후보는 대상 아님. */
function ManualBulk() {
  const toast = useToast();
  const v = useApi<any>("/api/candidates?status=VERIFIED&record_type=MANUAL&page_size=1");
  const n = useApi<any>("/api/candidates?status=NEEDS_INPUT,FAILED&record_type=MANUAL&page_size=1");
  const [busy, setBusy] = useState(false);
  const ready = v.data?.total ?? 0;
  const held = n.data?.total ?? 0;
  if (!ready && !held) return null;
  const go = async () => {
    if (!confirm(`검수를 통과한 매뉴얼 ${ready}건을 모두 승인할까요? 승인하면 AI 매뉴얼 검색에 바로 나옵니다.`)) return;
    setBusy(true);
    try {
      const r = await api.post("/api/candidates/approve-verified", { record_type: "MANUAL" });
      toast(`매뉴얼 ${r.approved}건 승인${r.skipped.length ? ` · ${r.skipped.length}건 막힘(${[...new Set(r.skipped.map((x: any) => x.code))].join(", ")}) — 검수 화면에서 확인` : ""}`);
      v.reload(); n.reload();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  return (
    <div className="src">
      <b>매뉴얼·SOP 승인</b> <span className="note">검수 통과 {ready}건{held ? ` · 확인 필요 ${held}건(검수 화면에서 건별 처리)` : ""}</span>
      <div className="row"><button className="btn sm pri" disabled={busy || !ready} onClick={go}>{busy ? "승인 중…" : `검수 통과 매뉴얼 ${ready}건 일괄 승인`}</button>
        {held > 0 && <Link className="btn sm" href="/review">확인 필요 {held}건 보기</Link>}</div>
    </div>
  );
}
