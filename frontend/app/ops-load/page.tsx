"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, Pill, useToast } from "@/components/ui";

function Report({ r }: { r: any }) {
  return (
    <div className="tbl"><table><tbody>
      {Object.entries(r).map(([k, v]: any) => (
        <tr key={k}><th style={{ whiteSpace: "nowrap", verticalAlign: "top" }}>{k}</th>
          <td>{typeof v === "object" && v !== null ? Object.entries(v).map(([a, b]: any) => <div key={a}>{a}: <b>{typeof b === "object" ? JSON.stringify(b) : String(b)}</b></div>) : String(v)}</td></tr>
      ))}
    </tbody></table></div>
  );
}

export default function OpsLoad() {
  const toast = useToast();
  const [st, setSt] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [forceAll, setForceAll] = useState(false);
  const [rj, setRj] = useState({ confirm: "", reason: "운영 자료 재적재 전 일괄 반려" });
  const master = useRef<HTMLInputElement>(null);
  const sales = useRef<HTMLInputElement>(null);
  const poll = () => api.get("/api/ops/load").then(setSt).catch(() => {});
  useEffect(() => { poll(); const t = setInterval(poll, 3000); return () => clearInterval(t); }, []);
  const start = async () => {
    const m = master.current?.files?.[0];
    if (!m) { toast("거래처·장비 Master 파일을 선택하세요", true); return; }
    const fd = new FormData();
    fd.append("master", m);
    const s = sales.current?.files?.[0];
    if (s) fd.append("sales", s);
    fd.append("force_all", forceAll ? "true" : "false");
    setBusy(true);
    try { setSt(await api.form("/api/ops/load", fd)); toast("적재를 시작했습니다 — 수 분 걸립니다"); } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const running = st?.status === "RUNNING";
  return (
    <>
      <div className="head"><div><h1>운영 자료 적재</h1>
        <p>고객사 거래처·장비 Master(한 파일)와 매출명세서(참고, 선택)를 올리면 검증 → 거래처 승인 → 설치처 정규화 연결 → 장비 승인 → 매출 참고 적재까지 자동으로 진행합니다. 미연결·S/N 문제 장비는 삭제하지 않고 검수 대기로 남깁니다. 같은 파일을 다시 올려도 중복 적재되지 않습니다.</p></div></div>
      <section className="panel">
        <div className="row" style={{ flexWrap: "wrap", gap: 12 }}>
          <label>거래처·장비 Master (.xlsx) <input ref={master} type="file" accept=".xlsx,.xls" aria-label="Master 파일" disabled={running} /></label>
          <label>매출명세서 (.xlsx, 선택) <input ref={sales} type="file" accept=".xlsx,.xls" aria-label="매출명세 파일" disabled={running} /></label>
          <button className="btn primary" onClick={start} disabled={busy || running}>적재 시작</button>
        </div>
        <label className="tg" style={{ marginTop: 8 }}><input type="checkbox" checked={forceAll} disabled={running} onChange={(e) => setForceAll(e.target.checked)} />
          <b>전량 승인 모드</b> — 누락 정보가 있어도 모두 승인: 병원리스트에 없는 설치처는 장비 시트 병원명으로 거래처 등록(확인 필요 표시), S/N 없음은 임시 번호(NOSN-…), S/N 중복은 접미사(#2), 그 밖의 차단은 관리자 승인. 모든 보완 내용은 기록됩니다.</label>
        <p className="note">실제 회사 자료입니다. 이 시스템 밖으로 공유하지 마세요. 진행 중에는 다른 업로드를 하지 마세요.</p>
      </section>
      <section className="panel"><header><h2>미승인 후보 일괄 반려</h2></header>
        <p className="note">원본 비교 검수에 남아 있는 미승인 후보(검증 통과·보완 필요·실패)를 모두 반려합니다. 이미 승인된 거래처·장비와 원본 파일은 그대로입니다. 반려 후 정리본을 다시 적재하세요.</p>
        <div className="row" style={{ flexWrap: "wrap" }}>
          <input className="input" aria-label="반려 사유" value={rj.reason} onChange={(e) => setRj({ ...rj, reason: e.target.value })} style={{ minWidth: 280 }} />
          <input className="input" aria-label="확인 문구" placeholder="확인 문구: 전체 반려" value={rj.confirm} onChange={(e) => setRj({ ...rj, confirm: e.target.value })} />
          <button className="btn" disabled={running || rj.confirm !== "전체 반려"} onClick={async () => {
            try { const r = await api.post("/api/ops/reject-pending", rj); toast(`미승인 후보 ${r.rejected}건을 반려했습니다`); setRj({ ...rj, confirm: "" }); }
            catch (e) { toast(errMsg(e), true); }
          }}>전체 반려</button>
        </div>
      </section>
      <section className="panel">
        <header><h2>진행 상태</h2>
          {st && <Pill kind={st.status === "DONE" ? "p-ok" : st.status === "FAILED" ? "p-bad" : st.status === "RUNNING" ? "p-info" : "p-gray"}>{({ IDLE: "대기", RUNNING: "진행 중", DONE: "완료", FAILED: "실패" } as any)[st.status] || st.status}</Pill>}</header>
        {!st || st.status === "IDLE" ? <div className="state">아직 실행하지 않았습니다(서버 재시작 후에는 이전 기록이 보이지 않습니다).</div> : (
          <>
            <div className="note">파일: {st.master}{st.sales ? ` · ${st.sales}` : ""} · 시작 {st.started_at}{st.finished_at ? ` · 종료 ${st.finished_at}` : ""}</div>
            {running && <div className="state">현재 단계: <b>{st.step}</b></div>}
            {st.status === "FAILED" && <div className="state" style={{ color: "var(--bad, #b42318)" }}>실패: {st.error}</div>}
            {st.report && <Report r={st.report} />}
          </>
        )}
      </section>
    </>
  );
}
