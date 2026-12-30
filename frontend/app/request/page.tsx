"use client";
// 거래처가 로그인 없이 쓰는 장비 설치·AS 신청(Owner 2026-12-23). 회사 자료는 아무것도 보여 주지 않는다 — 보내기만 한다.
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { RequestGuide } from "@/components/RequestGuide";

type Info = { enabled: boolean; contact: string; retention_days: number; types: Record<string, { label: string; categories: Record<string, string> }>; states: Record<string, string>; pre_visit: Record<string, string>; max_photos: number };
const kstDay = (add = 0) => new Date(Date.now() + 9 * 3600_000 + add * 86400_000).toISOString().slice(0, 10);
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

const Req = () => <b className="rq-req" aria-hidden="true">*</b>;
function Field({ label, name, req, wide, ...p }: { label: string; name: string; req?: boolean; wide?: boolean } & React.InputHTMLAttributes<HTMLInputElement>) {
  return <label className={wide ? "rq-wide" : ""}><span>{label}{req && <Req />}</span><input className="input" name={name} required={req} maxLength={100} {...p} /></label>;
}
function Choice({ legend, name, options }: { legend: string; name: string; options: Record<string, string> }) {
  return <fieldset className="rq-choice"><legend>{legend}<Req /></legend>
    {Object.entries(options).map(([k, v]) => <label key={k}><input type="radio" name={name} value={k} required /><span>{v}</span></label>)}</fieldset>;
}
function Visit({ n, req }: { n: 1 | 2; req?: boolean }) {
  const [d, setD] = useState("");
  return <div className="rq-visit"><label><span>{n}순위 날짜{req && <Req />}</span>
      <input className="input" type="date" name={`visit${n}_date`} required={req} min={kstDay()} max={kstDay(180)} value={d} onChange={(e) => setD(e.target.value)} /></label>
    <label><span>시간{req && <Req />}</span><select className="input" name={`visit${n}_part`} required={req || !!d} defaultValue=""><option value="">선택</option><option value="AM">오전</option><option value="PM">오후</option></select></label></div>;
}

export default function RequestPage() {
  const [info, setInfo] = useState<Info | null>(null);
  const [loadErr, setLoadErr] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState<{ request_no: number; key: string } | null>(null);
  const [photos, setPhotos] = useState<File[]>([]);
  const key = useRef("");
  const formRef = useRef<HTMLFormElement>(null);
  const [filled, setFilled] = useState("");
  const [cat, setCat] = useState("");   // 신청 구분 — 설치 요청인지 AS 요청인지 이 칸으로만 정해진다
  const load = () => { setLoadErr(false); api.get<Info>("/api/public/request").then(setInfo).catch(() => setLoadErr(true)); };
  useEffect(() => { key.current = newKey(); load(); }, []);
  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (busy) return;
    const fd = new FormData(e.currentTarget);
    fd.set("client_key", key.current);
    fd.set("want_guide", fd.get("want_guide") ? "true" : "false");
    fd.set("consent", fd.get("consent") ? "true" : "false");
    photos.forEach((f) => fd.append("photos", f));
    setBusy(true); setErr("");
    try { setDone(await api.form<{ request_no: number; key: string }>("/api/public/request", fd)); window.scrollTo(0, 0); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "보내지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요. 적은 내용은 그대로 있습니다."); }
    finally { setBusy(false); }
  };
  const fromExcel = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f || !formRef.current) return;
    setErr(""); setFilled("");
    const fd = new FormData();
    fd.append("file", f);
    try {
      const { fields } = await api.form<{ fields: Record<string, string> }>("/api/public/request/excel", fd);
      const names = Object.keys(fields);
      if (!names.length) { setErr("엑셀에 적힌 내용이 없습니다. 양식을 채운 뒤 저장해서 올려 주세요."); return; }
      if (fields.category) setCat(fields.category);
      for (const n of names.filter((x) => x !== "category")) {
        const el = formRef.current.elements.namedItem(n);
        if (el instanceof RadioNodeList) el.value = fields[n];
        else if (el instanceof HTMLInputElement && el.type === "checkbox") el.checked = fields[n] === "true";
        else if (el instanceof HTMLInputElement && el.type === "date") {   // React 가 상태로 다루는 칸 — 입력 이벤트로 알려야 화면과 값이 맞는다
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(el, fields[n]);
          el.dispatchEvent(new Event("input", { bubbles: true }));
        } else if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement) el.value = fields[n];
      }
      setFilled(`엑셀에서 ${names.length}개 항목을 채웠습니다. 내용을 확인하고 동의한 뒤 보내 주세요.`);
    } catch (x) { setErr(x instanceof ApiError ? x.message : "엑셀을 읽지 못했습니다. 아래 칸에 직접 적어 주세요."); }
  };
  const pick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const max = info?.max_photos || 3;
    const all = [...photos, ...Array.from(e.target.files || [])];
    const ok = all.filter((f) => f.size <= 10 * 1024 * 1024);
    setErr(ok.length < all.length ? "10MB 가 넘는 사진은 뺐습니다." : ok.length > max ? `사진은 ${max}장까지만 보낼 수 있습니다.` : "");
    setPhotos(ok.slice(0, max));
    e.target.value = "";
  };
  if (loadErr) return <main className="rq"><h1>장비 설치·AS 신청</h1><p>화면을 불러오지 못했습니다.</p><button className="btn pri" onClick={load}>다시 불러오기</button></main>;
  if (!info) return <main className="rq"><p className="note">불러오는 중…</p></main>;
  if (!info.enabled) return <main className="rq"><h1>장비 설치·AS 신청</h1><p>지금은 온라인 신청을 받고 있지 않습니다. 담당 직원에게 전화로 연락해 주세요.</p></main>;
  if (done !== null) return <main className="rq" aria-live="polite">
    <h1>신청이 접수 대기에 들어갔습니다</h1>
    <p className="rq-no"><span>신청 번호</span><b>{done.request_no}</b></p>
    <p>직원이 내용을 확인한 뒤 적어 주신 연락처로 방문 일정을 알려 드립니다. 방문 희망일은 확정된 일정이 아닙니다.</p>
    {info.contact && <p>급한 문의: <b>{info.contact}</b></p>}
    <RequestGuide id={done.key} />
    <p>이 화면을 닫아도 <a href={`/request/status#${done.key}`}>신청 상태 화면</a>에서 다시 볼 수 있습니다. 링크를 저장해 두세요.</p>
    <button className="btn" onClick={() => { key.current = newKey(); setPhotos([]); setFilled(""); setCat(""); setDone(null); }}>다른 장비 신청하기</button></main>;
  const install = !!info.types?.INSTALL?.categories[cat];
  return <main className="rq">
    <h1>장비 설치·AS 신청</h1>
    <p>적어 주신 내용을 직원이 확인하고 연락드립니다. <b className="rq-req">*</b> 표시는 꼭 적어 주세요.{info.contact && <> 급한 문의: <b>{info.contact}</b></>}</p>
    <p className="rq-warn">환자 이름·등록번호 등 환자 정보는 적지 마세요. 사진에 보이면 가려 주세요.</p>
    <div className="rq-xl"><p>아래 칸에 바로 적거나, 엑셀 신청서를 작성해 올리면 칸이 채워집니다.</p>
      <div><a className="btn" href="/api/public/request/form.xlsx">엑셀 신청서 받기</a><label className="btn">작성한 엑셀 올리기<input type="file" accept=".xlsx" onChange={fromExcel} /></label></div>
      {filled && <p role="status"><b>{filled}</b></p>}</div>
    <form onSubmit={submit} ref={formRef}>
      <section><h2>무엇을 요청하시나요?</h2>
        {Object.entries(info.types || {}).map(([t, g]) => <fieldset className="rq-choice" key={t}><legend><b>{g.label}</b></legend>
          {Object.entries(g.categories).map(([k, v]) => <label key={k}><input type="radio" name="category" value={k} required checked={cat === k} onChange={() => setCat(k)} /><span>{v}</span></label>)}</fieldset>)}
      </section>
      <section><h2>신청하는 곳</h2><div className="rq-grid">
        <Field label="기관명(병원명)" name="hospital" req minLength={2} maxLength={200} autoComplete="organization" />
        <Field label="부서(검사실)" name="department" />
        <Field label="신청인" name="requester" req minLength={2} autoComplete="name" />
        <Field label="연락처" name="phone" req type="tel" inputMode="tel" maxLength={20} pattern="\+?[0-9][0-9 \(\)\-]{7,19}" title="숫자와 - 만 적어 주세요" autoComplete="tel" />
        <Field label="이메일" name="email" type="email" maxLength={254} autoComplete="email" />
        <Field label="방문 주소" name="address" req wide minLength={4} maxLength={300} autoComplete="street-address" />
      </div></section>
      <section><h2>장비</h2><div className="rq-grid">
        <Field label="장비 모델명" name="model" req />
        <Field label={install ? "설치할 위치" : "설치 위치"} name="location" />
      </div></section>
      <section><h2>요청 내용</h2>
        <fieldset className="rq-as" disabled={install} hidden={install}>
          <Choice legend="장비 상태" name="device_state" options={info.states} />
          <Field label="에러 코드" name="error_code" />
        </fieldset>
        <label><span>{install ? "설치 요청 내용" : "증상·요청 내용"}<Req /></span><textarea className="input" name="symptom" rows={5} required minLength={5} maxLength={2000} placeholder={install ? "예: 놓을 자리, 전원·급배수 준비 상태, 희망 시기" : undefined} /></label>
        <fieldset className="rq-as" disabled={install} hidden={install}>
          <Field label="언제부터, 얼마나 자주" name="occurred" placeholder="예: 어제 오후부터 가끔" />
          <label><span>직접 해 본 조치</span><textarea className="input" name="tried" rows={2} maxLength={1000} /></label>
        </fieldset>
        <label className="rq-check"><input type="checkbox" name="want_guide" /><span>AI 사전 안내 받기 (선택) — 직원이 연락드리기 전에 먼저 확인해 볼 내용을 신청 완료 화면에서 알려 드립니다.</span></label>
        <div className="rq-photos"><span>사진 (최대 {info.max_photos}장)</span>
          {photos.map((f, i) => <div key={i}><span>{f.name}</span><button type="button" className="btn sm" aria-label={`${f.name} 빼기`} onClick={() => setPhotos(photos.filter((_, j) => j !== i))}>빼기</button></div>)}
          {photos.length < info.max_photos && <label className="btn">사진 고르기<input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={pick} /></label>}</div>
      </section>
      <section><h2>방문 희망일</h2><Choice legend="사전 방문이 필요한가요?" name="pre_visit" options={info.pre_visit} /><Visit n={1} req /><Visit n={2} />
        <Field label="방문할 때 참고할 점" name="visit_note" maxLength={300} placeholder="예: 점심시간 제외, 주차 안내" /></section>
      <section><h2>개인정보 수집·이용 동의</h2>
        <ul><li>항목: 신청인 이름, 연락처, 이메일(선택), 방문 주소, 첨부 사진</li><li>목적: 신청 접수와 방문 연락. 증상 내용은 AI 사전 검토에 쓰이며 이름·연락처·주소·사진은 AI에 보내지 않습니다.</li><li>보유 기간: 신청일부터 {info.retention_days}일, 이후 삭제</li><li>동의하지 않을 수 있으며, 이 경우 온라인 신청은 할 수 없습니다.</li></ul>
        <label className="rq-check"><input type="checkbox" name="consent" required /><span>위 내용에 동의합니다<Req /></span></label></section>
      <div className="rq-hp" aria-hidden="true"><input name="lm_extra" tabIndex={-1} autoComplete="off" /></div>
      {err && <p className="rq-err" role="alert">{err}</p>}
      <button className="btn pri rq-send" disabled={busy}>{busy ? "보내는 중…" : `${install ? "설치" : cat ? "AS" : "온라인"} 신청 보내기`}</button>
    </form></main>;
}
