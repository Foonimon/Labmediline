"use client";
import Link from "next/link";
import { Guard, useApi } from "@/components/ui";
import { TaskBoard, TaskSummary } from "@/components/PracticalTasks";
export default function WorkOverview(){const q=useApi<any>("/api/practical/team");return <><div className="head"><div><h1>업무 현황</h1><p>공통 실무 업무 데이터 · PostgreSQL 기준</p></div><div className="row"><Link href="/personal-agent" className="btn pri">내 업무 관리</Link><Link href="/dashboard" className="btn">팀 캘린더</Link><Link href="/" className="btn">기존 데이터 현황</Link></div></div><Guard q={q}>{d=><><p className="note">현재 조회 범위: 본인 업무. 팀장 권한 및 팀별 열람 범위는 Owner 결정 전이므로 다른 직원 업무는 노출하지 않습니다.</p><TaskSummary summary={d.summary}/><TaskBoard items={d.items} reload={q.reload}/></>}</Guard></>}
