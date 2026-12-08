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

const EMAIL_RE = /^[^\s@,;<>"]+@[^\s@,;<>"]+\.[^\s@,;<>"]+$/;

export function ReportPdfButtons({ reportId, code }: { reportId: string; code: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <a className="btn" href={`/api/reports/${reportId}/pdf`} target="_blank" rel="noreferrer">PDF 보기</a>
      <button className="btn" onClick={() => setOpen(true)}>PDF 메일 보내기</button>
      {open && <MailModal reportId={reportId} code={code} onClose={() => setOpen(false)} />}
    </>
  );
}

function MailModal({ reportId, code, onClose }: { reportId: string; code: string; onClose: () => void }) {
  const me = useMe();
  const [from, setFrom] = useState<string>(me?.email || "");
  useEffect(() => { if (me?.email) setFrom((f) => f || me.email); }, [me?.email]);
  const [to, setTo] = useState("");
  const [cc, setCc] = useState<string[]>(["", "", "", "", ""]);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const ccFilled = cc.map((x) => x.trim()).filter(Boolean);
  const bad = [from.trim(), to.trim(), ...ccFilled].filter((x) => x && !EMAIL_RE.test(x));
  const canSend = !busy && !!to.trim() && bad.length === 0;

  async function send() {
    setBusy(true);
    setMsg(null);
    try {
      const r = await api.post<{ sent: boolean; recipient_count: number }>(`/api/reports/${reportId}/email`,
        { to: to.trim(), cc: ccFilled, reply_to: from.trim() || null, subject: subject.trim() || null, message: message.trim() || null });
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
    <Modal title={`${code} PDF 메일 보내기`} onClose={onClose}>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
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
        <div className="note">첨부: {code}.pdf · 회사 메일 계정으로 발송되고 받는 사람에게는 보낸 직원 이름이 표시되며, 답장은 &lsquo;보내는 메일&rsquo;로 갑니다. 발송 기록은 감사 로그에 남습니다(주소·본문은 저장하지 않음).</div>
        <div className="row">
          <button className="btn pri" disabled={!canSend} onClick={send}>{busy ? "보내는 중…" : "메일 보내기"}</button>
        </div>
        {msg && <div className={msg.ok ? "state" : "state err"} role="status">{msg.text}</div>}
      </div>
    </Modal>
  );
}
