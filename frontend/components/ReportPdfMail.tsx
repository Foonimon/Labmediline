"use client";
/**
 * 서비스 리포트 PDF 보기 · 메일 전송 (Owner 2026-12-08)
 * - PDF 보기: GET /api/reports/{id}/pdf 를 새 탭에서 연다(쿠키 인증, 권한은 리포트 상세와 같음).
 * - 메일 보내기(일반 메일처럼, Owner 2026-12-08): 보내는 메일(답장 주소)·받는 메일 1개 필수·참조 최대 5개·제목·본문. 서버 SMTP 미설정이면 서버 안내 문구를 그대로 보여 준다.
 */
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Modal, errMsg } from "@/components/ui";
import { useMe } from "@/components/Shell";
import { SignaturePad } from "@/components/SignaturePad";

const EMAIL_RE = /^[^\s@,;<>"]+@[^\s@,;<>"]+\.[^\s@,;<>"]+$/;

export function ReportPdfButtons({ reportId, code }: { reportId: string; code: string }) {
  const [open, setOpen] = useState<"view" | "send" | null>(null);
  const [tick, setTick] = useState(0);
  return (
    <>
      <button className="btn" onClick={() => setOpen("view")}>PDF 보기·고객 서명</button>
      <button className="btn" onClick={() => setOpen("send")}>PDF 보내기(서명·공유·메일)</button>
      <SignedList reportId={reportId} tick={tick} />
      {open && <MailModal reportId={reportId} code={code} mode={open} onClose={() => { setOpen(null); setTick((t) => t + 1); }} />}
    </>
  );
}

/** 보관된 고객 서명본 PDF(Owner 2026-12-09) */
function SignedList({ reportId, tick }: { reportId: string; tick: number }) {
  const [items, setItems] = useState<any[]>([]);
  useEffect(() => { api.get(`/api/reports/${reportId}/signed`).then((r) => setItems(r.items)).catch(() => setItems([])); }, [reportId, tick]);
  if (!items.length) return null;
  return (
    <details className="note" style={{ display: "inline-block" }}><summary>서명본 {items.length}건</summary>
      {items.map((x) => <div key={x.signed_id}><a href={`/api/reports/${reportId}/signed/${x.signed_id}`} target="_blank" rel="noreferrer">
        {x.signed_on || (x.at || "").slice(0, 10)} · {x.signer || "성명 미기재"} · 작성 {x.by || ""}</a></div>)}
    </details>
  );
}

function MailModal({ reportId, code, onClose, mode = "send" }: { reportId: string; code: string; onClose: () => void; mode?: "view" | "send" }) {
  const me = useMe();
  const [from, setFrom] = useState<string>(me?.email || "");
  useEffect(() => { if (me?.email) setFrom((f) => f || me.email); }, [me?.email]);
  const [to, setTo] = useState("");
  const [cc, setCc] = useState<string[]>(["", "", "", "", ""]);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  // Owner 2026-12-09: 메일 주소 입력 전, 휴대폰 화면에서 고객 터치 서명 → PDF '고객 확인' 칸에 들어감(서버 저장 안 함)
  const [step, setStep] = useState<"sign" | "mail" | "done">("sign");
  const [sig, setSig] = useState<string | null>(null);
  const [signer, setSigner] = useState("");
  const [skipSig, setSkipSig] = useState(false);
  const [signedId, setSignedId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  async function saveSigned() {   // 서명 완료 → 서명본 PDF 서버 보관 → 메일 단계
    if (!sig) return;
    setSaving(true); setMsg(null);
    try {
      const r = await api.post<{ signed_id: string }>(`/api/reports/${reportId}/signed`, { customer_signature: sig, customer_signer: signer.trim() || null });
      setSignedId(r.signed_id); setSkipSig(false); setStep(mode === "view" ? "done" : "mail");
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) + " — 메일 첨부에는 서명이 들어갑니다." });
      setSignedId(null); setSkipSig(false); setStep("mail");
    } finally { setSaving(false); }
  }
  async function preview() {
    // 휴대폰(Owner 2026-12-09): 새 탭에 PDF 데이터를 여는 방식은 모바일 브라우저가 막는다 → 파일로 내려받아 기기 PDF 보기로 연다.
    if (!sig) return;
    setMsg(null);
    try {
      const res = await fetch(`/api/reports/${reportId}/pdf`, { method: "POST", credentials: "same-origin", cache: "no-store",
        headers: { "Content-Type": "application/json", "X-Requested-With": "labmediline" }, body: JSON.stringify({ customer_signature: sig, customer_signer: signer.trim() || null }) });
      if (!res.ok) { const j = await res.json().catch(() => null); throw new Error(j?.detail?.message || `요청 실패 (${res.status})`); }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url; a.download = `${code}-서명본-미리보기.pdf`; a.rel = "noopener";
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      setMsg({ ok: true, text: "서명 넣은 PDF 를 내려받았습니다 — 다운로드 알림이나 파일 앱에서 여세요." });
    } catch (e) { setMsg({ ok: false, text: errMsg(e) }); }
  }


  // Owner 2026-12-14: 휴대폰 공유로 보내기 — 서명본 PDF 를 메일플러그 앱·기본 메일·카카오톡 등으로 직원 본인 계정에서 전송(서버 메일 설정 불필요).
  // 아이폰 사파리는 탭 직후에만 공유 창을 열 수 있어 PDF 를 미리 받아 둔다.
  const [shareFile, setShareFile] = useState<File | null>(null);
  const [shareErr, setShareErr] = useState<string | null>(null);
  useEffect(() => {
    if (step !== "mail") return;
    let alive = true;
    setShareFile(null); setShareErr(null);
    (async () => {
      try {
        const res = signedId ? await fetch(`/api/reports/${reportId}/signed/${signedId}`, { credentials: "same-origin", cache: "no-store" })
          : !skipSig && sig ? await fetch(`/api/reports/${reportId}/pdf`, { method: "POST", credentials: "same-origin", cache: "no-store",
              headers: { "Content-Type": "application/json", "X-Requested-With": "labmediline" }, body: JSON.stringify({ customer_signature: sig, customer_signer: signer.trim() || null }) })
          : await fetch(`/api/reports/${reportId}/pdf`, { credentials: "same-origin", cache: "no-store" });
        if (!res.ok) throw new Error(`PDF 준비 실패 (${res.status})`);
        const f = new File([await res.blob()], `${code}${!skipSig && sig ? "-서명본" : ""}.pdf`, { type: "application/pdf" });
        if (alive) setShareFile(f);
      } catch (e) { if (alive) setShareErr(errMsg(e)); }
    })();
    return () => { alive = false; };
  }, [step, signedId, skipSig, sig, reportId, code, signer]);
  const canShareFiles = typeof navigator !== "undefined" && !!navigator.share && (!shareFile || !navigator.canShare || navigator.canShare({ files: [shareFile] }));
  function shareNow() {
    if (!shareFile) return;
    const body = (message.trim() ? message.trim() + "\n\n" : "") + `${code} 서비스 리포트 PDF 를 첨부합니다.`;
    if (navigator.share && (!navigator.canShare || navigator.canShare({ files: [shareFile] }))) {
      navigator.share({ files: [shareFile], title: subject.trim() || `[서비스 리포트] ${code}`, text: body })
        .then(() => setMsg({ ok: true, text: "공유 창에서 보낼 앱을 골랐습니다 — 메일 앱에서 받는 사람을 넣고 전송하세요." }))
        .catch((e) => { if (e?.name !== "AbortError") setMsg({ ok: false, text: "공유하지 못했습니다: " + (e?.message || e) }); });
    } else {   // 공유 미지원(PC 브라우저 등): 파일로 내려받아 메일에 직접 첨부
      const url = URL.createObjectURL(shareFile);
      const a = document.createElement("a"); a.href = url; a.download = shareFile.name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      setMsg({ ok: true, text: "이 브라우저는 공유를 지원하지 않아 PDF 를 내려받았습니다 — 메일에 직접 첨부해 보내세요." });
    }
  }

  const ccFilled = cc.map((x) => x.trim()).filter(Boolean);
  const bad = [from.trim(), to.trim(), ...ccFilled].filter((x) => x && !EMAIL_RE.test(x));
  const canSend = !busy && !!to.trim() && bad.length === 0;

  async function send() {
    setBusy(true);
    setMsg(null);
    try {
      const r = await api.post<{ sent: boolean; recipient_count: number }>(`/api/reports/${reportId}/email`,
        { to: to.trim(), cc: ccFilled, reply_to: from.trim() || null, subject: subject.trim() || null, message: message.trim() || null,
          ...(skipSig ? {} : signedId ? { signed_id: signedId } : { customer_signature: sig, customer_signer: signer.trim() || null }) });
      setMsg({ ok: true, text: `${code} PDF 를 ${r.recipient_count}명에게 보냈습니다.` });
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    } finally {
      setBusy(false);
    }
  }

  const lab = { display: "flex", flexDirection: "column", gap: 4, fontSize: ".8rem", color: "var(--muted)" } as const;
  const field = (v: string) => ({ "aria-invalid": !!v.trim() && !EMAIL_RE.test(v.trim()) });
  return (
    <Modal title={mode === "view" ? `${code} PDF 보기·고객 서명` : `${code} PDF 보내기`} onClose={onClose}>
      {step === "sign" ? (
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="note"><b>1단계 · 고객 확인 서명</b> — 고객이 화면에 직접 서명하면 PDF 의 &lsquo;고객 확인&rsquo; 칸에 들어갑니다. 서명을 마치면 서명본 PDF 가 서버에 보관되고 리포트 화면 &lsquo;서명본&rsquo;에서 다시 볼 수 있습니다.</div>
        <label style={lab}>고객 성명 (선택)
          <input className="input" value={signer} maxLength={50} placeholder="예: 홍길동" onChange={(e) => setSigner(e.target.value)} /></label>
        <SignaturePad onChange={setSig} />
        <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
          <button className="btn" disabled={!sig} onClick={preview}>서명 넣은 PDF 미리보기</button>
          <button className="btn pri" disabled={!sig || saving} onClick={saveSigned}>{saving ? "서명본 저장 중…" : mode === "view" ? "서명 완료 → 서명본 저장" : "서명 완료(서명본 저장) → 보내기"}</button>
          {mode === "view" ? <a className="btn" href={`/api/reports/${reportId}/pdf`} target="_blank" rel="noreferrer">서명 없이 PDF 보기</a>
            : <button className="btn" onClick={() => { setSkipSig(true); setStep("mail"); }}>서명 없이 진행</button>}
        </div>
        {msg && <div className={msg.ok ? "state" : "state err"} role="status">{msg.text}</div>}
      </div>
      ) : step === "done" ? (
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="state" role="status">고객 서명본이 저장되었습니다{signer.trim() ? ` (${signer.trim()})` : ""} — 리포트 화면 &lsquo;서명본&rsquo; 목록에 추가됩니다. 서명을 다시 받으면 새 서명본이 하나 더 저장됩니다(이전 서명본 보존).</div>
        <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
          {signedId && <a className="btn pri" href={`/api/reports/${reportId}/signed/${signedId}`} target="_blank" rel="noreferrer">서명본 PDF 열기</a>}
          <button className="btn" onClick={() => setStep("mail")}>이 서명본 보내기(공유·메일)</button>
          <button className="btn" onClick={() => { setSignedId(null); setSig(null); setStep("sign"); }}>서명 다시 받기</button>
          <button className="btn" onClick={onClose}>닫기</button>
        </div>
      </div>
      ) : (
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="note"><b>2단계 · 보내기</b> — {skipSig || !sig ? "고객 서명 없음" : `고객 서명 포함${signer.trim() ? ` (${signer.trim()})` : ""}${signedId ? " · 서명본 서버 보관됨" : " · 서명본 보관 안 됨"}`} · <button className="btn sm" onClick={() => { setSignedId(null); setStep("sign"); }}>서명 다시 하기</button></div>
        <div className="panel" style={{ padding: 10, display: "flex", flexDirection: "column", gap: 6 }}>
          <button className="btn pri" disabled={!shareFile} onClick={shareNow}>
            {shareFile ? (canShareFiles ? "공유로 보내기 (메일플러그·메일 앱·카카오톡)" : "PDF 내려받기 (메일에 직접 첨부)") : shareErr ? "PDF 준비 실패" : "PDF 준비 중…"}</button>
          <span className="note">내 휴대폰의 메일 앱으로 보냅니다 — 보낸 메일함에 남고, 서버 메일 설정이 필요 없습니다.{shareErr ? ` (${shareErr})` : ""}</span>
        </div>
        <div className="note">또는 아래에서 사이트가 직접 발송(서버 메일 설정 필요)</div>
        <label style={lab}>보내는 메일 (답장 받을 주소)
          <input className="input" type="email" inputMode="email" value={from} placeholder="name@example.com" {...field(from)} onChange={(e) => setFrom(e.target.value)} /></label>
        <label style={lab}>받는 메일 (필수)
          <input className="input" type="email" inputMode="email" autoComplete="email" value={to} placeholder="customer@example.com" {...field(to)} onChange={(e) => setTo(e.target.value)} /></label>
        <details open={ccFilled.length > 0}><summary className="note">참조 (선택, 최대 5개)</summary>
          {cc.map((v, i) => (
            <input key={i} className="input" style={{ marginTop: 6 }} type="email" inputMode="email" value={v} placeholder={`참조 ${i + 1}`} {...field(v)}
              onChange={(e) => setCc(cc.map((x, j) => (j === i ? e.target.value : x)))} />
          ))}</details>
        <label style={lab}>제목 (비우면 기본 제목)
          <input className="input" value={subject} maxLength={200} placeholder={`[서비스 리포트] ${code}`} onChange={(e) => setSubject(e.target.value)} /></label>
        <label style={lab}>본문 (선택)
          <textarea className="input" rows={4} value={message} maxLength={4000} onChange={(e) => setMessage(e.target.value)} /></label>
        {bad.length > 0 && <div className="note" style={{ color: "var(--bad)" }}>이메일 형식을 확인하세요: {bad.join(", ")}</div>}
        <div className="note">첨부: {code}.pdf{!skipSig && sig ? "(고객 서명 포함)" : ""} · 회사 메일 계정으로 발송되고 받는 사람에게는 보낸 직원 이름이 표시되며, 답장은 &lsquo;보내는 메일&rsquo;로 갑니다. 발송 기록은 감사 로그에 남습니다(주소·본문은 저장하지 않음).</div>
        <div className="row">
          <button className="btn pri" disabled={!canSend} onClick={send}>{busy ? "보내는 중…" : "메일 보내기"}</button>
        </div>
        {msg && <div className={msg.ok ? "state" : "state err"} role="status">{msg.text}</div>}
      </div>
      )}
    </Modal>
  );
}
