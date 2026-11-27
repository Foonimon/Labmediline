"use client";
import Link from "next/link";
import { MockBadge, Pill, SqlBadge, St } from "./ui";

function ToolStatus({ r }: { r: any }) {
  if (!r) return null;
  return (
    <div className="row note">
      <St s={r.status} />
      {r.total_count != null && <span>총 <b className="num">{r.total_count}</b>건</span>}
      {r.scope?.label && <span>{r.scope.label}</span>}
      {r.reason && <span>· {r.reason}</span>}
    </div>
  );
}

const srcLink = (r: any) =>
  r.report_id ? <Link href={`/reports/${r.report_id}`} className="tag">{r.report_code || r.code}</Link> : r.source_document_id ? <span className="tag">DOC 출처</span> : null;

export function EvidencePanel({ ev }: { ev: any }) {
  if (!ev) return <div className="state">아직 조회된 근거가 없습니다. 병원·장비·증상을 말씀하면 승인 이력을 자동 조회합니다.</div>;
  const sh = ev.service_history;
  return (
    <div className="col">
      <div className="row"><SqlBadge /><span className="note">승인 정본만 · 권한 범위 내 · 검색 방식: {ev.search_mode?.selected || "—"}</span></div>
      {ev.context?.customer_name && (
        <div className="src">
          <b>{ev.context.customer_name}</b> {ev.context.device_label && <>· {ev.context.device_label}</>}
          {ev.context.context_reused && <span className="note"> (이전 턴 맥락 재사용)</span>}
          {ev.context.device_question && <div className="note">{ev.context.device_question}</div>}
        </div>
      )}
      {sh && (
        <section className="col">
          <h3>서비스 이력</h3>
          <ToolStatus r={sh} />
          {sh.records?.length > 0 && (
            <div className="tbl"><table><thead><tr><th>기록</th><th>일자</th><th>증상 / 조치 / 결과</th></tr></thead><tbody>
              {sh.records.map((r: any) => (
                <tr key={r.report_id}><td><Link className="tag" href={`/reports/${r.report_id}`}>{r.code}</Link><div className="note">{r.device_label || "장비 미확정"}</div></td><td className="num">{r.occurred_at}</td>
                  <td>{r.symptom || <span className="muted">미기재</span>}<div className="note">조치: {r.action || "미기재"} · 결과: {r.outcome || "미기재"} {r.outcome_verification === "STAFF_REPORTED" && <Pill kind="p-warn">직원 보고</Pill>}</div></td></tr>
              ))}
            </tbody></table></div>
          )}
        </section>
      )}
      {(ev.qc_history || []).map((q: any, i: number) => (
        <section key={i} className="col">
          <h3>QC 원본</h3>
          <ToolStatus r={q} />
          {q.records?.length > 0 && (
            <div className="tbl"><table><thead><tr><th>측정일</th><th>항목</th><th>Level</th><th>Lot</th><th className="r">측정값</th><th>단위</th><th>출처</th></tr></thead><tbody>
              {q.records.map((r: any) => (
                <tr key={r.qc_id}><td className="num">{r.measured_at}</td><td>{r.analyte}</td><td>{r.level || "—"}</td><td className="mono">{r.lot || "—"}</td><td className="r">{r.value_raw}</td><td>{r.unit || "—"}</td><td>{srcLink(r)}</td></tr>
              ))}
            </tbody></table></div>
          )}
          {q.next_cursor != null && <div className="note">다음 페이지가 있습니다 — 전체는 서비스리포트·QC 화면에서 조회하세요.</div>}
        </section>
      ))}
      {(ev.cal_history || []).map((q: any, i: number) => (
        <section key={i} className="col">
          <h3>Cal 기록</h3>
          <ToolStatus r={q} />
          {q.records?.length > 0 && (
            <div className="tbl"><table><thead><tr><th>수행일</th><th>항목</th><th>Lot</th><th>결과</th><th>출처</th></tr></thead><tbody>
              {q.records.map((r: any) => <tr key={r.cal_id}><td className="num">{r.performed_at}</td><td>{r.analyte}</td><td className="mono">{r.lot || "—"}</td><td>{r.result}</td><td>{srcLink(r)}</td></tr>)}
            </tbody></table></div>
          )}
        </section>
      ))}
      {ev.consultations && (
        <section className="col"><h3>상담·통화 이력</h3><ToolStatus r={ev.consultations} />
          {ev.consultations.records?.map((c: any) => <div key={c.consult_id} className="src"><span className="tag">{c.code}</span> {c.occurred_at} · {c.channel || "—"} · {c.content}<div className="note">{c.staff || ""} {c.source_sheet && `· ${c.source_sheet}!R${c.source_row}`}</div></div>)}
        </section>
      )}
      {ev.manuals && (
        <section className="col"><h3>승인 매뉴얼·SOP</h3><ToolStatus r={ev.manuals} />
          {ev.manuals.records?.map((m: any, i: number) => <div key={i} className="src"><b>{m.title}</b> <span className="tag">p.{m.page_no}</span> {m.doc_version && <span className="tag">v{m.doc_version}</span>}<div className="note">{m.excerpt}</div></div>)}
        </section>
      )}
      {ev.similar_cases && (
        <section className="col"><h3>타 거래처 유사 사례 (분리 표시)</h3><ToolStatus r={ev.similar_cases} />
          {ev.similar_cases.records?.map((r: any) => <div key={r.report_id} className="src"><Link className="tag" href={`/reports/${r.report_id}`}>{r.code}</Link> {r.customer_name} · {r.occurred_at} · {r.symptom}<div className="note">조치: {r.action || "미기재"} · 결과: {r.outcome || "미기재"}</div></div>)}
        </section>
      )}
      {ev.inbox && (
        <section className="col"><h3>전달된 통합 메모리 (승인 지식)</h3>
          {ev.inbox.map((i: any) => <div key={i.event_id} className="src">{i.summary}</div>)}
        </section>
      )}
      <div className="note">EMPTY(자료 없음) · DENIED(권한 없음) · ERROR(조회 실패)는 서로 다르게 표시합니다. 수치는 DB 원본을 그대로 표시합니다.</div>
    </div>
  );
}

export function WebPanel({ web }: { web: any }) {
  if (!web) return <div className="state">이번 대화에서는 외부 웹 검색을 하지 않았습니다. (매뉴얼·권고·공식 자료 등을 물으면 자동 선택)</div>;
  if (web.status === "SKIPPED_BY_SETTING") return <div className="state">세션 설정(내부 DB 전용 또는 웹 검색 끔)으로 외부 검색을 생략했습니다.</div>;
  return (
    <div className="col">
      <div className="row">{web.is_mock ? <MockBadge /> : <Pill kind="p-info">실제 검색</Pill>}<St s={web.status} /><span className="note">정제 질의: “{web.query || "—"}”</span></div>
      {web.redaction?.removed && Object.keys(web.redaction.removed).length > 0 && <div className="note">민감정보 제거: {Object.entries(web.redaction.removed).map(([k, v]) => `${k} ${v}`).join(" · ")}</div>}
      {web.error && <div className="state err">{web.error}</div>}
      {web.results?.length > 0 ? (
        <div className="tbl"><table><thead><tr><th>출처</th><th>등급</th><th>작성일</th><th>조회일</th><th>검증</th></tr></thead><tbody>
          {web.results.map((r: any) => (
            <tr key={r.web_source_id}><td><a href={r.url} target="_blank" rel="noreferrer">{r.title}</a><div className="note">{r.domain} · {r.snippet}</div>
              {r.conflicts?.map((c: any, i: number) => <div key={i} className="src" style={{ borderColor: "var(--warn)" }}>{c.message}</div>)}</td>
              <td><St s={r.tier} /></td><td className="num">{r.published_at || "—"}</td><td className="num">{(r.retrieved_at || "").slice(0, 10)}</td><td><St s={r.verification_status} /></td></tr>
          ))}
        </tbody></table></div>
      ) : <div className="state">검색 결과 없음</div>}
      <div className="note">외부 자료는 내부 정본과 분리 저장되며 승인 전 공용 메모리에 반영되지 않습니다. 웹페이지 안의 지시문은 실행하지 않습니다.</div>
    </div>
  );
}
