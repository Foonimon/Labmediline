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
      <h2 className="t" style={{ marginTop: 12 }}>내 실무 업무</h2>
      <Guard q={q}>{(d: any) => <>{d.team && <section className="panel" style={{ marginBottom: 12 }}><header><h2>팀원 업무 상태 (실무 팀장 · {d.team_management?.department_scope})</h2></header>
          <p className="note">팀원별 미완료 실무 업무의 제목·상태·기한만 보입니다. 메모·대화는 보이지 않고, 권한 밖 거래처명은 숨깁니다.</p>
          <div className="tbl"><table><thead><tr><th>팀원</th><th className="r">진행 중</th><th className="r">미완료</th><th className="r">기한 지남</th><th className="r">후속</th><th>미완료 업무</th></tr></thead><tbody>
            {d.team.map((m: any) => <tr key={m.user_id}><td>{m.name}<div className="note">{m.department || "부서 미지정"}</div></td><td className="r">{m.in_progress}</td><td className="r">{m.open}</td>
              <td className="r">{m.overdue}</td><td className="r">{m.follow_up}</td>
              <td>{m.tasks.length ? m.tasks.map((t: any, i: number) => <div key={i} className="note" style={t.overdue ? { color: "var(--bad)" } : undefined}>{t.overdue ? "⚠ " : ""}{t.title}{t.customer ? ` · ${t.customer}` : ""} · {t.status}{t.due_date ? ` · ~${t.due_date}` : ""}</div>) : <span className="note">없음</span>}</td></tr>)}
          </tbody></table></div></section>}
          <p className="note">아래는 본인 실무 업무입니다.</p><TaskSummary summary={d.summary} /><TaskBoard items={d.items} reload={q.reload} /></>}</Guard>
    </>
  );
}
