"use client";
import { useState } from "react";
import Link from "next/link";
import { api,qs } from "@/lib/api";
import { Guard, Pager, Pill, useApi, useToast, errMsg } from "@/components/ui";
import { DirectSourcePanel } from "@/components/DirectSourcePanel";
import { useMe } from "@/components/Shell";

export default function DirectRecords(){
  const [type,setType]=useState(""),[page,setPage]=useState(1);
  const [file,setFile]=useState<File|null>(null),[uploadType,setUploadType]=useState("QC_CAL");
  const [source,setSource]=useState<{sessionId:string,documentId:string}|null>(null);
  const [busy,setBusy]=useState(false);
  const q=useApi<any>("/api/direct-records"+qs({record_type:type,page,page_size:20}));
  const toast=useToast();
  const upload=async()=>{
    if(!file)return;
    setBusy(true);
    try{
      const s=await api.post("/api/sessions",{title:"직원 업무 자료 등록"});
      const f=new FormData();f.append("files",file);f.append("data_type",uploadType);f.append("direct_register","true");
      const d=await api.form("/api/sessions/"+s.session_id+"/attachments",f);
      const x=d.items?.[0];if(!x?.document_id)throw Error(x?.detail||"원본 등록 실패");
      setSource({sessionId:s.session_id,documentId:x.document_id});
      toast("원본 저장 · 기본 검증 통과 자료는 자동 등록, 오류·미확인은 보완 필요");
    }catch(e){toast(errMsg(e),true)}finally{setBusy(false)}
  };
  return <>
    <div className="head"><div><h1>직원 등록 업무 자료</h1><p>실제 PostgreSQL 등록 결과 · 서비스리포트는 등록 즉시 사내 DB 반영(관리자·팀장 수정 가능), QC/Cal 은 독립 검수 상태 분리</p></div><div className="row"><SyncReportsButton /><Link href="/reports" className="btn">기존 승인 자료</Link></div></div>
    <section className="panel">
      <h2>원본 파일 등록</h2>
      <div className="row"><select aria-label="자료 유형" value={uploadType} onChange={e=>setUploadType(e.target.value)}>
        <option value="QC_CAL">QC·Cal</option><option value="SERVICE_REPORT">서비스리포트</option></select>
        <input type="file" aria-label="원본 첨부" accept=".png,.jpg,.jpeg,.pdf,.xlsx,.xls" onChange={e=>setFile(e.target.files?.[0]||null)}/>
        <button className="btn pri" disabled={!file||busy} onClick={upload}>원본 업로드</button></div>
      {source&&<><p className="note">원본 추출 및 직접 등록 상태를 갱신하거나 <Link href={"/chat?s="+source.sessionId}>관련 채팅</Link>에서 이어서 확인하세요.</p>
        <DirectSourcePanel {...source} onRegistered={q.reload}/></>}
    </section>
    <section className="panel">
      <div className="row"><h2>등록 자료</h2><Pill kind="p-ok">Hermes 사후 검수 운영 중</Pill></div>
      <p className="note">직원 등록 자료(서비스리포트·QC/Cal)는 등록 즉시 사내 DB·확정 통계에 반영되고, Hermes 가 사후 검수합니다(Owner 2026-12-15).</p>
      <select aria-label="등록 자료 유형" value={type} onChange={e=>{setType(e.target.value);setPage(1)}}>
        <option value="">전체</option><option value="QC">QC</option><option value="CAL">Cal</option><option value="SERVICE_REPORT">서비스리포트</option>
      </select>
      <Guard q={q}>{d=><>
        <div className="tbl"><table><thead><tr><th>유형</th><th>거래처 / 장비</th><th>실제 저장값</th><th>등록 / 검수</th></tr></thead><tbody>
          {d.items.map((x:any)=><tr key={x.candidate_id}><td>{x.record_type}</td><td>{x.customer_name}<div className="note">{x.device_model||"장비 미확인"}</div></td>
            <td>{Object.entries(x.record||{}).filter(([k])=>!k.endsWith("_id")&&!k.startsWith("approved_")).map(([k,v])=><div key={k}>{k}: {v==null?"미기재":String(v)}</div>)}</td>
            <td><Pill kind="p-ok">DB 등록 완료 · 확정 통계 반영</Pill><div>{({PENDING_AI:<Pill kind="p-warn">Hermes 검수 대기</Pill>,AI_REVIEWED:<Pill kind="p-ok">Hermes 검수 완료(이상 없음)</Pill>,REVIEW_REQUIRED:<Pill kind="p-bad">직원 확인 필요</Pill>} as Record<string,any>)[x.review_status]||<Pill>{x.review_status}</Pill>}</div>
              <div className="note">{x.registered_at}</div>{x.session_id&&<Link href={"/chat?s="+x.session_id}>관련 채팅</Link>}</td></tr>)}
          {!d.items.length&&<tr><td colSpan={4}>조회 가능한 직원 등록 자료가 없습니다.</td></tr>}
        </tbody></table></div>
        <Pager page={page} pages={d.pages} total={d.total_count} onPage={setPage}/>
      </>}</Guard>
    </section>
  </>
}


// Owner 2026-12-08: 이전에 등록된(검수 대기였던) 직원 직접 등록 서비스리포트를 CBR 장애 사례·공용 기억에 연결(여러 번 눌러도 중복 없음)
function SyncReportsButton() {
  const me = useMe();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (me?.role !== "ADMIN") return null;
  return <button className="btn" disabled={busy} onClick={async () => {
    setBusy(true);
    try { const r = await api.post("/api/reports/direct/sync"); toast(`직원 등록 서비스리포트 ${r.reports}건을 사내 DB(CBR·공용 기억)에 연결했습니다`); }
    catch (e) { toast(errMsg(e)); } finally { setBusy(false); }
  }}>{busy ? "연결 중…" : "기존 직원 등록 SR 사내 DB 연결"}</button>;
}
