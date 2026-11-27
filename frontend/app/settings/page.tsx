"use client";
import { useState } from "react";
import { api, kst } from "@/lib/api";
import { useMe } from "@/components/Shell";
import { errMsg, Guard, MockBadge, Pager, Pill, St, useApi, useToast } from "@/components/ui";

export default function Settings() {
  const me = useMe();
  const admin = me.role === "ADMIN";
  const toast = useToast();
  const st = useApi<any>("/api/settings/status");
  const mem = useApi<any>("/api/memories");
  const cbr = useApi<any>("/api/cbr/settings");
  const dict = useApi<any>("/api/cbr/symptoms");
  const kn = useApi<any>("/api/cbr/knowledge");
  const [wp, setWp] = useState(1);
  const web = useApi<any>(`/api/web-search/log?page=${wp}&page_size=10`);
  const [ap, setAp] = useState(1);
  const audit = useApi<any>(admin ? `/api/admin/audit?page=${ap}&page_size=15` : null);
  const users = useApi<any>(admin ? "/api/admin/users" : null);
  const [memo, setMemo] = useState("");
  const [syn, setSyn] = useState({ code: "", synonym: "", reason: "" });
  const [params, setParams] = useState<string>("");

  const call = async (fn: () => Promise<any>, ok: string, after: () => void) => {
    try { await fn(); toast(ok); after(); } catch (e) { toast(errMsg(e), true); }
  };
  return (
    <>
      <div className="head"><div><h1>설정</h1><p>운영 기준은 Owner 승인 전까지 제안(PROPOSED) 상태 · 하네스 변경은 회귀 테스트 통과 + 관리자 승인으로만 반영</p></div></div>
      <div className="grid g3">
        <section className="panel"><header><h2>모델 Gateway · 검색</h2></header>
          <Guard q={st}>{(s) => (
            <div className="tbl"><table><tbody>
              <tr><td>기본 제공자</td><td><Pill kind="p-demo">{s.model_gateway.default} (DEMO)</Pill></td></tr>
              {Object.entries(s.model_gateway.available).map(([k, v]: any) => <tr key={k}><td className="mono">{k}</td><td className="note">{v}</td></tr>)}
              <tr><td>Claude 모델</td><td className="mono">{s.model_gateway.anthropic_model} · 유료 호출 {s.model_gateway.paid_api_allowed ? "허용" : "차단"}</td></tr>
              <tr><td>웹 검색</td><td>{s.web_search.is_mock && <MockBadge />} <span className="note">{s.web_search.policy_version}</span></td></tr>
              <tr><td>OCR</td><td className="note">{s.ocr.engine} · {s.ocr.langs}</td></tr>
              <tr><td>DB / 저장소</td><td className="note">PostgreSQL {s.postgres} · {s.storage_backend}</td></tr>
              <tr><td>하네스 정책</td><td className="mono">{s.policy_version}</td></tr>
              {Object.entries(s.phases).map(([k, v]: any) => <tr key={k}><td>{k}단계</td><td className="note">{v}</td></tr>)}
            </tbody></table></div>
          )}</Guard>
        </section>
        <section className="panel"><header><h2>사례 분석 파라미터</h2>{cbr.data && <St s={cbr.data.current.status} />}</header>
          <Guard q={cbr}>{(c) => (
            <>
              <div className="tbl"><table><tbody>{Object.entries(c.current.params).map(([k, v]: any) => <tr key={k}><td className="mono note">{k}</td><td className="r">{typeof v === "object" ? JSON.stringify(v) : String(v)}</td></tr>)}</tbody></table></div>
              <div className="note">v{c.current.version} · 검증용 제안값 — Owner 승인 전 운영 기준 아님 · 버전 {c.versions.length}개</div>
              {admin && (<>
                <textarea className="input" rows={4} aria-label="새 파라미터(JSON)" placeholder='{"min_sample": 3, ...} 형식으로 새 버전 제안' value={params} onChange={(e) => setParams(e.target.value)} />
                <button className="btn" disabled={!params.trim()} onClick={() => call(async () => api.post("/api/cbr/settings", { params: JSON.parse(params) }), "새 버전 제안 저장 (PROPOSED)", () => { setParams(""); cbr.reload(); })}>새 버전 제안</button>
              </>)}
            </>
          )}</Guard>
        </section>
        <section className="panel"><header><h2>표준 장애 분류 사전</h2>{dict.data && <Pill kind="p-ink">v{dict.data.version}</Pill>}</header>
          <Guard q={dict}>{(d) => (
            <>
              <div className="tbl"><table><thead><tr><th>코드</th><th>표시명</th><th>동의어</th></tr></thead><tbody>
                {d.items.map((s: any) => <tr key={s.code}><td className="mono">{s.code}</td><td>{s.label}</td><td className="note">{s.synonyms.join(", ")}</td></tr>)}
              </tbody></table></div>
              {admin && (
                <div className="row">
                  <select className="input" aria-label="분류 코드" value={syn.code} onChange={(e) => setSyn({ ...syn, code: e.target.value })}><option value="">코드</option>{d.items.map((s: any) => <option key={s.code}>{s.code}</option>)}</select>
                  <input className="input" placeholder="동의어 (한/영/약어)" aria-label="동의어" value={syn.synonym} onChange={(e) => setSyn({ ...syn, synonym: e.target.value })} />
                  <input className="input" placeholder="사유" aria-label="사유" value={syn.reason} onChange={(e) => setSyn({ ...syn, reason: e.target.value })} />
                  <button className="btn" disabled={!syn.code || !syn.synonym || !syn.reason} onClick={() => call(() => api.post(`/api/cbr/symptoms/${syn.code}/synonyms`, { synonym: syn.synonym, reason: syn.reason }), "동의어 추가 — 새 사전 버전, 미분류 사례 재분류", () => { setSyn({ code: "", synonym: "", reason: "" }); dict.reload(); })}>추가</button>
                </div>
              )}
              {d.history.length > 0 && <details><summary className="note">변경 이력</summary>{d.history.map((h: any, i: number) => <div key={i} className="note">v{h.version} {h.code} {h.action} “{h.value}” · {h.by} · {h.reason} · {kst(h.created_at)}</div>)}</details>}
            </>
          )}</Guard>
        </section>
      </div>
      <section className="panel"><header><h2>기술자료 유효성 (승인 매뉴얼·SOP)</h2></header>
        <Guard q={kn}>{(k) => k.items.length === 0 ? <div className="state">승인된 기술자료가 없습니다.</div> : (
          <div className="tbl"><table><thead><tr><th>문서</th><th>제조사·모델</th><th>HW/SW</th><th>개정일</th><th>적용 범위</th><th>유효성</th><th>추출 지침</th></tr></thead><tbody>
            {k.items.map((d: any) => (
              <tr key={d.knowledge_id}><td>{d.title} {d.doc_version && <span className="tag">v{d.doc_version}</span>}</td><td className="note">{d.manufacturer || "—"} · {(d.models || []).join(", ")}</td><td className="note">{d.hw_version || "—"} / {d.sw_version || "—"}</td>
                <td className="num">{d.revised_on || "—"}</td><td className="note">{d.scope || "—"}</td><td><St s={d.validity_status === "CURRENT" ? "OK" : d.validity_status === "SUPERSEDED" ? "SUPERSEDED" : "CONFLICT"} /> <span className="note">{d.validity_note}</span></td>
                <td className="note">{d.guidelines.map((g: any) => `${g.stance}:${g.action_type}`).join(", ") || "—"}</td></tr>
            ))}
          </tbody></table></div>
        )}</Guard>
        <div className="note">구버전과 최신 자료가 충돌하면 자동 추천하지 않고 담당자 확인 대상으로 표시합니다 · 과거 조치 사례와 현재 적용 가능한 절차를 구분합니다.</div>
      </section>
      <div className="split">
        <section className="panel"><header><h2>개인 메모 (내 에이전트 전용)</h2></header>
          <div className="row"><input className="input" style={{ flex: 1 }} placeholder="예: 가람내과 담당은 오전 방문 선호" aria-label="메모" value={memo} onChange={(e) => setMemo(e.target.value)} />
            <button className="btn" disabled={!memo.trim()} onClick={() => call(() => api.post("/api/memories", { content: memo }), "메모 저장", () => { setMemo(""); mem.reload(); })}>추가</button></div>
          <Guard q={mem}>{(m) => m.items.filter((x: any) => x.active).length === 0 ? <div className="note">개인 메모가 없습니다. 채팅에서 “기억해: …” 로도 저장됩니다.</div> :
            m.items.filter((x: any) => x.active).map((x: any) => <div key={x.memory_id} className="row"><span style={{ flex: 1 }}>{x.content}</span><span className="note">{kst(x.created_at)}</span><button className="btn sm" onClick={() => call(() => api.del(`/api/memories/${x.memory_id}`), "비활성화됨", mem.reload)}>삭제</button></div>)}</Guard>
          <div className="note">개인 메모는 공용 지식에 반영되지 않습니다.</div>
        </section>
        <section className="panel"><header><h2>웹 검색 실행 이력</h2><MockBadge /></header>
          <Guard q={web}>{(w) => (
            <>
              <div className="note">총 {w.summary.total}회 · 비용 ${w.summary.cost_usd} · {Object.entries(w.summary.by_status).map(([k, v]) => `${k} ${v}`).join(" · ")}</div>
              <div className="tbl"><table><thead><tr><th>일시</th><th>정제 질의</th><th>상태</th><th className="r">결과</th><th>제거</th></tr></thead><tbody>
                {w.items.map((x: any) => <tr key={x.search_id}><td className="note">{kst(x.created_at)}<div>{x.user}</div></td><td className="mono">{x.sanitized_query || "—"}</td><td><St s={x.status} /></td><td className="r">{x.result_count}</td><td className="note">{Object.entries(x.redaction?.removed || {}).map(([k, v]) => `${k} ${v}`).join(", ") || "—"}</td></tr>)}
              </tbody></table></div>
              <Pager page={w.page} pages={w.pages} total={w.total_count} onPage={setWp} />
            </>
          )}</Guard>
        </section>
      </div>
      {admin && (
        <div className="split">
          <section className="panel"><header><h2>감사 로그</h2></header>
            <Guard q={audit}>{(a) => (<>
              <div className="tbl"><table><thead><tr><th>일시</th><th>행위자</th><th>동작</th><th>대상</th><th>상태</th></tr></thead><tbody>
                {a.items.map((x: any) => <tr key={x.audit_id}><td className="note">{kst(x.created_at)}</td><td>{x.actor}</td><td className="mono">{x.action}</td><td className="note">{x.target_type} {x.target_id?.slice(0, 8)}</td><td><St s={x.status === "OK" ? "OK" : x.status} /></td></tr>)}
              </tbody></table></div>
              <Pager page={a.page} pages={a.pages} total={a.total_count} onPage={setAp} />
            </>)}</Guard>
          </section>
          <section className="panel"><header><h2>사용자 · 접근 범위</h2></header>
            <Guard q={users}>{(u) => (
              <div className="tbl"><table><thead><tr><th>이름</th><th>역할</th><th>거래처 범위</th></tr></thead><tbody>
                {u.items.map((x: any) => <tr key={x.user_id}><td>{x.name}<div className="note">{x.email}</div></td><td>{x.role}</td><td className="note">{Array.isArray(x.customer_scope) ? x.customer_scope.join(", ") : x.customer_scope}</td></tr>)}
              </tbody></table></div>
            )}</Guard>
          </section>
        </div>
      )}
    </>
  );
}
