"""서비스 리포트 PDF 보기·메일 전송(Owner 2026-12-08).

- GET  /api/reports/{id}/pdf   : 승인 정본 1건을 서비스 리포트지 양식 PDF 로(inline). 권한은 리포트 상세와 동일(조직 + 거래처 범위).
- POST /api/reports/{id}/email : 받는 메일 1개 필수 + 참조 최대 5개, 보내는 메일(Reply-To), 제목·본문 선택, PDF 첨부.
  SMTP 미설정/꺼짐이면 503 MAIL_NOT_CONFIGURED — 발송한 척하지 않는다. 발송마다 감사 기록(본문·주소 미저장, 수신자 수·결과만).
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import mailer
from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..models import AuditLog, CalEvent, QcResult, ServiceReport, User
from ..security import current_user
from ..sr_pdf import PdfFontMissing, render_service_report_pdf
from .common import err, parse_uuid, row
from .records import _check_customer, _report_dict

router = APIRouter(tags=["records"])
EMAIL_ACTION = "records.report_email"


def _load(db: Session, user: User, report_id: str) -> tuple[ServiceReport, dict]:
    """리포트 상세(GET /api/reports/{id})와 같은 접근 규칙."""
    r = db.get(ServiceReport, parse_uuid(report_id))
    if not r or r.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "리포트 없음")
    _check_customer(db, user, r.customer_id)
    # Owner 2026-12-08: 직원 직접 등록 SR 도 즉시 사내 DB — PDF·메일 가능
    out = _report_dict(db, r)
    out["qc"] = [row(x, "measured_at", "analyte", "level", "lot", "value_raw", "unit")
                 for x in db.scalars(select(QcResult).where(QcResult.report_id == r.report_id).order_by(QcResult.source_row))]
    from ..models import Device, Org
    d = db.get(Device, r.device_id) if r.device_id else None
    out["manufacturer"] = d.manufacturer if d else None
    out["installed_at"] = d.installed_at.isoformat() if d and d.installed_at else None
    org = db.get(Org, r.org_id)
    out["org_name"] = org.name if org else None
    out["cal"] = [row(x, "performed_at", "analyte", "lot", "result")
                  for x in db.scalars(select(CalEvent).where(CalEvent.report_id == r.report_id).order_by(CalEvent.source_row))]
    return r, out


MAX_SIG_BYTES = 400_000


def _signature(data_url: str | None, signer: str | None) -> dict | None:
    """휴대폰 터치 서명(PNG data URL) 검사·정리: 투명 배경을 흰색으로, 크기 제한. 서버에 저장하지 않는다(이번 PDF 에만 사용)."""
    if not data_url:
        return None
    import base64
    import io
    from PIL import Image
    if not data_url.startswith("data:image/png;base64,"):
        raise err(422, "SIGNATURE_INVALID", "서명 이미지 형식 오류(PNG)")
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1], validate=True)
        if len(raw) > MAX_SIG_BYTES:
            raise ValueError("too big")
        im = Image.open(io.BytesIO(raw))
        im.load()
        if im.width < 50 or im.height < 20 or im.width > 4000 or im.height > 3000:
            raise ValueError("size")
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, "white")
        bg.paste(rgba, mask=rgba.split()[3])
        bbox = Image.eval(bg.convert("L"), lambda v: 255 - v).getbbox()   # 빈 서명 거부 + 여백 잘라내기
        if not bbox:
            raise err(422, "SIGNATURE_EMPTY", "서명이 비어 있습니다")
        pad = 8
        bg = bg.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(bg.width, bbox[2] + pad), min(bg.height, bbox[3] + pad)))
        out = io.BytesIO(); bg.save(out, "PNG")
    except ValueError:
        raise err(422, "SIGNATURE_INVALID", "서명 이미지를 읽을 수 없습니다")
    kst = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    return {"png": out.getvalue(), "signer": (signer or "").strip()[:50] or None, "date": kst}


def _pdf(data: dict, signature: dict | None = None) -> bytes:
    try:
        return render_service_report_pdf(data, signature)
    except PdfFontMissing as e:
        raise err(500, "PDF_FONT_MISSING", str(e))


@router.get("/api/reports/{report_id}/pdf")
def report_pdf(report_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r, data = _load(db, user, report_id)
    pdf = _pdf(data)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="records.report_pdf", target_type="service_report", target_id=r.report_id)
    db.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{data["code"]}.pdf"', "Cache-Control": "no-store"})


class SignedPdfReq(BaseModel):
    customer_signature: str = Field(max_length=600_000)
    customer_signer: str | None = Field(default=None, max_length=50)


@router.post("/api/reports/{report_id}/pdf")
def report_pdf_signed(report_id: str, body: SignedPdfReq, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """고객 터치 서명을 넣은 PDF 미리보기(서명은 저장하지 않음)."""
    r, data = _load(db, user, report_id)
    pdf = _pdf(data, _signature(body.customer_signature, body.customer_signer))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="records.report_pdf", target_type="service_report", target_id=r.report_id,
          detail={"customer_signed": True})
    db.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{data["code"]}-signed.pdf"', "Cache-Control": "no-store"})


# ------------------------------------------------------------------ 서명본 보관(Owner 2026-12-09)
import json as _json
import re as _re

SIGNED_DIR = "signed_reports"
_SIGNED_NAME = _re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{12}\.pdf$")


def _signed_dir(report_id):
    return Path(get_settings().storage_dir) / SIGNED_DIR / str(report_id)


def _store_signed(r, user, pdf: bytes, sig: dict) -> dict:
    """서명본 PDF 를 서버 저장소에 보관(덮어쓰기 없음, 새 파일). 저장 공간 부족이면 저장 실패를 그대로 알린다(K2)."""
    import hashlib
    now = datetime.now(timezone.utc)
    name = f"{now.strftime('%Y%m%dT%H%M%SZ')}-{hashlib.sha256(pdf).hexdigest()[:12]}.pdf"
    d = _signed_dir(r.report_id)
    try:
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(pdf)
        (d / (name + ".json")).write_text(_json.dumps({"signer": sig.get("signer"), "signed_on": sig.get("date"), "by": user.name,
                                                       "by_user_id": str(user.user_id), "at": now.isoformat(), "bytes": len(pdf)}, ensure_ascii=False))
    except OSError as e:
        for f in (d / name, d / (name + ".json")):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass
        raise err(507, "STORAGE_FULL" if getattr(e, "errno", None) == 28 else "STORAGE_ERROR",
                  "서명본을 서버에 저장하지 못했습니다(운영 저장 공간 부족 — K2). 서명은 이번 메일 첨부에는 들어갑니다.")
    return {"signed_id": name, "signer": sig.get("signer"), "signed_on": sig.get("date"), "at": now.isoformat()}


@router.post("/api/reports/{report_id}/signed")
def save_signed(report_id: str, body: SignedPdfReq, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """고객 터치 서명 완료 → 서명본 PDF 생성·서버 보관. 메일은 이 서명본을 첨부한다(signed_id)."""
    r, data = _load(db, user, report_id)
    sig = _signature(body.customer_signature, body.customer_signer)
    pdf = _pdf(data, sig)
    out = _store_signed(r, user, pdf, sig)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="records.report_signed", target_type="service_report", target_id=r.report_id,
          detail={"signed_id": out["signed_id"], "bytes": len(pdf)})
    db.commit()
    return out


@router.get("/api/reports/{report_id}/signed")
def list_signed(report_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r, _ = _load(db, user, report_id)
    d = _signed_dir(r.report_id)
    items = []
    for f in sorted(d.glob("*.pdf"), reverse=True) if d.exists() else []:
        meta = {}
        try:
            meta = _json.loads((d / (f.name + ".json")).read_text())
        except (OSError, ValueError):
            pass
        items.append({"signed_id": f.name, "signer": meta.get("signer"), "signed_on": meta.get("signed_on"), "by": meta.get("by"), "at": meta.get("at")})
    return {"items": items}


@router.get("/api/reports/{report_id}/signed/{signed_id}")
def get_signed(report_id: str, signed_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r, data = _load(db, user, report_id)
    if not _SIGNED_NAME.match(signed_id) or not (_signed_dir(r.report_id) / signed_id).exists():
        raise err(404, "NOT_FOUND", "서명본 없음")
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="records.report_signed_view", target_type="service_report", target_id=r.report_id,
          detail={"signed_id": signed_id})
    db.commit()
    return Response((_signed_dir(r.report_id) / signed_id).read_bytes(), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{data["code"]}-signed.pdf"', "Cache-Control": "no-store"})


MAX_CC = 5


def _addr(a: str) -> str:
    a = (a or "").strip()
    if not mailer.valid_email(a):
        raise ValueError(f"이메일 형식이 올바르지 않습니다: {a[:80]}")
    return a


class EmailReq(BaseModel):
    """일반 메일처럼(Owner 2026-12-08): 보내는 메일(답장 받을 주소, 기본=본인 계정) · 받는 메일 1개 필수 · 참조 최대 5개 · 제목·본문 선택.
    실제 발송 계정은 회사 SMTP 계정 1개(표시 이름=보낸 직원, Reply-To=보내는 메일)."""
    to: str | list[str]
    cc: list[str] = Field(default_factory=list, max_length=MAX_CC)
    reply_to: str | None = None
    subject: str | None = Field(default=None, max_length=200)
    message: str | None = Field(default=None, max_length=4000)
    customer_signature: str | None = Field(default=None, max_length=600_000)   # Owner 2026-12-09: 휴대폰 터치 고객 서명(PNG data URL), 저장 안 함
    customer_signer: str | None = Field(default=None, max_length=50)
    signed_id: str | None = Field(default=None, max_length=60)   # 보관된 서명본을 첨부(우선)

    @field_validator("to")
    @classmethod
    def _to(cls, v):
        vals = [x for x in ([v] if isinstance(v, str) else v) if (x or "").strip()]
        if len(vals) != 1:
            raise ValueError("받는 메일 주소 1개는 필수입니다(여러 명은 참조에 넣으세요)")
        return _addr(vals[0])

    @field_validator("cc")
    @classmethod
    def _cc(cls, v):
        out, seen = [], set()
        for x in v:
            if (x or "").strip():
                x = _addr(x)
                if x.lower() not in seen:
                    seen.add(x.lower()); out.append(x)
        return out

    @field_validator("reply_to")
    @classmethod
    def _reply(cls, v):
        return _addr(v) if (v or "").strip() else None

    @field_validator("subject")
    @classmethod
    def _subject(cls, v):
        if v and any(c in v for c in "\r\n"):
            raise ValueError("제목에 줄바꿈을 넣을 수 없습니다")
        return (v or "").strip() or None


def _recent_sends(db: Session, user: User, since: datetime) -> int:
    return db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.actor_id == user.user_id, AuditLog.action == EMAIL_ACTION, AuditLog.status.in_(("OK", "FAILED")), AuditLog.created_at >= since)) or 0


@router.post("/api/reports/{report_id}/email")
def report_email(report_id: str, body: EmailReq, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r, data = _load(db, user, report_id)
    s = get_settings()
    cc = [x for x in body.cc if x.lower() != body.to.lower()]
    n = 1 + len(cc)
    reply_to = body.reply_to or (user.email if mailer.valid_email(user.email or "") else None)

    def _log(status: str, **detail):
        audit(db, org_id=user.org_id, actor_id=user.user_id, action=EMAIL_ACTION, target_type="service_report", target_id=r.report_id,
              status=status, detail={"recipient_count": n, "report_code": data["code"], "customer_signed": bool(body.customer_signature or body.signed_id), "signed_id": body.signed_id, **detail})
        db.commit()

    if not mailer.mail_configured():
        _log("BLOCKED", reason="NOT_CONFIGURED")
        raise err(503, "MAIL_NOT_CONFIGURED", mailer.NOT_CONFIGURED_MSG)
    now = datetime.now(timezone.utc)
    if _recent_sends(db, user, now - timedelta(minutes=1)) >= s.report_email_per_minute or \
            _recent_sends(db, user, now - timedelta(days=1)) >= s.report_email_per_day:
        _log("RATE_LIMITED")
        raise err(429, "RATE_LIMITED", "메일 전송이 너무 잦습니다 — 잠시 후 다시 시도하세요")
    if body.signed_id:
        if not _SIGNED_NAME.match(body.signed_id) or not (_signed_dir(r.report_id) / body.signed_id).exists():
            raise err(404, "SIGNED_NOT_FOUND", "보관된 서명본이 없습니다 — 서명을 다시 해 주세요")
        pdf = (_signed_dir(r.report_id) / body.signed_id).read_bytes()
    else:
        pdf = _pdf(data, _signature(body.customer_signature, body.customer_signer))
    device = " ".join(x for x in (data.get("device_model"), data.get("serial_no")) if x) or "미기재"
    text = (f"{data['code']} 서비스 리포트 PDF 를 첨부합니다.\n\n"
            f"방문일: {data.get('occurred_at')}\n병원: {data.get('customer_name')}\n장비: {device}\n"
            f"담당 엔지니어: {data.get('technician') or '미기재'}\n\n"
            f"보낸 사람: {user.name}" + (f" ({reply_to})" if reply_to else "") + "\n답장은 보낸 사람에게 전달됩니다.")
    if body.message:
        text = body.message.strip() + "\n\n---\n" + text
    try:
        mailer.send_mail([body.to], body.subject or f"[서비스 리포트] {data['code']} ({data.get('occurred_at')})", text,
                         [(f"{data['code']}.pdf", pdf, "application/pdf")], cc=cc, reply_to=reply_to, from_name=user.name)
    except mailer.MailNotConfigured:
        _log("BLOCKED", reason="NOT_CONFIGURED")
        raise err(503, "MAIL_NOT_CONFIGURED", mailer.NOT_CONFIGURED_MSG)
    except mailer.MailSendError as e:
        _log("FAILED", error=str(e)[:120])
        raise err(502, "MAIL_SEND_FAILED", f"메일 발송 실패({str(e)[:100]}) — 주소·발송 설정 확인 필요 (발송되지 않음)")
    _log("OK")
    return {"sent": True, "recipient_count": n, "report_code": data["code"]}
