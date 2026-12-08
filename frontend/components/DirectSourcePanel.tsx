"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { errMsg, Pill, useToast } from "./ui";

// 서버 등록 거부 코드별 직원용 사유. 서버가 필드까지 붙인 구체 사유를 보내면 그것을 우선한다(예: "원문 값과 정리 값 불일치: 방문일(발생 일시)").
const REASON: Record<string,string>={
  CUSTOMER_CONFIRMATION_REQUIRED:"거래처 확인 필요",DEVICE_CONFIRMATION_REQUIRED:"장비 확인 필요",
  SOURCE_VALUE_NOT_CONFIRMED:"수정 값 원본 확인 필요",SOURCE_VALUE_MISMATCH:"원문 값과 정리 값 불일치",
  DEVICE_SOURCE_MISMATCH:"장비 S/N 불일치",DATE_UNKNOWN:"방문일 해석 불가",VALUE_NOT_LOSSLESS:"수치 저장 손실",
  SOURCE_MISSING:"원본 근거 없음",SOURCE_FILE_UNAVAILABLE:"원본 파일을 읽을 수 없음",SOURCE_FILE_CHANGED:"원본 파일 변경됨",
  SOURCE_MESSAGE_SCOPE_MISMATCH:"근거 대화 범위 불일치",VERSION_CONFLICT:"후보가 갱신됨 — 추출 상태 갱신 후 다시 시도",
  BASIC_VALIDATION_REQUIRED:"기본 검증 미통과",VALIDATION_BLOCKED:"등록 직전 재검증 차단",NOT_VERIFIED:"기본 검증 미통과",
  REPORT_REVISION_VIA_REVIEW:"이미 등록된 리포트의 새 버전 — 검수에서 개정",NOT_FOUND:"등록 대상 없음(본인 원본만)",
};
function regReason(e:unknown){
  if(!(e instanceof ApiError))return errMsg(e);
  const generic=!e.message||e.message==="등록 조건을 확인해 주세요";
  return (generic?(REASON[e.code]||"등록 조건을 확인해 주세요"):e.message)+" ("+e.code+")";
}

export function DirectSourcePanel({sessionId, documentId, enabled=true, onRegistered}:{
  sessionId:string; documentId?:string; enabled?:boolean; onRegistered?:()=>void
}){
  const [rows,setRows]=useState<any[]>([]);
  const [busy,setBusy]=useState<string|null>(null);
  const [error,setError]=useState("");
  const [fails,setFails]=useState<Record<string,string>>({});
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
    setBusy(c.candidate_id);setFails(f=>({...f,[c.candidate_id]:""}));
    try{
      const result=await api.post("/api/direct-records",{candidate_id:c.candidate_id,expected_version:c.version,session_id:sessionId});
      if(result.registration_status!=="REGISTERED")throw Error("DB 등록 확인 실패");
      toast("직원 직접 등록 완료 · 총괄 AI 검수 대기");
      await load();onRegistered?.();
    }catch(e){const m=regReason(e);setFails(f=>({...f,[c.candidate_id]:m}));toast("등록 실패 — "+m,true)}finally{setBusy(null)}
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
      {c.status==="VERIFIED"&&fails[c.candidate_id]&&<div className="note" role="alert" style={{whiteSpace:"pre-wrap"}}>등록 안 됨: {fails[c.candidate_id]}</div>}
      {c.status==="REGISTERED"&&<div className="note">실제 등록 ID: {c.registration?.qc_id||c.registration?.cal_id||c.registration?.report_id}</div>}
      {!["REGISTERED","VERIFIED"].includes(c.status)&&<div className="note">원본·후보는 보존됩니다. 미확인 항목이나 오류를 확인해야 등록할 수 있습니다.</div>}
    </div>)}
  </section>
}
