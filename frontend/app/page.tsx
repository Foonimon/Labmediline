"use client";
import Link from "next/link";
import { useMe } from "@/components/Shell";
import { Guard, SqlBadge, St, useApi } from "@/components/ui";
import { kst } from "@/lib/api";

export default function Dashboard() {
  const me = useMe();
  const q = useApi<any>("/api/dashboard/summary");
  const ov = useApi<any>(me.role === "ADMIN" ? "/api/integration/overview" : null);
  return (
    <>
      <div className="head">
        <div><h1>기존 데이터 현황</h1><p>{me.org_name} · 숫자는 PostgreSQL 실시간 집계 (카드를 누르면 해당 목록으로 이동)</p></div>
        <div className="row"><Link className="btn pri" href="/chat">새 채팅</Link>{me.role === "ADMIN" && <Link className="btn" href="/integration">자료 일괄 등록</Link>}<Link className="btn" href="/records">이력 조회</Link></div>
      </div>
      <Guard q={q} what="현황 집계 중">
        {(d) => (
          <>
            <div className="grid g4">
              <Link className="kpi" href={me.role === "ADMIN" ? "/integration" : "/records"}><span className="l">등록 원본 파일</span><span className="v">{d.cards.registered}</span><span className="s">상태별 합계 대사</span></Link>
              <Link className="kpi" href="/reports"><span className="l">승인 서비스리포트</span><span className="v">{d.cards.approved}</span><span className="s">접근 권한 범위 내</span></Link>
              <Link className="kpi" href={me.role === "ADMIN" ? "/review" : "/records"}><span className="l">검수·승인 대기</span><span className="v">{d.cards.pending_review}</span><span className="s">관리자 처리 필요</span></Link>
              <Link className="kpi" href={me.role === "ADMIN" ? "/quality" : "/records"}><span className="l">실패·보완</span><span className="v">{d.cards.failed}</span><span className="s">OCR 실패 + 검증 실패/보완</span></Link>
            </div>
            {ov.data && (
              <div className="grid g4">
                <div className="kpi"><span className="l">거래처 Master</span><span className="v">{ov.data.customers}</span><span className="s">승인된 기준 데이터</span></div>
                <div className="kpi"><span className="l">설치 장비 Master</span><span className="v">{ov.data.devices}</span><span className="s">기준 데이터 대기 {ov.data.master_pending}</span></div>
                <div className="kpi"><span className="l">DB 연결 완료율</span><span className="v">{ov.data.link_rate ?? "—"}{ov.data.link_rate != null && "%"}</span><span className="s">이력 {ov.data.history_candidates}건 중 {ov.data.linked}건 연결</span></div>
                <Link className="kpi" href="/integration"><span className="l">미연결 데이터</span><span className="v">{ov.data.unlinked}</span><span className="s">기준 데이터 승인 후 재검증</span></Link>
              </div>
            )}
            <div className="split">
              <section className="panel">
                <header><h2>최근 승인 서비스리포트</h2><SqlBadge /></header>
                {d.recent_reports.length === 0 ? <div className="state">승인된 서비스리포트가 없습니다.</div> : (
                  <div className="tbl"><table><thead><tr><th>코드</th><th>거래처</th><th>장비</th><th>방문일</th><th>증상</th></tr></thead><tbody>
                    {d.recent_reports.map((r: any) => (
                      <tr key={r.report_id} className="click" onClick={() => (location.href = `/reports/${r.report_id}`)}>
                        <td className="mono">{r.code}</td><td>{r.customer_name} <span className="muted">({r.customer_region})</span></td>
                        <td>{r.device_model ? `${r.device_model} · ${r.serial_no}` : <span className="muted">장비 미확정</span>}</td>
                        <td className="num">{r.occurred_at}</td><td>{r.symptom || <span className="muted">미기재</span>}</td>
                      </tr>
                    ))}
                  </tbody></table></div>
                )}
              </section>
              <section className="panel">
                <header><h2>{me.role === "ADMIN" ? "검수 대기열" : "업무 알림"}</h2></header>
                {me.role === "ADMIN" && (d.review_queue.length === 0 ? <div className="state">대기 중인 후보가 없습니다.</div> : (
                  <div className="col">{d.review_queue.map((c: any) => (
                    <Link key={c.candidate_id} href={`/review/${c.candidate_id}`} className="src" style={{ textDecoration: "none", color: "inherit" }}>
                      <div className="row"><St s={c.status} /><b>{c.customer_name || "거래처 미식별"}</b></div>
                      <div className="note">{c.filename || c.source_type}</div>
                    </Link>
                  ))}</div>
                ))}
                <h3>통합 메모리 갱신 알림</h3>
                {d.notices.length === 0 ? <div className="note">최근 승인 알림이 없습니다.</div> : d.notices.map((n: any, i: number) => (
                  <div key={i} className="src"><div>{n.summary}</div><div className="note">{n.event_type} · {kst(n.created_at)}</div></div>
                ))}
              </section>
            </div>
          </>
        )}
      </Guard>
    </>
  );
}
