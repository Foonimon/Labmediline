"use client";
import Link from "next/link";
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { SourceViewer } from "./SourceViewer";
import { Modal, Pill } from "./ui";

/**
 * A33 §5 채팅 내 서비스리포트 원본 팝업.
 * - 채팅을 떠나지 않고 모달로 연다(닫으면 스크롤 위치·입력 내용·업무 상태 그대로).
 * - 열 때마다 서버 /api/reports/{id} 를 다시 호출하므로 조직·거래처 권한을 매 클릭 재확인한다.
 * - AI 요약과 원본 DB 기록을 구분 표시하고, 원본 파일이 없으면 미등록으로 안내한다.
 */
const Ctx = createContext<((id: string) => void) | null>(null);

export function ReportPopupProvider({ children }: { children: ReactNode }) {
  const [stack, setStack] = useState<string[]>([]);
  const open = useCallback((id: string) => setStack((s) => [...s.filter((x) => x !== id), id]), []);
  const close = useCallback(() => setStack((s) => s.slice(0, -1)), []);
  const cur = stack[stack.length - 1];
  return (
    <Ctx.Provider value={open}>
      {children}
      {cur && <ReportPopup key={cur} reportId={cur} onClose={close} />}
    </Ctx.Provider>
  );
}

/** 서비스리포트 근거 링크: 채팅 안에서는 팝업, 그 밖의 화면에서는 기존 상세 화면 이동. */
export function ReportRef({ id, label }: { id: string; label: ReactNode }) {
  const open = useContext(Ctx);
  if (!open) return <Link className="tag" href={`/reports/${id}`}>{label}</Link>;
  return <button type="button" className="tag linkish" aria-haspopup="dialog" onClick={() => open(id)}>{label}</button>;
}

const v = (x: any) => (x == null || String(x).trim() === "" ? <span className="note">미확인</span> : String(x));

function ReportPopup({ reportId, onClose }: { reportId: string; onClose: () => void }) {
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState<{ code?: string; msg: string } | null>(null);
  const [page, setPage] = useState(1);
  useEffect(() => {
    api.get(`/api/reports/${reportId}`)
      .then((x) => { setD(x); setPage(x.source_page || 1); })
      .catch((e: any) => setErr({ code: e?.status === 403 ? "DENIED" : e?.code, msg: String(e?.message || e) }));
  }, [reportId]);
  const title = d ? `서비스리포트 ${d.code || ""}` : "서비스리포트 원본";
  return (
    <Modal title={title} onClose={onClose} extra={<Pill kind="p-info">원본 DB 기록</Pill>}>
      {!d && !err && <div className="state">불러오는 중…</div>}
      {err && (
        <div className="state err" role="alert">
          {err.code === "DENIED" || /권한|DENIED|403/.test(err.msg) ? "현재 접근 권한이 없어 이 서비스리포트를 표시하지 않습니다(권한이 변경되었을 수 있습니다)."
            : err.code === "DIRECT_RECORD" || /DIRECT_RECORD|직원 등록/.test(err.msg) ? "직원 직접 등록·검수 대기 자료입니다. '직원 등록 기록' 화면에서 검수 상태와 함께 확인하세요."
            : `열 수 없습니다 — ${err.msg}`}
        </div>
      )}
      {d && (
        <div className="col">
          <div className="note">아래는 AI 요약이 아닌 DB에 저장된 서비스리포트 원문 값입니다. 기록에 없는 항목은 ‘미확인’으로 표시합니다.</div>
          <div className="tbl"><table><tbody>
            <tr><th>거래처</th><td>{v(d.customer_name)}</td></tr>
            <tr><th>장비</th><td>{v([d.device_model, d.serial_no].filter(Boolean).join(" "))}</td></tr>
            <tr><th>서비스 날짜</th><td className="num">{v(d.occurred_at)}</td></tr>
            <tr><th>담당자</th><td>{v(d.technician)}</td></tr>
            <tr><th>증상</th><td>{v(d.symptom)}</td></tr>
            <tr><th>추정 원인</th><td>{v(d.suspected_cause)}</td></tr>
            <tr><th>확인된 원인</th><td>{v(d.confirmed_cause)}</td></tr>
            <tr><th>조치</th><td>{v(d.action)}</td></tr>
            <tr><th>결과</th><td>{v(d.outcome)}</td></tr>
            <tr><th>후속 조치</th><td>{v(d.follow_up)}</td></tr>
            <tr><th>등록·검수</th><td><Pill kind="p-ok">승인 정본</Pill> <span className="note">{d.approved_at ? `승인 ${String(d.approved_at).slice(0, 10)}` : ""}</span></td></tr>
            <tr><th>원본 위치</th><td>{d.source?.type === "DOCUMENT"
              ? <>{d.source.filename} {d.source_page ? `· ${d.source_page}쪽` : ""}{d.source_sheet ? ` · ${d.source_sheet}` : ""}{d.source_row ? ` · ${d.source_row}행` : ""}</>
              : <span className="note">원본 파일 미등록 — DB 기록만 표시{d.source?.session_id ? " (채팅 등록)" : ""}</span>}</td></tr>
          </tbody></table></div>
          {(d.qc?.length > 0 || d.cal?.length > 0) && <div className="note">연결된 QC {d.qc?.length || 0}건 · Cal {d.cal?.length || 0}건</div>}
          {d.source?.type === "DOCUMENT" && d.source.document_id && (
            <SourceViewer documentId={d.source.document_id} pageCount={d.source.page_count || 1} page={page} onPage={setPage} />
          )}
          <Link className="btn sm" href={`/reports/${reportId}`} target="_blank" rel="noreferrer">전체 상세 화면(새 탭)</Link>
        </div>
      )}
    </Modal>
  );
}
