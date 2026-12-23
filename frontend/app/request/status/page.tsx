"use client";
// 신청자가 저장해 둔 주소로 다시 보는 화면. 조회 값은 # 뒤에 두어 접속 기록에 남지 않게 한다.
import { useEffect, useState } from "react";
import { RequestGuide } from "@/components/RequestGuide";

export default function RequestStatusPage() {
  const [id, setId] = useState<string | null>(null);
  useEffect(() => {
    const read = () => setId(location.hash.slice(1));
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  return <main className="rq"><h1>점검 신청 상태</h1>
    {id === null ? null : id ? <RequestGuide key={id} id={id} showNo /> : <p>신청할 때 받은 주소로 열어 주세요.</p>}
    <a className="btn" href="/request">새로 신청하기</a></main>;
}
