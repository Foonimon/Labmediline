"use client";
// 신청자용 진행 상태 + AI 사전 안내(Owner 2026-12-23). 신청 내용·직원 이름·직원 메모는 서버가 주지 않는다.
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type View = { request_no: number; status: string; guide_waiting: boolean; guide: string[]; caution: string; repair_in: string };

export function RequestGuide({ id, showNo }: { id: string; showNo?: boolean }) {
  const [v, setV] = useState<View | null>(null);
  const [gone, setGone] = useState(false);
  useEffect(() => {
    let t: ReturnType<typeof setTimeout>, stop = false;
    const tick = async () => {
      let wait = 30_000;
      try {
        const x = await api.get<View>(`/api/public/request/status/${encodeURIComponent(id)}`);
        if (stop) return;
        setV(x);
        if (x.guide_waiting) wait = 5_000;
      } catch (e) { if (e instanceof ApiError && [404, 422].includes(e.status)) { if (!stop) setGone(true); return; } }
      if (!stop) t = setTimeout(tick, wait);
    };
    tick();
    return () => { stop = true; clearTimeout(t); };
  }, [id]);
  if (gone) return <p>신청을 찾을 수 없습니다. 주소를 확인하거나 담당 직원에게 연락해 주세요.</p>;
  if (!v) return <p className="note">진행 상태를 불러오는 중…</p>;
  return <>
    {showNo && <p className="rq-no"><span>신청 번호</span><b>{v.request_no}</b></p>}
    <p>진행 상태: <b>{v.status}</b></p>
    {v.repair_in && <section className="rq-guide rq-repair-g" aria-live="polite"><h2>입고수리 안내</h2><p>{v.repair_in}</p></section>}
    {(v.guide_waiting || v.guide.length > 0) && <section className="rq-guide" aria-live="polite"><h2>AI 사전 안내</h2>
      {v.guide_waiting ? <p>직원이 연락드리기 전에 먼저 확인해 보실 내용을 AI가 정리하고 있습니다. 준비되면 여기에 나타납니다.</p> :
        <><p>직원이 연락드리기 전에 아래 내용을 먼저 확인해 보세요.</p><ol>{v.guide.map((g, i) => <li key={i}>{g}</li>)}</ol><p className="rq-warn">{v.caution}</p></>}</section>}
  </>;
}
