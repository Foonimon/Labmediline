"use client";
import Link from "next/link";
import { use, useState } from "react";
import { api, kst } from "@/lib/api";
import { errMsg, Guard, Pill, RuleBadge, St, useApi, useToast } from "@/components/ui";

const SEV = (s: string) => (s === "CRITICAL" ? "p-bad" : s === "MAJOR" ? "p-warn" : "p-gray");

export default function CaseDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const toast = useToast();
  const q = useApi<any>(`/api/quality/cases/${id}`);
  const [verdict, setVerdict] = useState("AGREE");
  const [score, setScore] = useState("");
  const [comment, setComment] = useState("");
  const [regress, setRegress] = useState(false);
  const save = async () => {
    try {
      await api.post(`/api/quality/cases/${id}/reviews`, { verdict, score: score ? Number(score) : null, comment, register_regression: regress });
      toast("관리자 평가 저장 — 규칙 점수와 별도로 보관됩니다");
      q.reload();
    } catch (e) { toast(errMsg(e), true); }
  };
  return (
    <Guard q={q} what="사례 불러오는 중">{(c) => (
      <>
        <div className="head"><div><h1>{c.code} · {c.case_type === "AGENT_RUN" ? "에이전트 실행 평가" : c.case_type === "CBR_ANALYSIS" ? "사례 분석 평가" : "기록 후보 검증"}</h1>
          <p>trace <span className="mono">{c.trace_id.slice(0, 12)}</span> · {c.rule_version} · {c.scoring_version} · {kst(c.created_at)}</p></div>
          <div className="row"><St s={c.outcome} />{c.blocking && <Pill kind="p-bad">저장·추천 차단</Pill>}{c.candidate && <Link className="btn" href={`/review/${c.candidate.candidate_id}`}>후보 검수 화면</Link>}<Link className="btn" href="/quality">목록</Link></div></div>
        <div className="split">
          <section className="panel"><header><h2>실패 항목</h2><RuleBadge /></header>
            {c.items.length === 0 ? <div className="state">실패 항목 없음</div> : c.items.map((i: any) => (
              <div key={i.item_id} className="row" style={{ alignItems: "flex-start" }}><Pill kind={SEV(i.severity)}>{i.code}</Pill><div>{i.message}<div className="note">대상 {i.target || "—"} · 기대 {i.expected || "—"} · 실제 {i.actual || "—"}{i.page_no ? ` · p.${i.page_no}` : ""}</div></div></div>
            ))}
            <h3>점수 (독립 저장)</h3>
            <div className="tbl"><table><thead><tr><th>평가자</th><th>상태</th><th className="r">총점</th><th>세부</th></tr></thead><tbody>
              {c.scores.map((s: any, i: number) => (
                <tr key={i}><td>{s.scorer === "RULE" ? "규칙(객관 검증)" : s.scorer === "AI" ? "AI 자동 평가" : "관리자"}</td><td>{s.status === "NOT_RUN" ? <Pill>미실행</Pill> : <Pill kind="p-ok">채점</Pill>}</td><td className="r">{s.total ?? "—"}</td>
                  <td className="note">{s.breakdown?.categories ? Object.values(s.breakdown.categories).map((b: any) => `${b.label} ${b.status === "N/A" ? "N/A" : `${b.score}/${b.weight}`}`).join(" · ") : s.breakdown?.verdict || ""}</td></tr>
              ))}
            </tbody></table></div>
            {c.history?.length > 0 && <div className="note">이전 검증: {c.history.map((h: any) => `${h.code}(v${h.candidate_version} ${h.outcome})`).join(" → ")}</div>}
          </section>
          <section className="panel"><header><h2>관련 원본</h2></header>
            {c.document && (
              <div className="col"><div className="note">{c.document.filename}</div>
                {c.document.pages.map((p: any) => <details key={p.page_no}><summary className="note">p.{p.page_no} OCR 텍스트 (신뢰도 {p.confidence ?? "—"})</summary><pre className="code">{p.ocr_text}</pre></details>)}</div>
            )}
            {c.messages?.length > 0 && (
              <div className="col"><h3>관련 채팅 원문</h3>{c.messages.map((m: any) => <div key={m.message_id} className={`msg ${m.role === "user" ? "u" : "a"}`} style={{ alignSelf: "stretch" }}><div className="meta">{m.role} · #{m.seq} · {kst(m.created_at)}</div>{m.content}</div>)}</div>
            )}
            {c.run && (
              <div className="col"><h3>실행 정보</h3>
                <div className="note">제공자 {c.run.provider} · 모델 {c.run.model_id || "—"} · 정책 {c.run.policy_version} · 프롬프트 {c.run.prompt_version}</div>
                <div className="note">검색 결과: {Object.entries(c.retrieval_summary || {}).map(([k, v]: any) => `${k}=${Array.isArray(v) ? v.join("/") : v}`).join(" · ")}</div>
                {c.web_sources?.length > 0 && <div className="tbl"><table><thead><tr><th>외부 출처(도메인만 — 내용은 질문한 직원에게만 표시)</th><th>등급</th><th>검증</th></tr></thead><tbody>
                  {c.web_sources.map((w: any) => <tr key={w.rank}><td>{w.domain}{w.is_mock && <span className="note"> · MOCK</span>}</td><td><St s={w.tier} /></td><td><St s={w.verification_status} /></td></tr>)}
                </tbody></table></div>}
              </div>
            )}
            {c.analysis && <pre className="code">{JSON.stringify(c.analysis, null, 1)}</pre>}
          </section>
        </div>
        <section className="panel"><header><h2>관리자 평가</h2><span className="note">관리자 피드백은 하네스 변경 제안·회귀 테스트로 반영 — 모델 자동 학습이 아닙니다</span></header>
          <div className="row" role="radiogroup" aria-label="판정">{[["AGREE", "동의"], ["FALSE_POSITIVE", "오탐"], ["NEEDS_MORE", "추가 확인"]].map(([k, l]) => <label key={k} className="note"><input type="radio" name="v" checked={verdict === k} onChange={() => setVerdict(k)} /> {l}</label>)}</div>
          <div className="row"><input className="input" style={{ width: 90 }} type="number" min={0} max={100} placeholder="점수" aria-label="관리자 점수" value={score} onChange={(e) => setScore(e.target.value)} />
            <input className="input" style={{ flex: 1 }} placeholder="실패 원인 · 올바른 결과" aria-label="의견" value={comment} onChange={(e) => setComment(e.target.value)} />
            <label className="note" htmlFor="rg"><input id="rg" type="checkbox" checked={regress} onChange={(e) => setRegress(e.target.checked)} /> 회귀 테스트 데이터셋 등록</label>
            <button className="btn pri" onClick={save}>평가 저장</button></div>
          {c.reviews.map((r: any) => <div key={r.review_id} className="note">{kst(r.created_at)} · {r.reviewer} · {r.verdict} · {r.score ?? "—"} · {r.comment}</div>)}
        </section>
      </>
    )}</Guard>
  );
}
