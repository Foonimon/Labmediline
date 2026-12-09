"""MANUAL `DUP-01`(동일 제목·버전 중복) 규칙 검증 — 합성 데이터만.
배경: 제목이 본문 첫 줄 그대로('○○ 지침서' 같은 일반어)이고 버전이 비는 문서가 흔해, 제목·버전만 비교하면 서로 다른 문서가 중복으로 막힌다(실자료 27건 중 12건).
규칙(Owner 2026-12-09 결정): 제목·버전이 같고 본문도 거의 같을 때만 차단, 이미 승인된 자기 자신은 제외.
E2E 는 격리 QA DB + 수입 worker(현재 코드로 기동) 필요. `scenario`(합성 org) 사용."""
import random
import uuid

from sqlalchemy import select

from app import candidates, integration
from app.db import SessionLocal
from app.models import KnowledgeDocument, RecordCandidate
from tests import office_synth as S
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_pilot_office_formats import DOCX, _rand_token, _upload_and_wait


# ------------------------------------------------------------------ 순수 함수
def test_body_similarity_identical_disjoint_and_unknown():
    a = "누액 점검 방법과 시약 라인 확인 절차를 설명합니다. " * 20
    assert integration.body_similarity(a, a) == 1.0
    assert integration.body_similarity(a, a.replace("  ", " ") + "\n\n") == 1.0           # 공백·줄바꿈 차이는 무시
    b = "전원 사양과 설치 환경 조건을 사전에 확인하십시오. " * 20
    assert integration.body_similarity(a, b) < 0.1
    assert integration.body_similarity(a, "") is None and integration.body_similarity("  \n ", a) is None      # 비교할 본문 없음 → 판정 보류(None)


def test_body_similarity_is_robust_to_shifted_alignment_and_small_edits():
    base = "".join(f"{i}. 시약 라인과 배수 필터를 점검하고 누액 여부를 확인합니다. " for i in range(1, 60))
    assert integration.body_similarity(base, "추가 머리말 세 줄 " + base) >= 0.95      # 앞에 글이 붙어 위치가 밀려도 같은 문서로 본다
    edited = base.replace("59. 시약", "59. 약품")
    assert integration.body_similarity(base, edited) >= 0.95
    assert integration.body_similarity(base, base[: len(base) // 2]) < integration.DUP_BODY_SIMILARITY        # 절반만 있는 문서는 같은 문서가 아니다


# ------------------------------------------------------------------ E2E
_WORDS = "시약 라인 배수 필터 점검 누액 확인 교체 세척 보정 온도 습도 전원 접지 수평 검체 용기 바코드 판독기 램프 노즐 프로브 밸브 펌프 튜브 센서 전극 희석액 폐액 표준액 교정".split()


def _varied_lines(n: int, seed: int) -> list[str]:
    """줄마다 단어 조합이 다른 본문(실제 문서처럼 8자 조각이 다양). 같은 문장을 반복하면 서로 다른 조각이 적어 작은 차이가 비율을 크게 흔든다."""
    rnd = random.Random(seed)
    return [f"{i}. " + " ".join(rnd.choice(_WORDS) for _ in range(9)) + " 절차를 따릅니다." for i in range(1, n + 1)]


def _manual_docx(title: str, lines: list[str], tail: str = "") -> bytes:
    paras = [title] + lines + ([tail] if tail else []) + [f"관리 {_rand_token()}"]       # 관리 토큰은 sha 중복 방지용(본문 유사도에는 거의 영향 없음)
    return S.make_docx("".join(S.p(t) for t in paras))


def _candidate(did):
    with SessionLocal() as db:
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == did, RecordCandidate.status != "SUPERSEDED"))
        return c.candidate_id, c.status


def _codes(admin, cid) -> list[str]:
    det = admin.get(f"/api/candidates/{cid}").json()
    return [i["code"] for i in (det.get("latest_case") or {}).get("items", [])]


def test_same_generic_title_without_version_but_different_body_is_not_a_duplicate(scenario):
    _, _, admin = scenario
    title = "SYNTHETIC 일반 점검 지침서"
    a, b = _varied_lines(40, 1), _varied_lines(40, 2)
    d1 = _upload_and_wait(admin, f"dup_a_{uuid.uuid4().hex[:6]}.docx", _manual_docx(title, a), DOCX)
    c1, st1 = _candidate(d1)
    assert st1 == "VERIFIED" and "DUP-01" not in _codes(admin, c1)
    assert admin.post(f"/api/candidates/{c1}/approve", json={}).status_code == 200
    # 이미 승인된 문서는 자기 자신을 중복으로 표시하지 않는다(이전: 승인된 문서마다 DUP-01)
    with SessionLocal() as db:
        cand = db.get(RecordCandidate, c1)
        assert "DUP-01" not in [f.code for f in integration.record_findings(db, cand, candidates._sources(db, cand))]
    # 같은 제목·같은(빈) 버전이지만 본문이 전혀 다른 문서 → 통과·승인
    d2 = _upload_and_wait(admin, f"dup_b_{uuid.uuid4().hex[:6]}.docx", _manual_docx(title, b), DOCX)
    c2, st2 = _candidate(d2)
    assert st2 == "VERIFIED" and "DUP-01" not in _codes(admin, c2)
    ap = admin.post(f"/api/candidates/{c2}/approve", json={})
    assert ap.status_code == 200, ap.text
    with SessionLocal() as db:
        assert len(db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id.in_([d1, d2]))).all()) == 2


def test_same_title_version_and_near_identical_body_is_still_blocked(scenario):
    _, _, admin = scenario
    title = "SYNTHETIC 설치 지침서"
    lines = _varied_lines(60, 3)
    d1 = _upload_and_wait(admin, f"dup_c_{uuid.uuid4().hex[:6]}.docx", _manual_docx(title, lines), DOCX)
    c1, _ = _candidate(d1)
    assert admin.post(f"/api/candidates/{c1}/approve", json={}).status_code == 200
    # 파일 해시는 다르지만(관리 토큰·끝줄 추가) 사실상 같은 문서 → 차단
    d2 = _upload_and_wait(admin, f"dup_d_{uuid.uuid4().hex[:6]}.docx", _manual_docx(title, lines, tail="61. 마지막 줄만 추가되었습니다."), DOCX)
    c2, st2 = _candidate(d2)
    codes = _codes(admin, c2)
    assert "DUP-01" in codes, codes
    assert st2 != "VERIFIED"
    assert admin.post(f"/api/candidates/{c2}/approve", json={}).status_code >= 400
    with SessionLocal() as db:
        assert len(db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id.in_([d1, d2]))).all()) == 1
