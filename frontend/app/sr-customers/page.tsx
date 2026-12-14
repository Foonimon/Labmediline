"use client";
// Owner 2026-12-14: 보완 필요 서비스리포트 거래처 후보 정리 — 원문 병원명 옆에 후보 거래처를 보여 주고 고르면 연결(정정 저장·재검증) 후 강제 승인까지.
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { errMsg, Guard, useApi, useToast } from "@/components/ui";
import { useMe } from "@/components/Shell";

export default function SrCustomers() {
  const q = useApi<any>("/api/admin/sr/customer-suggestions");
  const me = useMe();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const [done, setDone] = useState<Record<string, string>>({});
  const link = async (it: any, s: any, approve: boolean) => {
    setBusy(it.candidate_id);
    try {
      const n = await api.patch<any>(`/api/candidates/${it.candidate_id}`, { customer_id: s.customer_id, reason: `거래처 후보 목록에서 연결: ${s.name}` });
      let msg = `${s.name} 연결 → ${n.status === "VERIFIED" ? "검증 통과" : "보완 필요"}`;
      if (approve) {
        const r = await api.post<any>("/api/admin/sr/force-approve", { candidate_ids: [n.candidate_id], reason: `거래처 후보 목록에서 ${s.name} 연결 후 Owner 승인` });
        msg += r.approved ? ` · 승인 ${r.items[0].code}` : ` · 승인 안 됨: ${r.skipped.map((x: any) => x.message).join(" / ")}`;
      }
      setDone((d) => ({ ...d, [it.candidate_id]: msg })); toast(msg);
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(null); }
  };
  return (
    <>
      <div className="head"><div><h1>SR 거래처 후보</h1>
        <p>거래처가 정해지지 않은 서비스리포트 후보입니다. 원문 병원명과 비슷한 등록 거래처를 점수순으로 보여 줍니다 — 맞는 곳을 고르세요. 맞는 곳이 없으면 거래처를 새로 등록한 뒤 다시 여세요(대리점 경유는 &lsquo;대리점명(병원명)&rsquo;).</p></div>
        <div className="row"><Link className="btn" href="/review">검수 대기열</Link><Link className="btn" href="/records">＋ 새 거래처 등록</Link></div></div>
      <Guard q={q} what="후보 불러오는 중">{(d: any) => d.count === 0 ? <div className="state">거래처가 정해지지 않은 서비스리포트 후보가 없습니다.</div> : (
        <section className="panel"><div className="tbl"><table>
          <thead><tr><th>원본</th><th>원문 병원명 · 장비 · 방문일</th><th>거래처 후보 (점수 · 장비 수)</th></tr></thead>
          <tbody>{d.items.map((it: any) => (
            <tr key={it.candidate_id}>
              <td className="note"><Link href={`/review/${it.candidate_id}`}>{it.document ? `${it.document} p.${it.page ?? "?"}` : "채팅 등록"}</Link><br />{it.status === "VERIFIED" ? "검증 통과" : "보완 필요"}</td>
              <td><b>{it.hospital_raw || it.hospital || <span className="muted">병원명 없음</span>}</b>{it.hospital && it.hospital !== it.hospital_raw ? <div className="note">입력값: {it.hospital}</div> : null}
                <div className="note">{it.model || "장비 미기재"} · {it.visit_date || "방문일 없음"}</div></td>
              <td>{done[it.candidate_id] ? <span className="state">{done[it.candidate_id]}</span> : it.suggestions.length === 0 ? <span className="note">비슷한 등록 거래처 없음 — 새로 등록 필요</span> :
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>{it.suggestions.map((s: any) => (
                  <div key={s.customer_id} className="row" style={{ flexWrap: "wrap", gap: 6 }}>
                    <span>{s.name} <span className="note">({s.region || "-"}) · {Math.round(s.score * 100)}점 · 장비 {s.devices}대{s.model_match ? " · 모델 일치" : ""}</span></span>
                    <button className="btn sm" disabled={busy === it.candidate_id} onClick={() => link(it, s, false)}>연결</button>
                    {me?.is_owner && <button className="btn sm pri" disabled={busy === it.candidate_id} onClick={() => link(it, s, true)}>연결 + 승인</button>}
                  </div>))}</div>}</td>
            </tr>))}</tbody></table></div></section>)}</Guard>
    </>
  );
}
