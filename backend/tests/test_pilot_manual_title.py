"""MANUAL 제목 추출(`integration.extract_manual_title`) 검증 — 합성 데이터만(PROPOSED, Owner 2026-12-09 지시).
이전: 1쪽 첫 줄 그대로 → 회사·부서명·'File No.'·문장 조각·같은 표지를 쓰는 여러 지침서의 공통 문구가 제목이 되었다.
지금: 표지 첫머리에서 제목답지 않은 줄을 건너뛰고 표지 구간(목차·장·번호 항목·표·버전 줄 직전까지)의 줄을 최대 3개 합친다. 모든 조각은 원문 줄의 부분 문자열(근거 검증 HAL-01 통과).
E2E 는 격리 QA DB + 수입 worker(현재 코드로 기동) 필요. `scenario`(합성 org) 사용."""
import uuid

import pytest
from sqlalchemy import select

from app import candidates, integration
from app.db import SessionLocal
from app.harness import tools
from app.ingest.extract import norm_key
from app.models import Document, ExtractedField, KnowledgeDocument, RecordCandidate
from tests import office_synth as S
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_pilot_manual_stage1 import _ctx
from tests.test_pilot_office_formats import DOCX, _rand_token, _upload_and_wait

T = integration.extract_manual_title


def title(text: str) -> str | None:
    r = T(text)
    return r[0] if r else None


# ------------------------------------------------------------------ 순수 함수
def test_empty_text_has_no_title():
    assert T("") is None and T(" \n \n") is None and T(None) is None


def test_single_line_cover_is_unchanged():
    assert title("SYNTHETIC 3100 사용자 매뉴얼\nVer. 2.1\n개정일 2026-01-10\n본문") == "SYNTHETIC 3100 사용자 매뉴얼"      # 버전 줄에서 멈춘다 → 기존 동작과 같다


def test_company_and_department_lines_are_skipped():
    assert title("가나다메디㈜ 기술영업팀\nXY-600 설치 매뉴얼\n현장 설치자용 — 합성 담당자를 위해 순서대로 구성한 합성 표준 절차서입니다 길게 이어집니다\n목차") == "XY-600 설치 매뉴얼"
    assert title("합성 주식회사\nXY-600 사용자 설명서") == "XY-600 사용자 설명서"
    assert title("Synthetic Co., Ltd\nXY-600 Operator Manual") == "XY-600 Operator Manual"
    assert title("합성병원 합성의학과\n합성검사 지침서") == "합성검사 지침서"


def test_form_boilerplate_is_cut_not_the_whole_line():
    assert title("File No.  Doc-9\n합성검사서  Rev. No.  1\nRev. Date  2025/03/05\nPage  1/14\n합성화학 검사") == "합성검사서 · 합성화학 검사"
    assert title("Machine Translated by Example\nXY-1000 User Manual") == "XY-1000 User Manual"
    assert title("TEL. 02-000-0000  FAX. 02-000-0001\nhttp://example.invalid\nXY-1000 사용 설명서") == "XY-1000 사용 설명서"


def test_cover_block_stops_at_toc_chapters_numbering_tables_and_versions():
    for stop in ("목 차", "Contents", "제 1 장 일반원칙", "1. 장비 설치", "2.1. 구성", "가. 환경", "- 목 차 -", "<<합성부서 업무지침서 목차>>", "항목 | 값", "Ver. 2.1", "개정 3", "2026-01-10"):
        assert title(f"합성 지침\n합성부\n{stop}\n끝에 붙는 줄입니다") == "합성 지침 · 합성부", stop


def test_same_cover_documents_are_told_apart_by_subtitle():
    base = "합성업무지침\nSynthetic Unit\nProcedure Notes\n{sub}\n합성의학과\n목 차\n"
    titles = {sub: title(base.format(sub=sub)) for sub in ("합성화학", "합성혈액", "합성접수")}
    assert titles["합성화학"] == "합성업무지침 · 합성화학"          # 영문 번역 줄(Synthetic Unit…)·부서 줄은 건너뛰고 구분 단어를 붙인다
    assert len(set(titles.values())) == 3


def test_english_cover_keeps_english_lines_and_model_with_doc_type():
    assert title("XY Automatic Analyzer\n9020 Series\nSimple User Operation Manual\n합성시 가나구") == "XY Automatic Analyzer · 9020 Series · Simple User Operation Manual"
    assert title("XY-30\n사용자 메뉴얼\n합성메디칼") == "XY-30 · 사용자 메뉴얼"               # 모델명만 있는 첫 줄 + 문서 종류


def test_ocr_fragments_without_real_words_are_not_appended():
    assert title("XY-5180\nMEK SAA\n") == "XY-5180"


def test_at_most_three_pieces_and_length_cap():
    assert title("가나다 지침\n라마바 장비\n사아자 구역\n차카타 부서원\n끝") == "가나다 지침 · 라마바 장비 · 사아자 구역"
    assert len(title("가" * 50 + "\n" + "나" * 40 + "\n" + "다" * 40)) <= 240


def test_sentences_and_long_lines_are_not_titles_but_fallback_is_first_line():
    assert title("합성 준비를 마친 뒤 기다리십시오.\n합성 점검을 합니다.\nXY-700 간단 사용법\n1. 개요") == "XY-700 간단 사용법"       # 앞의 문장은 건너뛴다
    assert title("합성 안내 문장입니다....\n▶합성 단계를 먼저 마치십시오.\n- 합성 항목을 확인하세요.") == "합성 안내 문장입니다...."      # 고를 줄이 없으면 이전처럼 첫 줄
    assert title("가" * 70 + "\n표지") == "표지"


def test_every_piece_is_a_substring_of_the_page_so_grounding_check_holds():
    text = "File No.  Doc-9\n합성검사서  Rev. No.  1\n  합성화학   검사지  \nPage 1/14\n(제품:합성검사지)\n1. 개요"
    t, src = T(text)
    assert t == "합성검사서 · 합성화학 검사지 · (제품:합성검사지)"
    assert all(norm_key(piece) in norm_key(text) for piece in src.split("\n")) and src.split("\n")[0] == "합성검사서"


# ------------------------------------------------------------------ E2E (worker → 후보 → 승인 → 검색)
def test_composed_title_passes_grounding_is_approved_and_search_shows_source_file(scenario):
    data, _, admin = scenario
    token = _rand_token()
    lines = ["합성메디㈜ 기술영업팀", "SYNTHETIC 3100 설치 매뉴얼", "현장 설치자용 — 합성 담당자를 위해 순서대로 구성한 합성 표준 절차서입니다 길게 이어집니다", "목차"]
    lines += [f"{i}. 시약 라인과 배수 필터를 점검하고 누액 여부를 확인합니다 {token}" for i in range(1, 12)]
    fname = f"title_{uuid.uuid4().hex[:8]}.docx"
    did = _upload_and_wait(admin, fname, S.make_docx("".join(S.p(t) for t in lines)), DOCX)
    with SessionLocal() as db:
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == did, RecordCandidate.status != "SUPERSEDED"))
        f = {x.field_name: x for x in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == c.candidate_id))}
        assert f["title"].normalized_value == "SYNTHETIC 3100 설치 매뉴얼" and f["title"].page_no == 1       # 회사·부서 줄은 제목에서 빠짐
        assert c.status == "VERIFIED"
        cid = c.candidate_id
    codes = [i["code"] for i in (admin.get(f"/api/candidates/{cid}").json().get("latest_case") or {}).get("items", [])]
    assert "HAL-01" not in codes and "SRC-01" not in codes, codes
    assert admin.post(f"/api/candidates/{cid}/approve", json={}).status_code == 200
    with SessionLocal() as db:
        k = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == did))
        assert k.title == "SYNTHETIC 3100 설치 매뉴얼"
        ctx, _ = _ctx(db, data)
        r = tools.execute(ctx, "search_manuals", {"query": "누액 점검", "limit": 3})
        top = r["records"][0]
        assert top["title"] == "SYNTHETIC 3100 설치 매뉴얼" and top["source_file"] == fname and top["source_format"] == "DOCX"
