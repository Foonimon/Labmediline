"""SMTP 메일 발송(서비스 리포트 PDF 첨부 등). 신규 유료 서비스 없음 — 회사가 이미 쓰는 SMTP 계정을 환경변수로만 연결한다.

REPORT_EMAIL_ENABLED=false(기본) 이거나 SMTP_HOST/SMTP_FROM 이 비어 있으면 MailNotConfigured — 발송한 척하지 않는다.
비밀번호는 환경변수(Railway 변수)에만 둔다. 본문·첨부는 저장하지 않는다.
"""
from __future__ import annotations

import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .config import get_settings

# 실무용 단순 검사: 공백·제어문자·쉼표 없음, 로컬@도메인.TLD (헤더 주입 차단)
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")
NOT_CONFIGURED_MSG = "메일 발송 설정이 없습니다 — 관리자 설정 필요"


class MailNotConfigured(RuntimeError):
    pass


class MailSendError(RuntimeError):
    pass


def valid_email(addr: str) -> bool:
    return bool(addr) and len(addr) <= 254 and EMAIL_RE.match(addr) is not None


def mail_configured() -> bool:
    s = get_settings()
    if not (s.report_email_enabled and s.smtp_from):
        return False
    if (s.mail_provider or "smtp").lower() == "resend":
        return bool(s.resend_api_key)
    return bool(s.smtp_host)


def _send_resend(s, frm: str, to, cc, reply_to, subject, body, attachments) -> None:
    """Resend HTTPS API(포트 443). Railway Hobby 의 SMTP 포트 차단 회피. 보내는 주소는 Resend 에서 인증한 도메인이어야 한다."""
    import base64
    import httpx
    payload = {"from": frm, "to": list(to), "subject": subject, "text": body}
    if cc:
        payload["cc"] = list(cc)
    if reply_to:
        payload["reply_to"] = reply_to
    if attachments:
        payload["attachments"] = [{"filename": n, "content": base64.b64encode(d).decode()} for n, d, _ in attachments]
    try:
        r = httpx.post("https://api.resend.com/emails", json=payload, timeout=s.smtp_timeout_seconds,
                       headers={"Authorization": f"Bearer {s.resend_api_key}"})
    except httpx.HTTPError as e:
        raise MailSendError(type(e).__name__) from e
    if r.status_code >= 300:
        try:
            msg = (r.json() or {}).get("message") or ""
        except ValueError:
            msg = ""
        raise MailSendError(f"Resend {r.status_code} {str(msg)[:120]}")


def send_mail(to: list[str], subject: str, body: str, attachments: list[tuple[str, bytes, str]] = (), *, cc: list[str] = (),
              reply_to: str | None = None, from_name: str | None = None) -> None:
    """attachments: (파일명, bytes, MIME 'type/subtype'). 실패 시 MailSendError(서버 응답 상세는 숨김)."""
    s = get_settings()
    if not mail_configured():
        raise MailNotConfigured(NOT_CONFIGURED_MSG)
    if not to or any(not valid_email(a) for a in [*to, *cc]) or (reply_to and not valid_email(reply_to)):
        raise ValueError("주소 형식 오류")
    from email.utils import formataddr, parseaddr
    msg = EmailMessage()
    # 회사 메일 계정 1개로 발송(SPF·DKIM 인증 통과), 표시 이름은 보낸 직원, 답장은 직원 메일로(Owner 2026-12-08)
    msg["From"] = formataddr((from_name, parseaddr(s.smtp_from)[1] or s.smtp_from)) if from_name else s.smtp_from
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=s.smtp_from.rsplit("@", 1)[-1].strip(">") or None)
    if (s.mail_provider or "smtp").lower() == "resend":
        return _send_resend(s, str(msg["From"]), to, cc, reply_to, subject, body, attachments)
    msg.set_content(body)
    for name, data, mime in attachments:
        maintype, subtype = mime.split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    try:
        if s.smtp_ssl:
            server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
        with server:
            if not s.smtp_ssl and s.smtp_starttls:
                server.starttls(context=ssl.create_default_context())
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            refused = server.send_message(msg, from_addr=parseaddr(s.smtp_from)[1] or s.smtp_from, to_addrs=[*to, *cc])
            if refused:
                raise MailSendError(f"수신 거부 {len(refused)}건")
    except MailSendError:
        raise
    except (smtplib.SMTPException, OSError) as e:
        raise MailSendError(type(e).__name__) from e
