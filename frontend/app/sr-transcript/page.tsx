"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useApi, useToast } from "@/components/ui";

/** SR 전산화본 가져오기(관리자): 원본 PDF + 전산화 PPT → 쪽별 검수 후보. 판독불명 칸은 그대로 두고 지정 검토자가 원본과 비교해 승인. */
export default function SrTranscriptImport() {
  const toast = useToast();
  const people = useApi<any>("/api/admin/sr-transcript/reviewers");
  const [pdf, setPdf] = useState<File | null>(null);
  const [pptx, setPptx] = useState<File | null>(null);
  const [reviewer, setReviewer] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<any>(null);

  const go = async () => {
    if (!pdf || !pptx || !reviewer) return toast("원본 PDF, 전산화 PPT, 검토자를 모두 선택하세요");
    if (!confirm("원본 PDF 를 쪽별 검수 후보로 올립니다. 정식 리포트는 검토자가 승인해야 만들어집니다. 진행할까요?")) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("pdf", pdf, pdf.name); fd.append("pptx", pptx, pptx.name); fd.append("reviewer_id", reviewer);
      setRes(await api.form("/api/admin/sr-transcript/import", fd));
      toast("검수 후보를 만들었습니다");
    } catch (e) { toast(errMsg(e)); } finally { setBusy(false); }
  };

  return <div className="page">
    <div className="page-head"><div><h1>SR 전산화본 가져오기</h1>
      <p>원본 서비스 리포트 PDF 와 전산화 PPT(슬라이드 1장 = 원본 1쪽)를 올리면 쪽마다 검수 후보가 만들어집니다. 판독불명·추정 칸은 비워 둔 채 남기고,
        지정한 검토자의 에이전트 화면에 '원본 대조 검수·승인' 지시가 올라갑니다. 승인 전에는 정식 리포트가 아닙니다.</p></div></div>
    <div className="card" style={{ display: "grid", gap: 12, maxWidth: 640 }}>
      <label>원본 PDF <input type="file" accept=".pdf" onChange={e => setPdf(e.target.files?.[0] || null)} /></label>
      <label>전산화 PPT(.pptx) <input type="file" accept=".pptx" onChange={e => setPptx(e.target.files?.[0] || null)} /></label>
      <label>검토·승인자
        <select value={reviewer} onChange={e => setReviewer(e.target.value)}>
          <option value="">선택</option>
          {(people.data?.items || []).map((u: any) => <option key={u.user_id} value={u.user_id}>{u.name}{u.department ? ` · ${u.department}` : ""}{u.role === "ADMIN" ? " (관리자)" : ""}</option>)}
        </select>
      </label>
      <div><button className="btn primary" disabled={busy} onClick={go}>{busy ? "만드는 중…" : "검수 후보 만들기"}</button></div>
    </div>
    {res && <div className="card" style={{ marginTop: 16 }}>
      <h3>결과</h3>
      <p>원본 {res.pages}쪽 → 검수 후보 {res.candidates.length}건 · 검토자 {res.reviewer}{res.unmapped ? ` · 위치를 알 수 없는 값 ${res.unmapped}개(반영 안 함)` : ""}</p>
      <p className="note">상태: {Object.entries(res.status_counts || {}).map(([k, v]) => `${k === "VERIFIED" ? "검증 통과" : k === "NEEDS_INPUT" ? "보완 필요" : k === "FAILED" ? "검증 실패" : k} ${v}건`).join(" · ")}</p>
      <p><Link href="/review">원본 비교 검수 목록 열기</Link></p>
    </div>}
  </div>;
}
