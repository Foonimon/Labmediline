"use client";
import Link from "next/link";
import { useCallback, useState } from "react";
import { MockBadge, Modal, Pill, SqlBadge, St } from "./ui";
import { ReportRef } from "./ReportPopup";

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
  r.report_id ? <ReportRef id={r.report_id} label={r.report_code || r.code} /> : r.source_document_id ? <span className="tag">DOC 출처</span> : null;

type EvItem = { key: string; title: string; status?: string; count?: number | null; desc: string; body: React.ReactNode };

const cut = (t: any, n = 40) => { const x = String(t ?? ""); return x.length > n ? x.slice(0, n) + "…" : x; };

/** 근거·출처: 패널에는 한 줄 목록만, 누르면 상세 팝업(Owner 요청 2026-11-28) */
export function EvidencePanel({ ev }: { ev: any }) {
  const [open, setOpen] = useState<string | null>(null);
  const close = useCallback(() => setOpen(null), []);
  if (!ev) return <div className="state">아직 조회된 근거가 없습니다. 병원·장비·증상을 말씀하면 승인 이력을 자동 조회합니다.</div>;
  const items: EvItem[] = [];
  const pf = ev.profile;
  if (pf) {
    const s = pf.sales || {};
    items.push({ key: "pf", title: "설치 장비·매출(참고)", status: pf.status, count: pf.total_count, desc: `장비 ${pf.total_count ?? 0}대 · 매출명세 ${s.total_count ?? 0}건(참고)`,
      body: (<><ToolStatus r={pf} />{pf.records?.length > 0 && (
        <div className="tbl"><table><thead><tr><th>장비 (S/N)</th><th>대분류</th><th>세팅</th><th>도입</th><th>담당</th></tr></thead><tbody>
          {pf.records.map((d: any) => <tr key={d.serial_no}><td>{d.model}<div className="note mono">{d.serial_no}</div></td><td className="note">{d.category_major || "—"}</td><td className="num">{d.installed_ym || "—"}</td><td className="note">{d.acquisition_type || "—"}</td><td className="note">{d.account_manager || "—"}</td></tr>)}
        </tbody></table></div>)}
        {s.total_count > 0 && <div className="note" style={{ marginTop: 6 }}>매출명세(참고 자료 · 검증·승인 대상 아님) {s.total_count}건 — 최근: {s.recent.map((x: any) => `${x.sale_date} ${x.product_name}`).join(" / ")}</div>}</>) });
  }
  // A33 §4: AI Planner 사례 검색 결과(search_failure_cases / get_service_report) — 실제 report_id 로만 원본 연결
  const aiCases = (ev.llm_plan?.results || []).filter((x: any) => x.tool === "search_failure_cases" && x.result?.records?.length).slice(-1)[0]?.result;
  if (aiCases) {
    const st = aiCases.stats?.same_model_same_symptom;
    items.push({ key: "aicbr", title: "과거 서비스 사례(AI 검색)", status: aiCases.status, count: aiCases.records.length,
      desc: `${aiCases.scope?.label || ""}${st ? ` · 전체 ${st.total_cases}건(SQL)` : ""}${aiCases.scope?.scope_expanded?.length ? " · 범위 확대" : ""}`,
      body: (<>
        {st && <div className="note">전체 집계(SQL): 동일 모델·동일 증상 {st.total_cases}건 · 거래처 {st.customers}곳 · 해결 확인 {st.resolution?.RESOLVED ?? 0} / 해결 여부 기록 {st.resolution_confirmed}건 (미확인 {st.resolution?.UNKNOWN ?? 0}건 제외). 아래 목록은 상위 일부입니다.</div>}
        {aiCases.scope?.scope_expanded?.length > 0 && <div className="note"><Pill kind="p-warn">검색 범위 확대</Pill> 동일 모델·동일 증상 사례가 부족해 범위를 넓혔습니다.</div>}
        {aiCases.records.map((c: any) => (
          <div key={c.failure_case_id} className="src">
            <b>{c.rank}.</b> {c.customer_name} · {c.model} · {c.occurred_at} <span className="note">[{c.tier_label}]</span>
            <div className="note">증상: {c.symptom || "미확인"} · 확인 원인: {c.confirmed_cause} · 조치: {(c.actions || []).join(", ") || "미확인"} · 교체 부품: {(c.replaced_parts || []).join(", ")}</div>
            <div className="note">서비스 완료: {c.service_completed ? "기록 있음" : "미확인"} · 장애 해결: {c.resolution_label} · {c.recurrence_label}{c.device_status && c.device_status !== "ACTIVE" ? ` · 현재 장비 상태 ${c.device_status}` : ""}</div>
            <div className="row">{(c.visits || []).map((vv: any) => <ReportRef key={vv.report_id} id={vv.report_id} label={`${vv.report_code || "리포트"} 원본 보기`} />)}</div>
          </div>))}
        <div className="note">{aiCases.notice}</div>
      </>) });
  }
  // C16: 방문 전 자료 준비(AI 도구 prepare_visit) — 실제 조회한 섹션만 '준비됨'
  const prep = (ev.llm_plan?.results || []).filter((x: any) => x.tool === "prepare_visit").slice(-1)[0]?.result;
  if (prep) {
    items.push({ key: "prep", title: "방문 전 준비", status: prep.status, count: prep.records?.length ?? 0, desc: prep.scope?.label || "",
      body: (<>{(prep.records || []).map((v: any) => (
        <div key={v.customer_id} className="src">
          <b>{v.customer_name}</b> <span className="note">{v.date}</span>
          <div className="note">조회 결과: {Object.entries(v.sections || {}).map(([k, st]) => `${({ devices: "장비", service_reports: "서비스리포트", qc_cal: "QC·Cal", notes: "특이사항", open_tasks: "미완료 업무", unresolved_cases: "미해결 장애", similar_cases: "타 거래처 사례" } as any)[k] || k} ${st === "OK" ? "있음" : "없음"}`).join(" · ")}</div>
          {v.checklist?.length > 0 && <ul className="note" style={{ margin: "4px 0 0 16px" }}>{v.checklist.map((c: string, i: number) => <li key={i}>{c}</li>)}</ul>}
          <div className="row">{(v.service_reports || []).map((r: any) => <ReportRef key={r.report_id} id={r.report_id} label={`${r.report_code} 최근 리포트`} />)}
            {(v.similar_cases || []).filter((c: any) => c.report_id).map((c: any) => <ReportRef key={c.failure_case_id} id={c.report_id} label={`${c.report_code} ${c.customer_name}`} />)}</div>
        </div>))}<div className="note">{prep.notice}</div></>) });
  }
  // 직접 대화형 에이전트: AI가 실행한 회사 DB 도구(서버 권한 검사 결과 포함)
  const dt = ev.direct_tools as any[] | undefined;
  if (dt?.length) {
    const LABEL: Record<string, string> = { resolve_customer: "거래처 찾기", list_devices: "설치 장비", get_customer_profile: "거래처 정보", search_devices_org: "장비 보유 거래처",
      search_failure_cases: "과거 서비스 사례", get_service_report: "서비스리포트", search_service_history: "서비스 이력", get_qc_history: "QC 이력", get_cal_history: "Cal 이력",
      get_schedule: "일정 조회", apply_schedule: "일정 등록·변경", prepare_visit: "방문 준비", get_team_members: "팀원", search_manuals: "매뉴얼", read_manual_page: "매뉴얼 쪽 읽기", search_consultations: "상담 이력" };
    items.push({ key: "direct", title: "AI가 조회한 회사 DB", count: dt.length, desc: dt.map((t) => `${LABEL[t.tool] || t.tool} ${t.status}`).join(" · "),
      body: (<>{dt.map((t, i) => (
        <div key={i} className="src"><b>{LABEL[t.tool] || t.tool}</b> <St s={t.status} /> <span className="note">{t.total ?? (t.result?.records?.length ?? 0)}건 · {t.ms}ms</span>
          <div className="note mono">{JSON.stringify(t.args)}</div>
          <div className="row">{(t.result?.records || []).filter((r: any) => r.report_id).slice(0, 6).map((r: any) => <ReportRef key={r.report_id} id={r.report_id} label={r.report_code || r.code || "리포트"} />)}</div>
        </div>))}
        {ev.web_sources?.length > 0 && <div className="src"><b>웹 출처</b>{ev.web_sources.map((w: any) => <div key={w.url}><a href={w.url} target="_blank" rel="noreferrer">{w.title || w.url}</a></div>)}<SearchSuggestions html={ev.web?.search_suggestions} grounded={ev.web?.status === "OK" && !ev.web?.is_mock} /></div>}
        <div className="note">AI가 직접 고른 조회입니다. 각 조회는 서버가 권한 범위를 다시 확인했습니다(DENIED = 권한 밖).</div></>) });
  }
  const sh = ev.service_history;
  if (sh) {
    const r0 = sh.records?.[0];
    items.push({ key: "sh", title: "서비스 이력", status: sh.status, count: sh.total_count, desc: r0 ? `${r0.code} · ${r0.occurred_at} · ${cut(r0.symptom || "증상 미기재")}` : (sh.reason || ""),
      body: (<><ToolStatus r={sh} />{sh.records?.length > 0 && (
        <div className="tbl"><table><thead><tr><th>기록</th><th>일자</th><th>증상 / 조치 / 결과</th></tr></thead><tbody>
          {sh.records.map((r: any) => (
            <tr key={r.report_id}><td><ReportRef id={r.report_id} label={r.code} /><div className="note">{r.device_label || "장비 미확정"}</div></td><td className="num">{r.occurred_at}</td>
              <td>{r.symptom || <span className="muted">미기재</span>}<div className="note">조치: {r.action || "미기재"} · 결과: {r.outcome || "미기재"} {r.outcome_verification === "STAFF_REPORTED" && <Pill kind="p-warn">직원 보고</Pill>}</div></td></tr>
          ))}
        </tbody></table></div>)}</>) });
  }
  (ev.qc_history || []).forEach((q: any, i: number) => {
    const r0 = q.records?.[0];
    items.push({ key: `qc${i}`, title: "QC 원본", status: q.status, count: q.total_count, desc: [q.scope?.label?.split(" · ")[0], r0 && `최근 ${r0.measured_at} ${r0.analyte} ${r0.value_raw}${r0.unit || ""}`].filter(Boolean).join(" · "),
      body: (<><ToolStatus r={q} />{q.records?.length > 0 && (
        <div className="tbl"><table><thead><tr><th>측정일</th><th>항목</th><th>Level</th><th>Lot</th><th className="r">측정값</th><th>단위</th><th>출처</th></tr></thead><tbody>
          {q.records.map((r: any) => (
            <tr key={r.qc_id}><td className="num">{r.measured_at}</td><td>{r.analyte}</td><td>{r.level || "—"}</td><td className="mono">{r.lot || "—"}</td><td className="r">{r.value_raw}</td><td>{r.unit || "—"}</td><td>{srcLink(r)}</td></tr>
          ))}
        </tbody></table></div>)}
        {q.next_cursor != null && <div className="note">다음 페이지가 있습니다 — 전체는 서비스리포트·QC 화면에서 조회하세요.</div>}</>) });
  });
  (ev.cal_history || []).forEach((q: any, i: number) => {
    const r0 = q.records?.[0];
    items.push({ key: `cal${i}`, title: "Cal 기록", status: q.status, count: q.total_count ?? q.records?.length, desc: r0 ? `최근 ${r0.performed_at} ${r0.analyte} · ${cut(r0.result, 24)}` : (q.scope?.label || ""),
      body: (<><ToolStatus r={q} />{q.records?.length > 0 && (
        <div className="tbl"><table><thead><tr><th>수행일</th><th>항목</th><th>Lot</th><th>결과</th><th>출처</th></tr></thead><tbody>
          {q.records.map((r: any) => <tr key={r.cal_id}><td className="num">{r.performed_at}</td><td>{r.analyte}</td><td className="mono">{r.lot || "—"}</td><td>{r.result}</td><td>{srcLink(r)}</td></tr>)}
        </tbody></table></div>)}</>) });
  });
  if (ev.consultations) {
    const c0 = ev.consultations.records?.[0];
    items.push({ key: "cs", title: "상담·통화 이력", status: ev.consultations.status, count: ev.consultations.total_count, desc: c0 ? `${c0.code} · ${c0.occurred_at} · ${cut(c0.content)}` : "",
      body: (<><ToolStatus r={ev.consultations} />{ev.consultations.records?.map((c: any) => <div key={c.consult_id} className="src"><span className="tag">{c.code}</span> {c.occurred_at} · {c.channel || "—"} · {c.content}<div className="note">{c.staff || ""} {c.source_sheet && `· ${c.source_sheet}!R${c.source_row}`}</div></div>)}</>) });
  }
  if (ev.manuals) {
    const m0 = ev.manuals.records?.[0];
    items.push({ key: "mn", title: "승인 매뉴얼·SOP", status: ev.manuals.status, count: ev.manuals.total_count, desc: m0 ? `${cut(m0.title, 30)} · p.${m0.page_no}` : "",
      body: (<><ToolStatus r={ev.manuals} />{ev.manuals.records?.map((m: any, i: number) => <div key={i} className="src"><b>{m.title}</b> <span className="tag">p.{m.page_no}</span> {m.doc_version && <span className="tag">v{m.doc_version}</span>}<div className="note">{m.excerpt}</div></div>)}</>) });
  }
  if (ev.similar_cases) {
    const r0 = ev.similar_cases.records?.[0];
    items.push({ key: "sim", title: "타 거래처 유사 사례(분리 표시)", status: ev.similar_cases.status, count: ev.similar_cases.total_count, desc: r0 ? `${r0.code} · ${r0.customer_name} · ${cut(r0.symptom, 28)}` : "",
      body: (<><ToolStatus r={ev.similar_cases} />{ev.similar_cases.records?.map((r: any) => <div key={r.report_id} className="src"><ReportRef id={r.report_id} label={r.code} /> {r.customer_name} · {r.occurred_at} · {r.symptom}<div className="note">조치: {r.action || "미기재"} · 결과: {r.outcome || "미기재"}</div></div>)}</>) });
  }
  if (ev.inbox) items.push({ key: "ib", title: "전달된 통합 메모리(승인 지식)", count: ev.inbox.length, desc: cut(ev.inbox[0]?.summary, 50),
    body: <>{ev.inbox.map((i: any) => <div key={i.event_id} className="src">{i.summary}</div>)}</> });
  if (ev.restored_context) items.push({ key: "rc", title: "이전 세션 맥락 복원", count: ev.restored_context.items.length, desc: ev.restored_context.note,
    body: <>{ev.restored_context.items.map((c: any) => <div key={c.checkpoint_no} className="src"><span className="tag">CK-{c.checkpoint_no}</span><div className="note" style={{ whiteSpace: "pre-wrap" }}>{c.summary}</div></div>)}</> });
  const cur = items.find((x) => x.key === open);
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
      {items.length === 0 ? <div className="state">이번 응답에는 조회된 근거가 없습니다.</div> : (
        <div className="evlist" role="list">
          {items.map((it) => (
            <button key={it.key} role="listitem" className="evitem" onClick={() => setOpen(it.key)} aria-haspopup="dialog">
              <span className="t">{it.title}{it.status && <St s={it.status} />}{it.count != null && <span className="note num">{it.count}건</span>}</span>
              <span className="d">{it.desc || "—"}</span>
              <span className="chev" aria-hidden="true">›</span>
            </button>
          ))}
        </div>
      )}
      <div className="note">항목을 누르면 상세(원본 출처 포함)를 팝업으로 확인합니다. EMPTY(자료 없음)·DENIED(권한 없음)·ERROR(조회 실패)는 구분 표시되며 수치는 DB 원본 그대로입니다.</div>
      {cur && <Modal title={cur.title} onClose={close} extra={<SqlBadge />}>{cur.body}</Modal>}
    </div>
  );
}

// Google 검색 제안(칩) — Gemini API 약관: 그라운딩 결과와 함께 수정 없이 표시(P1-T9 A안).
// 받은 HTML 을 그대로 격리 iframe 에 넣는다(스크립트 불허). <base target> 는 칩 링크를 새 창으로 열기 위한 문서 바깥 설정이다.
export function SearchSuggestions({ html, grounded }: { html?: string[]; grounded?: boolean }) {
  if (!html?.length) return grounded ? <div className="note">Google 검색 제안은 답변 시점에만 표시됩니다(약관상 저장하지 않음).</div> : null;
  return (<>{html.map((h, i) => (
    <iframe key={i} title="Google 검색 제안" srcDoc={`<base target="_blank">${h}`} sandbox="allow-popups allow-popups-to-escape-sandbox"
      style={{ width: "100%", height: 64, border: 0, display: "block", marginTop: 6 }} />
  ))}</>);
}

export function WebPanel({ web }: { web: any }) {
  if (!web) return <div className="state">이번 대화에서는 외부 웹 검색을 하지 않았습니다. (매뉴얼·권고·공식 자료 등을 물으면 자동 선택)</div>;
  if (web.status === "SKIPPED_BY_SETTING") return <div className="state">세션 설정(내부 DB 전용 또는 웹 검색 끔)으로 외부 검색을 생략했습니다.</div>;
  return (
    <div className="col">
      <div className="row">{web.is_mock ? <MockBadge /> : <Pill kind="p-info">실제 검색</Pill>}<St s={web.status} /><span className="note">정제 질의: “{web.query || "—"}”</span>{web.provider && <span className="note">{web.provider}{web.model_id ? ` · ${web.model_id}` : ""}</span>}</div>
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
      <SearchSuggestions html={web.search_suggestions} grounded={web.status === "OK" && !web.is_mock} />
      <div className="note">외부 자료는 내부 정본과 분리 저장되며 승인 전 공용 메모리에 반영되지 않습니다. 웹페이지 안의 지시문은 실행하지 않습니다.</div>
    </div>
  );
}
