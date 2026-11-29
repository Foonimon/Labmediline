"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, Pill, useToast } from "./ui";

export function DirectSourcePanel({sessionId, documentId, enabled=true, onRegistered}:{
  sessionId:string; documentId?:string; enabled?:boolean; onRegistered?:()=>void
}){
  const [rows,setRows]=useState<any[]>([]);
  const [busy,setBusy]=useState<string|null>(null);
  const [error,setError]=useState("");
  const toast=useToast();
  const load=async()=>{
    if(!sessionId||!enabled)return;
    const q=new URLSearchParams({session_id:sessionId});
    if(documentId)q.set("document_id",documentId);
    try{
      const d=await api.get("/api/direct-records/eligible?"+q.toString());
      setRows(d.items||[]);setError("");if((d.items||[]).some((x:any)=>x.status==="REGISTERED"))onRegistered?.();
    }catch(e){setError(errMsg(e))}
  };
  useEffect(()=>{setRows([]);setError("");void load()},[sessionId,documentId,enabled]); // eslint-disable-line react-hooks/exhaustive-deps
  const register=async(c:any)=>{
    setBusy(c.candidate_id);
    try{
      const result=await api.post("/api/direct-records",{candidate_id:c.candidate_id,expected_version:c.version,session_id:sessionId});
      if(result.registration_status!=="REGISTERED")throw Error("DB 등록 확인 실패");
      toast("직원 직접 등록 완료 · 총괄 AI 검수 대기");
      await load();onRegistered?.();
    }catch(e){toast(errMsg(e),true)}finally{setBusy(null)}
  };
  if(!enabled)return null;
  return <section className="col" style={{gap:6,marginTop:8}}>
    <div className="row"><b>직원 직접 등록</b><button type="button" className="btn sm" onClick={load}>추출 상태 갱신</button><Link href="/direct-records" className="btn sm">등록 자료 조회</Link></div>
    <p className="note">QC·Cal·서비스리포트는 기본 검증 통과 후 실제 DB에 저장합니다. 독립 AI 검수 완료와는 별도입니다.</p>
    {error&&<div className="note">{error}</div>}
    {!rows.length&&!error&&<div className="note">등록 가능한 추출 후보가 아직 없습니다. 원본 처리와 식별 상태를 확인하세요.</div>}
    {rows.map(c=><div className="src" key={c.candidate_id}>
      <div className="row" style={{justifyContent:"space-between"}}><b>{c.record_type}</b>
        <Pill kind={c.status==="REGISTERED"?"p-ok":c.status==="VERIFIED"?"p-info":"p-warn"}>{c.status==="REGISTERED"?"등록 완료 · AI 검수 대기":c.status==="VERIFIED"?"기본 검증 통과":"확인 필요"}</Pill>
      </div>
      <div className="note">{Object.entries(c.fields||{}).map(([k,v])=>k+": "+String(v)).join(" · ")}</div>
      {c.status==="VERIFIED"&&<button type="button" className="btn sm pri" disabled={busy!==null} onClick={()=>register(c)}>{busy===c.candidate_id?"등록 중":"DB 직접 등록"}</button>}
      {c.status==="REGISTERED"&&<div className="note">실제 등록 ID: {c.registration?.qc_id||c.registration?.cal_id||c.registration?.report_id}</div>}
      {!["REGISTERED","VERIFIED"].includes(c.status)&&<div className="note">원본·후보는 보존됩니다. 미확인 항목이나 오류를 확인해야 등록할 수 있습니다.</div>}
    </div>)}
  </section>
}
