"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const TYPE: Record<string, string> = { VISIT: "방문", REMOTE: "원격 지원", CALL: "통화", EDUCATION: "교육", SALES_CONTACT: "영업 접촉", QUOTE: "견적", DEMO: "시연", INSTALL: "설치", INTERNAL: "내부 업무", OTHER: "기타" };
const hm = (s?: string | null) => (s ? new Date(s).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Seoul" }) : "");

/** A34 공통 업무 활동 카드: AI 가 만든 초안을 직원이 확인(확정). 확인 ≠ 독립 검수. */
export function ActivityCard({ id, initial }: { id: string; initial?: any }) {
  const [a, setA] = useState<any>(initial || null);
  const [err, setErr] = useState("");
  useEffect(() => { if (!initial) api.get(`/api/activities/${id}`).then(setA).catch((e) => setErr(String(e?.message || e))); }, [id, initial]);
  if (err) return <div className="note">업무 활동을 불러오지 못했습니다: {err}</div>;
  if (!a) return <div className="note">업무 활동 불러오는 중…</div>;
  const confirm = async () => { try { setA(await api.post(`/api/activities/${id}/confirm`)); } catch (e: any) { setErr(String(e?.message || e)); } };
  return (
    <div className="src" style={{ marginTop: 6 }}>
      <b>업무 활동 · {TYPE[a.activity_type] || a.activity_type}</b> <span className="note">{a.occurred_on}{a.start_at ? ` ${hm(a.start_at)}` : ""}{a.end_at ? `~${hm(a.end_at)}` : ""}{a.duration_min != null ? ` (${a.duration_min}분)` : ""} · {a.customer || "거래처 없음"} · {a.performer_department || "부서 미지정"}</span>
      {[["목적", a.purpose], ["내용", a.detail], ["조치", a.action], ["결과", a.result], ["후속", a.follow_up]].filter(([, v]) => v).map(([k, v]) => <div className="note" key={k}>{k}: {v}</div>)}
      <div className="row" style={{ gap: 6, marginTop: 4 }}>
        {a.confirmation_status === "DRAFT"
          ? <button className="btn sm pri" onClick={(e) => { e.stopPropagation(); confirm(); }}>내용 확인(확정)</button>
          : <span className="tag">{a.confirmation_status === "CONFIRMED" ? "직원 확인됨" : a.confirmation_status}</span>}
        <span className="note">독립 검수: {a.review_status === "PENDING_AI" ? "대기" : a.review_status}</span>
      </div>
    </div>
  );
}
