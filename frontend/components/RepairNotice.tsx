"use client";
// 입고수리 알림(Owner 2026-12-23): 표시되면 모든 직원 화면 위에 한 번 뜨고(확인하면 닫힘), '오늘'·'온라인 접수'에는 끝날 때까지 남는다.
import Link from "next/link";
import { useEffect, useState } from "react";
import { useApi } from "./ui";

const id = (x: any) => `${x.request_id}@${x.at}`;

export function RepairAlert({ items, userId }: { items: any[]; userId: string }) {
  const key = `lml_repair_seen_${userId}`;
  const [seen, setSeen] = useState<string[] | null>(null);
  useEffect(() => { try { setSeen(JSON.parse(localStorage.getItem(key) || "[]")); } catch { setSeen([]); } }, [key]);
  const fresh = seen ? items.filter((x) => !x.marked_by_me && !seen.includes(id(x))) : [];
  if (!fresh.length) return null;
  const ok = () => { const all = items.map(id); setSeen(all); try { localStorage.setItem(key, JSON.stringify(all)); } catch {} };
  return <div className="rq-alert" role="alert"><b>입고수리 {fresh.length}건이 등록됐습니다</b>
    <ul>{fresh.slice(0, 3).map((x) => <li key={x.request_id}>{x.no}번 · {x.hospital} · {x.model}{x.by && ` (${x.by}님 표시)`}</li>)}</ul>{fresh.length > 3 && <span>외 {fresh.length - 3}건</span>}
    <div className="row" style={{ gap: 8 }}><button className="btn pri" onClick={ok}>확인했습니다</button><Link className="btn" href="/requests" onClick={ok}>온라인 접수 보기</Link></div></div>;
}

export function RepairStrip() {
  const { data, reload } = useApi<any>("/api/me/badges");
  useEffect(() => {
    const t = setInterval(reload, 60_000);
    window.addEventListener("lml:badges", reload);
    return () => { clearInterval(t); window.removeEventListener("lml:badges", reload); };
  }, [reload]);
  const items = data?.repair_in || [];
  if (!items.length) return null;
  return <section className="rq-strip" aria-label="입고수리 진행 중"><b>입고수리 진행 중 {items.length}건</b> <span>장비를 회사로 옮겨 수리하는 건입니다.</span>
    <ul>{items.map((x: any) => <li key={x.request_id}>{x.no}번 · {x.hospital} · {x.model} <small>{x.handler ? `${x.handler}님 담당` : "담당 미정"} · {x.state}</small></li>)}</ul></section>;
}
