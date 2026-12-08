"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, qs } from "@/lib/api";
import { Guard, Pill, errMsg, useApi, useToast } from "@/components/ui";
import { useMe } from "@/components/Shell";

const FILTERS: [string, string][] = [["NEEDS_INPUT", "입력 필요"], ["FAILED", "검증·판독 실패"], ["VERIFIED", "검증 통과(미등록)"], ["ALL", "전체 서비스리포트"]];
const JOB_KO: Record<string, string> = { QUEUED: "대기", RUNNING: "처리 중", SUCCEEDED: "완료", FAILED: "실패", QUARANTINED: "실패(관리자 확인)" };
const CAND_KO: Record<string, string> = { NEEDS_INPUT: "입력 필요", FAILED: "검증 실패", VERIFIED: "검증 통과", APPROVED: "승인", REGISTERED: "사내 DB 등록" };

/** 서비스리포트 OCR 재분석(관리자, Owner 2026-12-08): 서버 안 로컬 OCR(고해상도·방향·기울기·대비 보정)로 다시 판독 →
 *  같은 계보 새 버전 → 기본 검증 통과분은 사내 DB 바로 등록, 누락은 '입력 필요'로 남김. 외부 AI 로 원본을 보내지 않는다. */
export default function SrReprocess() {
  const me = useMe();
  const toast = useToast();
  const [filter, setFilter] = useState("NEEDS_INPUT");
  const [runId, setRunId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const list = useApi<any>(me?.role === "ADMIN" ? "/api/admin/sr-reprocess/candidates" + qs({ status_filter: filter }) : null);
  const st = useApi<any>(me?.role === "ADMIN" ? "/api/admin/sr-reprocess/status" + qs({ run_id: runId }) : null);
  const running = st.data?.state === "RUNNING";

  useEffect(() => {  // 진행 중이면 3초마다 갱신
    if (!running) return;
    const t = setInterval(() => { st.reload(); }, 3000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running, runId]);
  useEffect(() => { if (st.data?.state === "DONE") list.reload(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [st.data?.state]);

  const start = async (documentIds: string[] | null) => {
    const what = documentIds ? "선택한 원본 1건" : `'${FILTERS.find(f => f[0] === filter)?.[1]}' 서비스리포트 전체`;
    if (!confirm(`${what}을(를) 서버에서 OCR 재분석합니다. 기본 검증을 통과한 리포트는 사내 DB 에 바로 등록되고, 빠진 값은 '입력 필요'로 남습니다. 진행할까요?`)) return;
    setBusy(true);
    try {
      const r = await api.post("/api/admin/sr-reprocess", { document_ids: documentIds, status_filter: filter });
      setRunId(r.run_id);
      toast(`재분석 ${r.queued}건 시작${r.skipped_active ? ` · 이미 진행 중 ${r.skipped_active}건 제외` : ""}`);
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };

  if (me && me.role !== "ADMIN") return <div className="state">관리자 전용 화면입니다.</div>;
  const c = st.data?.counts || {};
  return <>
    <div className="head"><div><h1>서비스리포트 OCR 재분석</h1>
      <p>운영 서버 안에서 로컬 OCR(고해상도·방향·기울기·대비 보정)로 다시 판독합니다 — 원본을 외부 AI 로 보내지 않습니다.
        같은 원본은 같은 이력의 새 버전이 되고, 기본 검증을 통과한 리포트는 사내 DB 에 바로 등록됩니다. 빠진 값은 만들지 않고 '입력 필요'로 남깁니다.
        이미 승인·등록된 리포트는 덮어쓰지 않고 새 버전만 검수 대기로 올립니다.</p></div>
      <Link href="/direct-records" className="btn">직원 등록 업무 자료</Link></div>

    <section className="panel">
      <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
        <select aria-label="대상" value={filter} onChange={e => setFilter(e.target.value)}>
          {FILTERS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className="btn primary" disabled={busy || running || !list.data?.total} onClick={() => start(null)}>
          {running ? "재분석 진행 중…" : `OCR 재분석 실행 (${FILTERS.find(f => f[0] === filter)?.[1]} 서비스리포트 전체 ${list.data?.total ?? 0}건)`}
        </button>
      </div>
    </section>

    {st.data?.run_id && <section className="panel">
      <h2>진행 상황 {running ? <Pill kind="p-info">처리 중</Pill> : <Pill kind="p-ok">완료</Pill>}</h2>
      <p>원본 {st.data.jobs}건 · 대기 {c.queued || 0} · 처리 중 {c.processing || 0} · 완료 {c.done || 0} · 실패 {c.failed || 0}</p>
      <p><b>사내 DB 등록 {c.registered || 0}건</b> · 입력 필요 {c.needs_input || 0} · 검증 실패 {c.validation_failed || 0}
        · 검증 통과·등록 보류 {c.verified_not_registered || 0} · 승인 리포트 개정 검수 대기 {c.revision_review || 0}
        · 판독 개선 쪽 {c.pages_improved || 0} · 개선 없음 {c.unchanged || 0}</p>
      <div className="tbl"><table>
        <thead><tr><th>원본</th><th>상태</th><th>결과</th></tr></thead>
        <tbody>{(st.data.items || []).map((it: any) => <tr key={it.job_id}>
          <td>{it.filename || it.document_id.slice(0, 8)}</td>
          <td>{JOB_KO[it.status] || it.status}{it.attempts > 1 ? ` (시도 ${it.attempts})` : ""}</td>
          <td>{it.result ? `쪽 ${it.result.pages} · 개선 ${it.result.pages_improved} · 새 버전 ${it.result.new_versions} · 등록 ${it.result.registered} · 입력 필요 ${it.result.needs_input}`
            + (it.result.revision_review ? ` · 개정 검수 대기 ${it.result.revision_review}` : "") + (it.result.codes?.length ? ` · 보류 사유 ${it.result.codes.join(", ")}` : "")
            : it.error ? <span className="err">{it.error}</span> : "-"}</td>
        </tr>)}</tbody>
      </table></div>
      {(c.needs_input || c.revision_review) ? <p className="note">입력 필요·개정 검수 대기 리포트는 <Link href="/review">원본 비교 검수</Link>에서 원본을 보며 보완·승인합니다.</p> : null}
    </section>}

    <section className="panel">
      <h2>대상 원본</h2>
      <Guard q={list}>{d => d.items.length ? <div className="tbl"><table>
        <thead><tr><th>파일</th><th>쪽</th><th>후보 상태</th><th></th></tr></thead>
        <tbody>{d.items.map((x: any) => <tr key={x.document_id}>
          <td>{x.filename}</td><td>{x.page_count ?? "-"}</td>
          <td>{Object.entries(x.candidates || {}).map(([k, v]) => `${CAND_KO[k] || k} ${v}`).join(" · ") || (x.status === "FAILED" ? "판독 실패" : "-")}</td>
          <td><button className="btn sm" disabled={busy || running} onClick={() => start([x.document_id])}>이 원본만 재분석</button></td>
        </tr>)}</tbody>
      </table></div> : <div className="state">해당 서비스리포트 원본이 없습니다.</div>}</Guard>
    </section>
  </>;
}
