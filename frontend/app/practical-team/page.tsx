"use client";
import Link from "next/link";
import { Guard, useApi } from "@/components/ui";
import { TaskBoard, TaskSummary } from "@/components/PracticalTasks";
import { TeamDays } from "@/components/TeamDays";

// 업무 현황(Owner 요청 2026-11-30): 팀원별 한 줄 D-1 / D-day / D+1 일정 + 아래에 본인 실무 업무
export default function WorkOverview() {
  const q = useApi<any>("/api/practical/team");
  return (
    <>
      <div className="head"><div><h1>업무 현황</h1><p>팀원별 어제·오늘·내일 일정 · 캘린더와 같은 PostgreSQL 일정 데이터</p></div>
        <div className="row"><Link href="/personal-agent" className="btn pri">내 업무 관리</Link><Link href="/dashboard" className="btn">캘린더</Link></div></div>
      <TeamDays />
      <h2 className="t" style={{ marginTop: 8 }}>내 실무 업무</h2>
      <Guard q={q}>{(d: any) => <><p className="note">개인 실무 업무는 본인 것만 표시합니다(팀장 열람 범위는 팀장 역할 도입 후 별도 적용).</p><TaskSummary summary={d.summary} /><TaskBoard items={d.items} reload={q.reload} /></>}</Guard>
    </>
  );
}
