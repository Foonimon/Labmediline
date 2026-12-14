"use client";
import { useEffect, useState } from "react";
import { qs } from "@/lib/api";
import { Guard, Pager, useApi } from "@/components/ui";
import { useMe } from "@/components/Shell";
import { MasterChangeCard, McStatus } from "@/components/MasterChange";

export default function Changes() {
  const me = useMe();
  const admin = me?.role === "ADMIN";
  const [status, setStatus] = useState(admin ? "PROPOSED" : "");
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => { const id = new URLSearchParams(location.search).get("id"); if (id) setSel(id); }, []);
  const q = useApi<any>("/api/master-changes" + qs({ status, page, page_size: 20, mine: !admin, t: tick }), [tick]);
  return (
    <>
      <div className="head"><div><h1>거래처·장비 정보 정정 요청</h1>
        <p>Master 는 초안입니다. 모든 직원이 채팅·화면에서 거래처·장비를 바로 등록·정정할 수 있습니다(Owner 2026-12-14). 이전 값·변경자는 이력으로 보존되고 Hermes 가 Owner 에게 변경 내용을 보고합니다. 설치처 미연결 장비는 보류 상태로 두고 이 요청이나 원본 비교 검수에서 나중에 연결합니다.</p></div></div>
      <div className="split" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1.2fr)" }}>
        <section className="panel">
          <div className="row">
            <select className="input" aria-label="상태" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              <option value="">전체</option><option value="PROPOSED">승인 대기</option><option value="APPLIED">반영됨</option><option value="REJECTED">반려</option><option value="CANCELLED">취소</option>{!admin && <option value="DRAFT">작성 중</option>}
            </select>
            {!admin && <span className="note">본인 요청만 표시</span>}
          </div>
          <Guard q={q}>{(d) => d.total_count === 0 ? <div className="state">요청이 없습니다. 채팅에서 “○○ 장비 시리얼 잘못됐어, 실제는 △△야”처럼 말하면 요청 초안이 만들어집니다.</div> : (
            <>
              <div className="tbl"><table><thead><tr><th>요청</th><th>대상</th><th>항목</th><th>상태</th></tr></thead><tbody>
                {d.items.map((r: any) => (
                  <tr key={r.request_id} className="click" onClick={() => setSel(r.request_id)} style={r.request_id === sel ? { outline: "2px solid var(--ink)" } : undefined}>
                    <td className="mono">{r.code}<div className="note">{r.requested_by} · {r.source === "CHAT" ? "채팅" : "화면"}</div></td>
                    <td>{r.kind === "CREATE" ? <b>추가: {r.target_type === "CUSTOMER" ? "거래처" : "장비"}</b> : r.target_label || "미지정"}</td>
                    <td className="note">{Object.values(r.changes).map((v: any) => v.label).join(", ") || "—"}</td>
                    <td><McStatus s={r.status} /></td></tr>
                ))}
              </tbody></table></div>
              <Pager page={d.page} pages={d.pages} total={d.total_count} onPage={setPage} />
            </>
          )}</Guard>
        </section>
        <section className="panel">{sel ? <MasterChangeCard key={sel} id={sel} onChanged={() => setTick(tick + 1)} /> : <div className="state">요청을 선택하세요.</div>}</section>
      </div>
    </>
  );
}
