"use client";
/**
 * 서비스 리포트 PDF 보기 · 메일 전송 (Owner 2026-12-08)
 * - PDF 보기: GET /api/reports/{id}/pdf 를 새 탭에서 연다(쿠키 인증, 권한은 리포트 상세와 같음).
 * - 메일 전송: 받는 사람 1개 필수 + 추가 3개 선택(총 4개, 중복 제거). 서버 SMTP 미설정이면 서버 안내 문구를 그대로 보여 준다.
 */
import { useState } from "react";
import { api } from "@/lib/api";
import { Modal, errMsg } from "@/components/ui";

const EMAIL_RE = /^[^\s@,;<>"]+@[^\s@,;<>"]+\.[^\s@,;<>"]+$/;

export function ReportPdfButtons({ reportId, code }: { reportId: string; code: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <a className="btn" href={`/api/reports/${reportId}/pdf`} target="_blank" rel="noreferrer">PDF 보기</a>
      <button className="btn" onClick={() => setOpen(true)}>PDF 메일 전송</button>
      {open && <MailModal reportId={reportId} code={code} onClose={() => setOpen(false)} />}
    </>
  );
}

function MailModal({ reportId, code, onClose }: { reportId: string; code: string; onClose: () => void }) {
  const [to, setTo] = useState<string[]>(["", "", "", ""]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const filled = to.map((x) => x.trim()).filter(Boolean);
  const bad = filled.filter((x) => !EMAIL_RE.test(x));
  const firstMissing = !to[0].trim();
  const canSend = !busy && !firstMissing && bad.length === 0;

  async function send() {
    const uniq = filled.filter((x, i) => filled.findIndex((y) => y.toLowerCase() === x.toLowerCase()) === i);
    setBusy(true);
    setMsg(null);
    try {
      const r = await api.post<{ sent: boolean; recipient_count: number }>(`/api/reports/${reportId}/email`, { to: uniq });
      setMsg({ ok: true, text: `${code} PDF 를 ${r.recipient_count}개 주소로 보냈습니다.` });
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={`${code} PDF 메일 전송`} onClose={onClose}>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {to.map((v, i) => (
          <label key={i} style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: ".8rem", color: "var(--muted)" }}>
            {i === 0 ? "받는 사람 (필수)" : `추가 받는 사람 ${i} (선택)`}
            <input className="input" type="email" inputMode="email" autoComplete="email" value={v} placeholder="name@example.com"
              aria-invalid={!!v.trim() && !EMAIL_RE.test(v.trim())}
              onChange={(e) => setTo(to.map((x, j) => (j === i ? e.target.value : x)))} />
          </label>
        ))}
        {bad.length > 0 && <div className="note" style={{ color: "var(--bad)" }}>이메일 형식을 확인하세요: {bad.join(", ")}</div>}
        <div className="note">첨부: {code}.pdf · 최대 4개 주소(중복은 한 번만 발송) · 발송 기록은 감사 로그에 남습니다(주소·본문은 저장하지 않음).</div>
        <div className="row">
          <button className="btn pri" disabled={!canSend} onClick={send}>{busy ? "전송 중…" : "메일 전송"}</button>
        </div>
        {msg && <div className={msg.ok ? "state" : "state err"} role="status">{msg.text}</div>}
      </div>
    </Modal>
  );
}
