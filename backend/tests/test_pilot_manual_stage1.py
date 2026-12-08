"""파일럿(한글 지침서·사용자 매뉴얼) 1단계 수정 검증 — 합성 데이터만.
대상: ① 빈 페이지 허용 ② 버전 추출 ③ 승인된 Master 기준 모델 감지(퍼지 병합 없음) ④ search_manuals 순위·모델 필터(limit 이전)·구버전 감점
⑤ recompute_validity 의 근거 없는 대체 방지. 격리 QA DB(127.0.0.1:55439/labmediline_qa_*) + 수입 worker 기동 상태에서 실행한다.
`scenario` 픽스처(별도 합성 org: 모델 3100·AU480·AU4800·AFIAS-6)를 사용하므로 seed 데이터에 영향을 주지 않는다."""
import time
import uuid
from datetime import date
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app import cbr, integration
from app.db import SessionLocal
from app.harness import tools
from app.ingest import ocr
from app.models import (Document, ExtractedField, ImportBatch, KnowledgeChunk, KnowledgeDocument, Page, RecordCandidate, User)
from app.security import allowed_customer_ids
from tests.test_h01_s014 import scenario  # noqa: F401

FONT = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"


# ------------------------------------------------------------------ 순수 함수
@pytest.mark.parametrize("text,expect", [
    ("SYNTHETIC 3100 사용자 매뉴얼\nVer. 2.1", "2.1"),
    ("문서 버전: V2.0", "2.0"),
    ("Rev. A1 (2022)", "A1"),
    ("개정 3", "3"),
    ("Version 1.0.2 final", "1.0.2"),
    ("본 문서 v1.5", "1.5"),
])
def test_version_extracted(text, expect):
    r = integration.detect_manual_version({1: text})
    assert r and r["version"] == expect and r["page_no"] == 1 and r["line"] in text


@pytest.mark.parametrize("text", [
    "Ref No. Item-2 ver No. 확인",      # 'No.' 는 숫자가 없는 단어 — 이전 정규식이 'No.' 를 버전으로 잡았음
    "Microsoft Server 2012 설치",          # 단어 안의 'ver' 는 버전 표지가 아님
    "개정일 2005.1.29",                    # 날짜는 버전이 아님
    "개정 2005.1.29",
    "Rev. A 표지",                         # 숫자 없는 토큰
    "Discover 3 options",
])
def test_version_junk_rejected(text):
    assert integration.detect_manual_version({1: text}) is None


def test_version_reports_actual_page_and_ignores_far_pages():
    r = integration.detect_manual_version({1: "표지", 3: "개정 이력\nVer. 4.2", 9: "Ver. 9.9"})
    assert r["page_no"] == 3 and r["version"] == "4.2"   # HAL-01 이 그 쪽 원문에서 대조할 수 있도록 실제 쪽 번호
    assert integration.detect_manual_version({7: "Ver. 9.9"}) is None


def _page(draw_text: str | None):
    """150dpi A4 합성 스캔(글자 약 14pt). 글자가 비현실적으로 크면(≈21pt) 300dpi 래스터에서 Tesseract 가 깨지므로 실제 문서에 가까운 크기를 쓴다."""
    im = Image.new("L", (1240, 1754), 255)
    if draw_text:
        d = ImageDraw.Draw(im)
        f = ImageFont.truetype(FONT, 30) if Path(FONT).exists() else ImageFont.load_default()
        y = 140
        for ln in draw_text.splitlines():
            d.text((110, y), ln, fill=0, font=f)
            y += 52
    return im


def test_blank_image_detection():
    assert ocr.is_blank_image(_page(None))
    noisy = Image.new("L", (1240, 1754), 245)   # 연한 회색 배경(스캔 음영)도 빈 페이지
    assert ocr.is_blank_image(noisy)
    assert not ocr.is_blank_image(_page("Ver 1.0 sample text line here for the page"))   # 글자 한 줄만 있어도 빈 페이지가 아님
    dark = Image.new("L", (1240, 1754), 30)
    assert ocr.is_blank_image(dark)                    # 균일한 이미지는 글자가 없다(배경 대비 잉크 없음)


def test_search_terms_josa_wildcard_dedupe():
    t = tools._search_terms("누액이 누액이 100% a 시약라인에서 AU_480")
    flat = [v for vs in t for v in vs]
    assert t[0] == ["누액이", "누액"] and len([x for x in t if x[0] == "누액이"]) == 1
    assert "a" not in flat                      # 1자 제외
    assert ["100%"] in t and ["AU_480"] in t
    assert ["시약라인에서", "시약라인"] in t
    assert tools._like_escape("100%_x\\") == "100\\%\\_x\\\\"
    assert len(tools._search_terms("가나 다라 마바 사아 자차 카타 파하 가가")) == 6   # 최대 6


# ------------------------------------------------------------------ DB 헬퍼
def _ctx(db, data, role="STAFF"):
    u = db.scalar(select(User).where(User.email == f"h01-{role.lower()}-{data['suffix']}@demo.local"))
    return tools.ToolContext(db, u, allowed_customer_ids(db, u), "stage1-test"), u


def _mk_doc(db, user, title, models, pages, revised_on=None, version=None, validity="CURRENT", kind="MANUAL"):
    """승인 후 상태의 지식 문서를 직접 생성(원본 Document·후보 포함). pages: {쪽번호: 텍스트}"""
    b = ImportBatch(org_id=user.org_id, name="stage1-test", created_by=user.user_id)
    db.add(b)
    db.flush()
    d = Document(org_id=user.org_id, batch_id=b.batch_id, filename=f"{uuid.uuid4().hex}.pdf", data_type="MANUAL", storage_key="x/" + uuid.uuid4().hex,
                 sha256=uuid.uuid4().hex + uuid.uuid4().hex, size_bytes=1, mime="application/pdf", status="APPROVED")
    db.add(d)
    db.flush()
    c = RecordCandidate(org_id=user.org_id, lineage_id=uuid.uuid4(), version=1, source_type="DOCUMENT", record_type="MANUAL", document_id=d.document_id,
                        status="APPROVED", schema_version=integration.SCHEMA_VERSION, extractor_version=integration.INTEGRATION_VERSION)
    db.add(c)
    db.flush()
    k = KnowledgeDocument(org_id=user.org_id, title=title, doc_kind=kind, models=models, doc_version=version, revised_on=revised_on, validity_status=validity,
                          source_document_id=d.document_id, candidate_id=c.candidate_id, approved_by=user.user_id)
    db.add(k)
    db.flush()
    for pn, tx in pages.items():
        db.add(KnowledgeChunk(knowledge_id=k.knowledge_id, page_no=pn, text=tx))
    db.flush()
    return k


# ------------------------------------------------------------------ 모델 감지(승인된 Master 기준)
def test_models_detected_only_from_approved_master_with_boundaries(scenario):
    data, _, _ = scenario
    with SessionLocal() as db:
        ctx, u = _ctx(db, data)
        org = u.org_id
        det = lambda texts: [f["model"] for f in integration.detect_manual_models(db, org, texts)]  # noqa: E731
        assert det({1: "SYNTHETIC 3100 사용자 매뉴얼"}) == ["3100"]
        assert det({1: "SYNTHETIC 3100 사용자 매뉴얼", 2: "AU-480 호환"}) == ["3100"]      # 2쪽 1회는 채택 안 함(1쪽 또는 2회 이상)
        assert det({1: "표지", 2: "AU-480 사양", 3: "AU 480 시약"}) == ["AU480"]          # 동의어·공백 변형, 2회 이상
        assert det({1: "AU4800 분석기"}) == ["AU4800"]                                     # AU480 이 AU4800 에 섞이지 않는다(경계)
        assert det({1: "일련번호 13100, 31000, 3100A"}) == []                              # 숫자 일부 일치 불가
        assert det({1: "AU\u2011480 시리즈 자동 분석기"}) == ["AU480"]                       # PDF 의 비분리 하이픈(U+2011)·엔대시·전각 문자도 같은 모델
        assert det({1: "AU\u2013480 분석기"}) == ["AU480"] and det({1: "ＡＵ４８０ 분석기"}) == ["AU480"]
        assert det({1: "ZZ-999 미등록 장비 매뉴얼"}) == []                                 # Master 에 없으면 만들지 않는다(자동 생성 금지)
        assert det({1: "표지", 7: "3100 3100"}) == []                                      # 앞쪽 5쪽만 본다
        nb = integration.detect_manual_models(db, org, {1: "AU\u2011480 사용 설명"})
        assert nb[0]["line"] == "AU\u2011480 사용 설명"                                    # 근거 줄은 원문 그대로(HAL-01 대조 가능)
        res = integration.detect_manual_models(db, org, {1: "표지", 2: "머리말", 3: "AFIAS-6 사용 설명\n자세한 설명 AFIAS-6"})
        assert res[0]["model"] == "AFIAS-6" and res[0]["page_no"] == 3 and "AFIAS-6" in res[0]["line"]   # 근거 쪽·줄


# ------------------------------------------------------------------ 구버전 판정(근거 없는 대체 금지)
def test_recompute_validity_does_not_supersede_without_evidence(scenario):
    data, _, _ = scenario
    with SessionLocal() as db:
        _, u = _ctx(db, data)
        a = _mk_doc(db, u, "A 모델없음 1", [], {1: "x"})
        b = _mk_doc(db, u, "A 모델없음 2", [], {1: "x"}, revised_on=date(2024, 1, 1))
        c = _mk_doc(db, u, "B 같은모델 날짜없음 1", ["3100"], {1: "x"})
        d = _mk_doc(db, u, "B 같은모델 날짜없음 2", ["3100"], {1: "x"})
        e = _mk_doc(db, u, "C 다른모델 1", ["AU480"], {1: "x"}, revised_on=date(2020, 1, 1), version="1.0")
        f = _mk_doc(db, u, "C 다른모델 2", ["AFIAS-6"], {1: "x"}, revised_on=date(2026, 1, 1), version="2.0")
        g = _mk_doc(db, u, "D 같은 시점 1", ["AU4800"], {1: "x"}, revised_on=date(2025, 5, 5), version="1.0")
        h = _mk_doc(db, u, "D 같은 시점 2", ["AU4800"], {1: "x"}, revised_on=date(2025, 5, 5), version="1.0")
        cbr.recompute_validity(db, u.org_id)
        for k in (a, b, c, d, e, f, g, h):
            db.refresh(k)
            assert k.validity_status == "CURRENT", (k.title, k.validity_note)
        db.rollback()


def test_recompute_validity_still_supersedes_older_same_model(scenario):
    data, _, _ = scenario
    with SessionLocal() as db:
        _, u = _ctx(db, data)
        old = _mk_doc(db, u, "3100 구판", ["3100"], {1: "x"}, revised_on=date(2023, 1, 1), version="1.0")
        mid = _mk_doc(db, u, "3100 중간판", ["3100"], {1: "x"}, revised_on=date(2024, 1, 1), version="1.1")
        new = _mk_doc(db, u, "3100 신판", ["3100"], {1: "x"}, revised_on=date(2025, 1, 1), version="2.0")
        undated = _mk_doc(db, u, "3100 날짜없음", ["3100"], {1: "x"})
        cbr.recompute_validity(db, u.org_id)
        for k in (old, mid, new, undated):
            db.refresh(k)
        assert (old.validity_status, mid.validity_status, new.validity_status, undated.validity_status) == ("SUPERSEDED", "SUPERSEDED", "CURRENT", "CURRENT")
        assert "3100 신판" in (old.validity_note or "")
        db.rollback()


# ------------------------------------------------------------------ search_manuals
def test_search_ranks_by_distinct_terms_and_returns_context(scenario):
    data, _, _ = scenario
    with SessionLocal() as db:
        ctx, u = _ctx(db, data)
        k = _mk_doc(db, u, "순위 시험 문서", ["3100"], {
            1: "시약 교체 절차만 설명합니다.",                              # 1개 일치(먼저 생성)
            2: "누액 점검 방법은 다음과 같습니다. " + "가" * 700 + " 시약 라인 확인",   # 3개 일치, 일치 위치가 뒤쪽
            3: "누액 발생 시 조치",                                        # 1개 일치
        }, revised_on=date(2025, 1, 1), version="1.0")
        r = tools.execute(ctx, "search_manuals", {"query": "누액 점검 방법 시약", "limit": 3})
        assert r["status"] == "OK"
        recs = r["records"]
        assert recs[0]["page_no"] == 2 and recs[0]["matched_terms"] == 4 and recs[0]["query_terms"] == 4
        assert [x["matched_terms"] for x in recs] == sorted([x["matched_terms"] for x in recs], reverse=True)
        assert recs[0]["models"] == ["3100"] and recs[0]["validity_status"] == "CURRENT" and recs[0]["knowledge_id"] == str(k.knowledge_id)
        # 발췌: 문서 앞 400자가 아니라 일치 위치 주변
        long = tools.execute(ctx, "search_manuals", {"query": "시약 라인 확인", "limit": 1})["records"][0]
        assert "시약 라인 확인" in long["excerpt"] and long["excerpt"].startswith("…")
        # 한국어 조사: '누액이' → '누액' 일치
        j = tools.execute(ctx, "search_manuals", {"query": "누액이", "limit": 5})
        assert {x["page_no"] for x in j["records"]} == {2, 3}
        db.rollback()


def test_search_model_filter_applies_before_limit_and_keeps_common_docs(scenario):
    data, _, _ = scenario
    with SessionLocal() as db:
        ctx, u = _ctx(db, data)
        for i in range(10):   # 다른 모델 문서가 더 많이·더 강하게 일치 — 이전 코드는 limit 후 모델 필터라 결과가 비었다
            _mk_doc(db, u, f"AU480 문서 {i}", ["AU480"], {1: "필터링 시험 키워드 알파 베타 감마"}, revised_on=date(2025, 1, 1 + i), version="1.0")
        target = _mk_doc(db, u, "3100 문서", ["3100"], {1: "필터링 시험 키워드"}, revised_on=date(2025, 2, 1), version="1.0")
        common = _mk_doc(db, u, "공통 문서", [], {1: "필터링 시험 키워드 공통"})
        r = tools.execute(ctx, "search_manuals", {"query": "필터링 시험 키워드 알파 베타 감마", "model": "3100", "limit": 1})
        assert r["status"] == "OK" and len(r["records"]) == 1
        assert r["records"][0]["knowledge_id"] == str(target.knowledge_id)   # 점수가 같으면(공통 문서는 일치 용어가 더 많아도 아님) 모델이 명시된 문서가 먼저
        assert r["scope"]["model"] == "3100"
        r2 = tools.execute(ctx, "search_manuals", {"query": "필터링 시험 키워드", "model": "3100", "limit": 10})
        ids = {x["knowledge_id"] for x in r2["records"]}
        assert ids == {str(target.knowledge_id), str(common.knowledge_id)}            # 공통(모델 없음)은 유지, 다른 모델은 제외
        assert all(x["models"] in (["3100"], []) for x in r2["records"])
        r3 = tools.execute(ctx, "search_manuals", {"query": "필터링 시험 키워드", "model": "AU-480", "limit": 20})   # 동의어 → 표준명 AU480
        assert r3["scope"]["model"] == "AU480" and len(r3["records"]) == 11   # AU480 10 + 공통 1
        db.rollback()


def test_search_wildcards_literal_and_empty_terms(scenario):
    data, _, _ = scenario
    with SessionLocal() as db:
        ctx, u = _ctx(db, data)
        _mk_doc(db, u, "와일드카드 시험", [], {1: "농도 1000 단위", 2: "농도 100% 확인", 3: "코드 AU_480 표기", 4: "코드 AUX480 표기"})
        pct = tools.execute(ctx, "search_manuals", {"query": "100%", "limit": 10})
        assert [x["page_no"] for x in pct["records"]] == [2]                   # '%' 는 문자 그대로(이전: '1000' 도 일치)
        us = tools.execute(ctx, "search_manuals", {"query": "AU_480", "limit": 10})
        assert [x["page_no"] for x in us["records"]] == [3]                    # '_' 가 임의 한 글자로 해석되지 않음
        none = tools.execute(ctx, "search_manuals", {"query": "a b", "limit": 3})
        assert none["status"] == "EMPTY" and none["records"] == []             # 2자 미만 검색어만 있으면 아무 쪽이나 돌려주지 않음
        db.rollback()


def test_search_demotes_superseded_and_spreads_over_documents(scenario):
    data, _, _ = scenario
    with SessionLocal() as db:
        ctx, u = _ctx(db, data)
        old = _mk_doc(db, u, "구버전", ["3100"], {1: "배수 필터 청소 절차"}, revised_on=date(2022, 1, 1), version="1.0", validity="SUPERSEDED")
        cur = _mk_doc(db, u, "현행", ["3100"], {1: "배수 필터 청소 절차"}, revised_on=date(2025, 1, 1), version="2.0")
        r = tools.execute(ctx, "search_manuals", {"query": "배수 필터 청소", "limit": 5})
        order = [(x["knowledge_id"], x["validity_status"]) for x in r["records"]]
        assert order == [(str(cur.knowledge_id), "CURRENT"), (str(old.knowledge_id), "SUPERSEDED")]   # 동점이면 현행 먼저, 구버전은 제외하지 않고 표시
        big = _mk_doc(db, u, "한 문서 여러 쪽", ["AU480"], {i: f"독점방지 시험 {i}쪽 독점방지" for i in range(1, 6)})
        other = _mk_doc(db, u, "다른 문서", ["AU480"], {1: "독점방지 시험 한 곳"})
        r2 = tools.execute(ctx, "search_manuals", {"query": "독점방지 시험", "limit": 4})
        ids = [x["knowledge_id"] for x in r2["records"]]
        assert str(other.knowledge_id) in ids and ids.count(str(big.knowledge_id)) <= 3   # 한 문서가 결과를 독점하지 않음(문서당 2쪽 우선, 부족하면 채움)
        assert len(ids) == 4
        db.rollback()


# ------------------------------------------------------------------ 실제 수입 흐름(worker·OCR·후보·승인)
def _scan_pdf(tmp: Path, pages: list[str | None]) -> bytes:
    if not Path(FONT).exists():
        pytest.skip("한글 글꼴(NanumGothic) 없음")
    ims = [_page(t) for t in pages]
    p = tmp / f"{uuid.uuid4().hex}.pdf"
    ims[0].save(p, "PDF", resolution=150.0, save_all=True, append_images=ims[1:])
    return p.read_bytes() + b"\n%" + uuid.uuid4().hex.encode() + b"\n"   # 같은 내용 재업로드 중복 방지용 표식


def _upload_and_wait(admin, pdf: bytes, until=("NEEDS_REVIEW", "FAILED"), timeout=180):
    r = admin.post("/api/imports", data={"data_type": "MANUAL", "attested": "true"}, files={"files": (f"stage1_{uuid.uuid4().hex}.pdf", pdf, "application/pdf")})
    assert r.status_code == 200, r.text
    did = uuid.UUID(r.json()["results"][0]["document_id"])
    end = time.monotonic() + timeout
    with SessionLocal() as db:
        while time.monotonic() < end:
            db.expire_all()
            d = db.get(Document, did)
            if d.status in until:
                return did
            time.sleep(0.5)
    raise AssertionError(f"처리 대기 시간 초과(worker 가 기동 중인지 확인): {did}")


def test_blank_page_in_scanned_manual_is_kept_and_not_chunked(scenario, tmp_path):
    data, _, admin = scenario
    intro = "\n".join(f"{i}. 전원 사양과 설치 환경 조건을 사전에 확인하십시오." for i in range(1, 11))      # 검색어(누액·점검)가 없는 1쪽
    body = "\n".join(f"{i}. 시약 라인과 배수 필터를 점검하고 누액 여부를 확인합니다." for i in range(1, 11))
    pdf = _scan_pdf(tmp_path, ["SYNTHETIC 3100 사용자 매뉴얼\nVer. 2.1\n개정일 2026-01-10\n\n" + intro, None, "3. 누액 점검 방법\n" + body])
    did = _upload_and_wait(admin, pdf)
    with SessionLocal() as db:
        d = db.get(Document, did)
        assert d.status == "NEEDS_REVIEW", d.last_error   # 이전: 빈 페이지 1쪽 때문에 문서 전체 FAILED
        pg = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == did))}
        assert pg[2].status == "DONE" and pg[2].text_source == "BLANK" and not (pg[2].ocr_text or "").strip()
        assert pg[1].text_source == "OCR" and pg[3].text_source == "OCR"
        cand = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == did, RecordCandidate.status != "SUPERSEDED"))
        flds = {f.field_name: f for f in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == cand.candidate_id))}
        assert flds["models"].normalized_value == "3100" and flds["models"].page_no == 1       # Master 표준명, 근거 쪽 포함
        assert flds["doc_version"].normalized_value == "2.1" and flds["doc_version"].page_no == 1
        cid = cand.candidate_id
    det = admin.get(f"/api/candidates/{cid}").json()
    codes = [i["code"] for i in (det.get("latest_case") or {}).get("items", [])]
    assert "HAL-01" not in codes, codes     # 모델·버전이 근거 쪽 원문에서 확인됨
    ap = admin.post(f"/api/candidates/{cid}/approve", json={})
    assert ap.status_code == 200, ap.text
    with SessionLocal() as db:
        k = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == did))
        assert k.models == ["3100"] and k.doc_version == "2.1"
        assert sorted(c.page_no for c in db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.knowledge_id == k.knowledge_id))) == [1, 3]   # 빈 페이지는 조각 없음
        ctx, _ = _ctx(db, data)
        r = tools.execute(ctx, "search_manuals", {"query": "누액 점검", "model": "3100", "limit": 3})
        assert r["status"] == "OK" and r["records"][0]["page_no"] == 3 and r["records"][0]["models"] == ["3100"]


def test_all_blank_document_fails_without_retry(scenario, tmp_path):
    data, _, admin = scenario
    did = _upload_and_wait(admin, _scan_pdf(tmp_path, [None, None]), until=("FAILED", "NEEDS_REVIEW"))
    with SessionLocal() as db:
        d = db.get(Document, did)
        assert d.status == "FAILED" and "NO_TEXT" in (d.last_error or "")
        assert {p.text_source for p in db.scalars(select(Page).where(Page.document_id == did))} == {"BLANK"}
