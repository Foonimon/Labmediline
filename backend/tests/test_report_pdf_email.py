"""서비스 리포트 PDF 보기·메일 전송(Owner 2026-12-08). SMTP 는 전부 모의(smtplib monkeypatch) — 실제 메일 발송 없음."""
import shutil
import subprocess

import pytest
from sqlalchemy import select

from app import mailer
from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog


def _reports(c):
    return c.get("/api/reports?page_size=100").json()["items"]


@pytest.fixture(scope="module")
def report_ids(admin, staff_b):
    mine = {r["report_id"] for r in _reports(staff_b)}  # staff_b = 거래처 범위 2곳
    allr = [r for r in _reports(admin) if admin.get(f"/api/reports/{r['report_id']}").status_code == 200]
    own = next(r for r in allr if r["report_id"] in mine)
    other = next(r for r in allr if r["report_id"] not in mine)
    return own, other


@pytest.fixture
def smtp_on(monkeypatch):
    s = get_settings()
    for k, v in {"report_email_enabled": True, "smtp_host": "smtp.example.invalid", "smtp_port": 587, "smtp_from": "noreply@example.invalid",
                 "smtp_user": "u", "smtp_password": "p", "smtp_starttls": True, "smtp_ssl": False, "report_email_per_minute": 100}.items():
        monkeypatch.setattr(s, k, v)
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None, **kw):
            self.host, self.port, self.tls, self.auth = host, port, False, None

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            self.tls = True

        def login(self, u, p):
            self.auth = (u, p)

        def send_message(self, msg, from_addr=None, to_addrs=None):
            sent.append({"msg": msg, "to": list(to_addrs), "tls": self.tls, "auth": self.auth})
            return {}

    def _boom(*a, **k):
        raise AssertionError("실제 SMTP 연결 시도")

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", _boom)
    return sent


def _audits(report_id):
    with SessionLocal() as db:
        return db.scalars(select(AuditLog).where(AuditLog.action == "records.report_email", AuditLog.target_id == report_id)
                          .order_by(AuditLog.audit_id)).all()


def test_pdf_view(staff_b, report_ids, tmp_path):
    own, _ = report_ids
    r = staff_b.get(f"/api/reports/{own['report_id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    assert r.content.startswith(b"%PDF") and own["code"].encode() in r.content  # 문서 정보(Title)
    if shutil.which("pdftotext"):
        p = tmp_path / "sr.pdf"
        p.write_bytes(r.content)
        txt = subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True).stdout
        # Owner 2026-12-09: SERVICE ASSIGNMENT 양식(서비스 구분·고장내역·수리내역/점검확인·부품·청구금액·완료일·고객확인)
        assert "SERVICE ASSIGNMENT" in txt and own["code"] in txt and "고장내역" in txt and "수리내역/점검확인" in txt and "완료일" in txt.replace(" ", "")
        assert own["customer_name"] in txt


def test_pdf_and_email_scope_denied(staff_b, report_ids, smtp_on):
    _, other = report_ids
    assert staff_b.get(f"/api/reports/{other['report_id']}/pdf").status_code == 403
    assert staff_b.post(f"/api/reports/{other['report_id']}/email", json={"to": ["a@example.com"]}).status_code == 403
    assert smtp_on == []
    assert staff_b.get("/api/reports/00000000-0000-0000-0000-000000000000/pdf").status_code == 404


@pytest.mark.parametrize("body", [{"to": []}, {"to": ""}, {"to": ["a@example.com", "b@example.com"]}, {"to": "not-an-email"},
                                  {"to": "x y@example.com"}, {"to": "a@example.com\r\nBcc: z@example.com"},
                                  {"to": "a@example.com", "cc": [f"c{i}@example.com" for i in range(6)]},
                                  {"to": "a@example.com", "cc": ["bad"]}, {"to": "a@example.com", "reply_to": "nope"},
                                  {"to": "a@example.com", "subject": "제목\r\nBcc: z@example.com"}])
def test_email_validation(staff_b, report_ids, smtp_on, body):
    """받는 메일 1개 필수, 참조 최대 5개, 보내는 메일·제목 형식(헤더 끼워 넣기 차단) — Owner 2026-12-08."""
    own, _ = report_ids
    r = staff_b.post(f"/api/reports/{own['report_id']}/email", json=body)
    assert r.status_code == 422, r.text
    assert smtp_on == []


def test_email_disabled_clear_error(staff_b, report_ids, monkeypatch):
    own, _ = report_ids
    monkeypatch.setattr(get_settings(), "report_email_enabled", False)
    before = len(_audits(own["report_id"]))
    r = staff_b.post(f"/api/reports/{own['report_id']}/email", json={"to": ["a@example.com"]})
    assert r.status_code == 503
    assert r.json()["detail"] == {"code": "MAIL_NOT_CONFIGURED", "message": "메일 발송 설정이 없습니다 — 관리자 설정 필요"}
    a = _audits(own["report_id"])
    assert len(a) == before + 1 and a[-1].status == "BLOCKED"


def test_email_sent_with_pdf(staff_b, report_ids, smtp_on):
    """보내는 메일(Reply-To)·받는 메일·참조 5개(중복 제거)·제목·본문 — 실제 발송 계정은 회사 SMTP 1개, 표시 이름은 보낸 직원."""
    own, _ = report_ids
    before = len(_audits(own["report_id"]))
    body = {"to": "first@example.com", "cc": ["c1@example.com", "C1@example.com", "first@example.com", "c2@example.com"],
            "reply_to": "me@example.com", "subject": "점검 결과 보내드립니다", "message": "안녕하세요, 첨부 확인 부탁드립니다."}
    r = staff_b.post(f"/api/reports/{own['report_id']}/email", json=body)
    assert r.status_code == 200, r.text
    assert r.json() == {"sent": True, "recipient_count": 3, "report_code": own["code"]}
    assert len(smtp_on) == 1
    m = smtp_on[0]
    assert m["to"] == ["first@example.com", "c1@example.com", "c2@example.com"] and m["tls"] and m["auth"] == ("u", "p")
    msg = m["msg"]
    assert msg["To"] == "first@example.com" and msg["Cc"] == "c1@example.com, c2@example.com" and msg["Reply-To"] == "me@example.com"
    assert msg["Subject"] == "점검 결과 보내드립니다" and "<" in msg["From"]                     # 표시 이름 + 회사 발신 주소
    assert "첨부 확인 부탁드립니다" in msg.get_body(preferencelist=("plain",)).get_content()
    att = list(msg.iter_attachments())
    assert len(att) == 1 and att[0].get_content_type() == "application/pdf" and att[0].get_filename() == f"{own['code']}.pdf"
    assert att[0].get_content().startswith(b"%PDF")
    a = _audits(own["report_id"])
    assert len(a) == before + 1 and a[-1].status == "OK" and a[-1].detail["recipient_count"] == 3
    assert "first@example.com" not in str(a[-1].detail)  # 주소·본문 미저장


def test_email_single_recipient(staff_b, report_ids, smtp_on):
    own, _ = report_ids
    r = staff_b.post(f"/api/reports/{own['report_id']}/email", json={"to": "only@example.com"})
    assert r.status_code == 200 and len(smtp_on) == 1 and smtp_on[0]["to"] == ["only@example.com"]
    m = smtp_on[0]["msg"]
    assert m["Cc"] is None and m["Reply-To"]                                                     # 기본 답장 주소 = 본인 계정 메일
    assert own["code"] in m["Subject"]                                                            # 제목 미입력 시 기본 제목


def test_email_smtp_failure_not_pretended(staff_b, report_ids, smtp_on, monkeypatch):
    own, _ = report_ids

    class Bad:
        def __init__(self, *a, **k):
            raise OSError("connection refused")

    monkeypatch.setattr(mailer.smtplib, "SMTP", Bad)
    r = staff_b.post(f"/api/reports/{own['report_id']}/email", json={"to": ["a@example.com"]})
    assert r.status_code == 502 and r.json()["detail"]["code"] == "MAIL_SEND_FAILED"
    assert _audits(own["report_id"])[-1].status == "FAILED"


def test_email_rate_limited(staff_a, monkeypatch, smtp_on):
    own = next(r for r in _reports(staff_a) if staff_a.get(f"/api/reports/{r['report_id']}").status_code == 200)
    monkeypatch.setattr(get_settings(), "report_email_per_minute", 2)
    codes = [staff_a.post(f"/api/reports/{own['report_id']}/email", json={"to": ["a@example.com"]}).status_code for _ in range(4)]
    assert codes[-1] == 429 and codes.count(200) <= 2
    assert len(smtp_on) == codes.count(200)


def _sig_png(blank=False):
    import base64
    import io
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (600, 200), (0, 0, 0, 0))
    if not blank:
        ImageDraw.Draw(im).line([(40, 150), (200, 60), (380, 160), (560, 50)], fill=(0, 0, 0, 255), width=6)
    b = io.BytesIO(); im.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def test_customer_touch_signature_in_pdf_and_email(admin, report_ids, smtp_on):
    """Owner 2026-12-09: 휴대폰 터치 고객 서명 → PDF 고객 확인 칸(이미지), 메일 첨부 PDF 에도 포함, 서명은 저장하지 않음."""
    own, _ = report_ids
    rid = own["report_id"]
    plain = admin.get(f"/api/reports/{rid}/pdf").content
    r = admin.post(f"/api/reports/{rid}/pdf", json={"customer_signature": _sig_png(), "customer_signer": "합성 고객"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert b"/Subtype /Image" in r.content and b"/Subtype /Image" not in plain            # 서명 이미지가 들어감
    assert admin.post(f"/api/reports/{rid}/pdf", json={"customer_signature": _sig_png(blank=True)}).json()["detail"]["code"] == "SIGNATURE_EMPTY"
    assert admin.post(f"/api/reports/{rid}/pdf", json={"customer_signature": "data:image/jpeg;base64,AAAA"}).json()["detail"]["code"] == "SIGNATURE_INVALID"
    e = admin.post(f"/api/reports/{rid}/email", json={"to": "customer@example.invalid", "customer_signature": _sig_png(), "customer_signer": "합성 고객"})
    assert e.status_code == 200, e.text
    att = [p for p in smtp_on[-1]["msg"].iter_attachments()][0].get_content()
    assert b"/Subtype /Image" in att                                                      # 메일 PDF 에도 서명
    with SessionLocal() as db:
        a = db.scalar(select(AuditLog).where(AuditLog.action == "records.report_email").order_by(AuditLog.created_at.desc()).limit(1))
        assert a.detail["customer_signed"] is True and "합성 고객" not in str(a.detail)        # 서명자 이름·이미지 미저장


def test_signed_pdf_is_stored_listed_and_attached(admin, staff_b, report_ids, smtp_on, tmp_path, monkeypatch):
    """Owner 2026-12-09: 서명본 PDF 서버 보관 → 목록·열람 → 메일은 보관본 첨부. 권한 밖 직원은 못 봄. 저장 공간 부족이면 507."""
    own, other = report_ids
    rid = own["report_id"]
    r = admin.post(f"/api/reports/{rid}/signed", json={"customer_signature": _sig_png(), "customer_signer": "합성 고객"})
    assert r.status_code == 200, r.text
    sid = r.json()["signed_id"]
    lst = admin.get(f"/api/reports/{rid}/signed").json()["items"]
    assert lst[0]["signed_id"] == sid and lst[0]["signer"] == "합성 고객"
    pdf = admin.get(f"/api/reports/{rid}/signed/{sid}")
    assert pdf.status_code == 200 and b"/Subtype /Image" in pdf.content
    assert admin.get(f"/api/reports/{rid}/signed/..%2Fx.pdf").status_code == 404                  # 경로 조작 차단
    e = admin.post(f"/api/reports/{rid}/email", json={"to": "customer@example.invalid", "signed_id": sid})
    assert e.status_code == 200
    att = [p for p in smtp_on[-1]["msg"].iter_attachments()][0].get_content()
    assert att == pdf.content                                                                     # 보관본 그대로 첨부
    rid2 = other["report_id"]
    s2 = admin.post(f"/api/reports/{rid2}/signed", json={"customer_signature": _sig_png()}).json()["signed_id"]
    assert staff_b.get(f"/api/reports/{rid2}/signed/{s2}").status_code in (403, 404)               # 거래처 범위 밖
    from app.api import report_pdf as rp

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(rp.Path, "write_bytes", full)
    assert admin.post(f"/api/reports/{rid}/signed", json={"customer_signature": _sig_png()}).json()["detail"]["code"] == "STORAGE_FULL"


def test_resend_https_provider(admin, report_ids, monkeypatch):
    """Owner 2026-12-09 B: Railway SMTP 포트 차단 → Resend HTTPS API 로 발송(첨부·참조·답장 주소·표시 이름). 실제 호출 없음(모의)."""
    import base64

    import httpx
    s = get_settings()
    for k, v in {"report_email_enabled": True, "mail_provider": "resend", "resend_api_key": "re_test_key", "smtp_host": "",
                 "smtp_from": "service@example.invalid", "report_email_per_minute": 100}.items():
        monkeypatch.setattr(s, k, v)
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):   # noqa: A002
        calls.append({"url": url, "json": json, "headers": headers})
        return httpx.Response(200, json={"id": "x"}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(mailer.smtplib, "SMTP", lambda *a, **k: (_ for _ in ()).throw(AssertionError("SMTP 사용 안 함")))
    rid = report_ids[0]["report_id"]
    r = admin.post(f"/api/reports/{rid}/email", json={"to": "customer@example.invalid", "cc": ["cc1@example.invalid"], "reply_to": "staff@example.invalid"})
    assert r.status_code == 200, r.text
    c = calls[-1]
    assert c["url"] == "https://api.resend.com/emails" and c["headers"]["Authorization"] == "Bearer re_test_key"
    j = c["json"]
    assert j["to"] == ["customer@example.invalid"] and j["cc"] == ["cc1@example.invalid"] and j["reply_to"] == "staff@example.invalid"
    assert "service@example.invalid" in j["from"] and base64.b64decode(j["attachments"][0]["content"]).startswith(b"%PDF")

    def deny(url, json=None, headers=None, timeout=None):   # noqa: A002
        return httpx.Response(403, json={"message": "The domain is not verified"}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", deny)
    e = admin.post(f"/api/reports/{rid}/email", json={"to": "customer@example.invalid"})
    assert e.status_code == 502 and "not verified" in e.json()["detail"]["message"]
    monkeypatch.setattr(s, "resend_api_key", "")
    assert admin.post(f"/api/reports/{rid}/email", json={"to": "customer@example.invalid"}).json()["detail"]["code"] == "MAIL_NOT_CONFIGURED"
