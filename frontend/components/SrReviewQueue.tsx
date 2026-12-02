"use client";
import Link from "next/link";
import { useApi } from "@/components/ui";

/** 에이전트 화면: 내가 지정 검토자인 서비스 리포트 전산화본 검수 대기 목록(원본 대조 → 고쳐서 승인). 없으면 표시하지 않음. */
export default function SrReviewQueue() {
  const q = useApi<any>("/api/sr-review/mine");
  const d = q.data;
  if (!d || (d.pending === 0 && d.done === 0)) return null;
  const label: Record<string, string> = { VERIFIED: "승인 가능", NEEDS_INPUT: "보완 필요", FAILED: "검증 실패", VALIDATING: "검증 중" };
  return <section className="card" aria-label="서비스 리포트 검수 대기">
    <h3 style={{ margin: "0 0 6px" }}>SR 검수 대기 <span className="note">남은 {d.pending}건 · 처리 {d.done}건</span></h3>
    <p className="note" style={{ margin: "0 0 8px" }}>원본 쪽 이미지와 비교해 판독불명·추정 칸을 고친 뒤 승인하세요.</p>
    <ul style={{ listStyle: "none", margin: 0, padding: 0, maxHeight: 260, overflow: "auto" }}>
      {d.items.map((i: any) => <li key={i.candidate_id} style={{ padding: "4px 0", borderBottom: "1px solid var(--line, #333)" }}>
        <Link href={`/review/${i.candidate_id}`}>{i.slide}쪽</Link>{" "}
        <span className="note">{label[i.status] || i.status}{i.needs_check ? ` · 확인 필요 ${i.needs_check}칸` : ""}{i.version > 1 ? ` · v${i.version}` : ""}</span>
      </li>)}
    </ul>
  </section>;
}
