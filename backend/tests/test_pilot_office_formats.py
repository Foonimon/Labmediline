"""파일럿 확장(HWP·DOCX 직접 텍스트 추출) 검증 — 합성 데이터만(실제 회사 문서 없음).
대상: ① OLE(CFB) 읽기 ② HWP 본문 추출(제어 문자 잡음·PUA·압축·암호/배포용/DRM 거부) ③ DOCX 본문 추출(표·텍스트상자·삭제 텍스트·목차) + XML 안전(DTD·인코딩·zip 폭탄)
④ 구간 분할 ⑤ 등록 시점 내용 검사·채팅 첨부 차단 ⑥ worker→후보→승인→검색(source_format·locator) E2E.
⑥ 은 격리 QA DB(127.0.0.1:55439/labmediline_qa_*) + 수입 worker(현재 코드로 기동) 상태에서 실행한다. `scenario` 픽스처(합성 org: 모델 3100·AU480·AU4800·AFIAS-6)."""
import io
import random
import struct
import time
import uuid
import zipfile
import zlib

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.harness import tools
from app.ingest import office, storage
from app.models import Document, ExtractedField, KnowledgeChunk, KnowledgeDocument, Page, RecordCandidate
from tests import office_synth as S
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_pilot_manual_stage1 import _ctx

HWP, DOCX = office.HWP_MIME, office.DOCX_MIME


def _code(exc: pytest.ExceptionInfo) -> str:
    return exc.value.code


# ------------------------------------------------------------------ ① OLE(CFB)
def test_cfb_reads_mini_and_regular_streams_and_nested_storages():
    rnd = random.Random(7)
    streams = {("FileHeader",): b"HWP Document File".ljust(256, b"\0"), ("BodyText", "Section0"): bytes(rnd.randrange(256) for _ in range(9000)),
               ("BodyText", "Section1"): b"x" * 5000, ("DocInfo",): b"abc" * 100, ("BinData", "BIN0001.png"): b"\x89PNG" + b"z" * 20, ("Empty",): b""}
    c = office._Cfb(S.make_cfb(streams))
    assert {p: c.read(p) for p in c.names() if c.paths[p]["type"] == 2} == streams
    assert c.exists(("BodyText",)) and c.exists(("BodyText", "Section0")) and not c.exists(("Nope",))


def test_cfb_three_megabyte_stream():
    rnd = random.Random(1)
    big = bytes(rnd.randrange(256) for _ in range(3_000_000))
    c = office._Cfb(S.make_cfb({("BodyText", "Section0"): big, ("FileHeader",): b"HWP Document File".ljust(300, b"\0")}))
    assert c.read(("BodyText", "Section0")) == big


@pytest.mark.parametrize("data", [b"", b"not an ole file", S.make_cfb({("A",): b"x"})[:300], b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600])
def test_cfb_rejects_garbage_with_invalid_file(data):
    with pytest.raises(office.OfficeError) as e:
        office._Cfb(data)
    assert _code(e) == "INVALID_FILE"


def test_cfb_cyclic_fat_chain_does_not_hang():
    raw = bytearray(S.make_cfb({("BodyText", "Section0"): b"y" * 6000, ("FileHeader",): b"HWP Document File".ljust(300, b"\0")}))
    c = office._Cfb(bytes(raw))
    en = c.paths[("BodyText", "Section0")]
    c.fat[en["start"]] = en["start"]            # 자기 자신을 가리키는 순환 체인
    with pytest.raises(office.OfficeError) as e:
        c.read(("BodyText", "Section0"))
    assert _code(e) == "INVALID_FILE"


# ------------------------------------------------------------------ ② HWP
LINES = ["SYNTHETIC 3100 사용자 매뉴얼", "Ver. 2.1", "누액 점검 방법\t시약 라인 확인", "둘째 줄\n셋째 줄"]


def test_hwp_extracts_text_skips_control_payloads_and_noise():
    res = office.extract(S.make_hwp(LINES, noise=True), HWP)
    text = "\n".join(res.blocks)
    assert res.source == "HWP_TEXT"
    assert "SYNTHETIC 3100 사용자 매뉴얼" in text and "Ver. 2.1" in text and "누액 점검 방법 시약 라인 확인" in text   # 탭 → 공백
    assert "둘째 줄" in text and "셋째 줄" in text
    assert not any("一" <= ch <= "鿿" for ch in text), "제어 문자 부가 정보가 한자 잡음으로 새어 나왔다"
    assert res.stats["hanja_chars"] == 0 and res.stats["paragraphs"] == 5


def test_hwp_uncompressed_equals_compressed():
    a = office.extract(S.make_hwp(LINES, compressed=True), HWP).blocks
    b = office.extract(S.make_hwp(LINES, compressed=False), HWP).blocks
    assert a == b and a


def test_hwp_private_use_and_replacement_chars_are_stripped():
    res = office.extract(S.make_hwp(["가나다라마�바사"], noise=False), HWP)
    assert res.blocks == ["가나다라마바사"] and res.stats["removed_private_use"] == 3


def test_hwp_sections_are_read_in_numeric_order():
    sec = lambda t: zlib.compress(S.hwp_para(t, False))[2:-4]  # noqa: E731 — raw deflate
    streams = {("FileHeader",): b"HWP Document File".ljust(32, b"\0") + struct.pack("<II", 0x05000300, 1),
               ("BodyText", "Section10"): sec("열번째"), ("BodyText", "Section2"): sec("두번째"), ("BodyText", "Section0"): sec("첫번째")}
    res = office.extract(S.make_cfb(streams), HWP)
    assert res.blocks == ["첫번째\n두번째\n열번째"] and res.stats["sections"] == 3


@pytest.mark.parametrize("flags,word", [(0x02, "암호"), (0x04, "배포용"), (0x10, "DRM")])
def test_hwp_encrypted_distribution_drm_are_unsupported(flags, word):
    with pytest.raises(office.OfficeError) as e:
        office.extract(S.make_hwp(LINES, flags=flags), HWP)
    assert _code(e) == "UNSUPPORTED_FILE" and word in str(e.value)


def test_hwp_wrong_signature_or_missing_body_is_invalid():
    with pytest.raises(office.OfficeError) as e:
        office.extract(S.make_hwp(LINES, header_sig=b"Not A Hangul File"), HWP)
    assert _code(e) == "INVALID_FILE"
    no_body = S.make_cfb({("FileHeader",): b"HWP Document File".ljust(32, b"\0") + struct.pack("<II", 0x05000300, 0)})
    with pytest.raises(office.OfficeError) as e:
        office.extract(no_body, HWP)
    assert _code(e) == "INVALID_FILE"
    with pytest.raises(office.OfficeError) as e:
        office.extract(S.make_cfb({("Workbook",): b"x" * 50}), HWP)      # 다른 OLE 문서(.xls 등)
    assert _code(e) == "INVALID_FILE"


def test_hwp_corrupt_deflate_and_truncated_records_do_not_crash():
    fh = b"HWP Document File".ljust(32, b"\0") + struct.pack("<II", 0x05000300, 1)
    with pytest.raises(office.OfficeError) as e:
        office.extract(S.make_cfb({("FileHeader",): fh, ("BodyText", "Section0"): b"\xff" * 64}), HWP)
    assert _code(e) == "INVALID_FILE"
    good = S.hwp_para("첫 문단", False) + S.hwp_para("잘리는 문단", False)
    cut = good[:-5]                                                           # 마지막 레코드가 잘림 → 앞 문단까지만
    fh0 = b"HWP Document File".ljust(32, b"\0") + struct.pack("<II", 0x05000300, 0)
    res = office.extract(S.make_cfb({("FileHeader",): fh0, ("BodyText", "Section0"): cut}), HWP)
    assert res.blocks and res.blocks[0].startswith("첫 문단")


def test_hwp_decompression_bomb_is_rejected(monkeypatch):
    monkeypatch.setattr(office, "MAX_STREAM_BYTES", 5000)
    with pytest.raises(office.OfficeError) as e:
        office.extract(S.make_hwp(["가" * 20000], noise=False), HWP)          # 압축 후 작지만 풀면 상한 초과
    assert _code(e) == "UNSUPPORTED_FILE"


def test_hwp_image_count_is_reported_because_image_text_is_not_extracted():
    assert office.extract(S.make_hwp(LINES, images=3), HWP).stats["images"] == 3


# ------------------------------------------------------------------ ③ DOCX
def test_docx_extracts_paragraphs_tables_textboxes_and_skips_noise():
    body = (S.p("SYNTHETIC 3100 사용자 매뉴얼") + S.p("목차", "TOC1") + S.p("1. 개요 ........ 3", "TOC2") + S.p("....... 12") + S.p("Ver. 2.1")
            + S.tbl([["항목", "값"], ["전원", "AC 220V"], ["", ""]])
            + '<w:p><w:r><w:t>삭제 전</w:t></w:r><w:del><w:r><w:delText>삭제된 내용</w:delText></w:r></w:del><w:r><w:t xml:space="preserve"> 남은 글</w:t></w:r></w:p>'
            + '<w:p><w:r><w:instrText> PAGEREF _Toc123 \\h </w:instrText></w:r><w:r><w:t>필드 앞</w:t></w:r></w:p>'
            + '<w:p><w:r><w:t>도형 문단</w:t></w:r><w:r><mc:AlternateContent><mc:Choice><w:drawing><w:txbxContent>' + S.p("텍스트상자 본문") + '</w:txbxContent></w:drawing></mc:Choice>'
              '<mc:Fallback><w:pict><w:txbxContent>' + S.p("텍스트상자 본문") + '</w:txbxContent></w:pict></mc:Fallback></mc:AlternateContent></w:r></w:p>'
            + '<w:p><w:r><w:t>탭</w:t><w:tab/><w:t>구분</w:t></w:r></w:p>')
    res = office.extract(S.make_docx(body, styles={"TOC1": "toc 1", "TOC2": "TOC 2"}, media=2), DOCX)
    text = "\n".join(res.blocks)
    assert res.source == "DOCX_TEXT"
    assert "SYNTHETIC 3100 사용자 매뉴얼" in text and "Ver. 2.1" in text
    assert "항목 | 값" in text and "전원 | AC 220V" in text and "\n | " not in text           # 표 행은 ' | ' 로, 빈 행은 버림
    assert "삭제 전 남은 글" in text and "삭제된 내용" not in text
    assert "필드 앞" in text and "PAGEREF" not in text
    assert text.count("텍스트상자 본문") == 1                                                    # mc:Fallback 중복 제외
    assert "탭 구분" in text
    assert "개요" not in text and "목차" not in text and "12" not in text.replace("2.1", "").replace("220", "")   # 목차 스타일·점선 줄 제외
    assert res.stats["images"] == 2 and res.stats["tables"] == 1 and res.stats["skipped_toc"] == 2


@pytest.mark.parametrize("doc", [
    b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
    b'<?xml version="1.0"?><!ENTITY x SYSTEM "file:///nonexistent"><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
    '<?xml version="1.0" encoding="UTF-16"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>'.encode("utf-16"),
    b'<?xml version="1.0" encoding="UTF-16"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
    b"<w:document",                                                                        # 깨진 XML
])
def test_docx_dtd_entities_non_utf8_and_broken_xml_are_rejected(doc):
    with pytest.raises(office.OfficeError) as e:
        office.extract(S.make_docx("", raw_document=doc), DOCX)
    assert _code(e) == "INVALID_FILE"


def test_docx_not_a_word_file_variants():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", "<x/>")
    for data, code in ((buf.getvalue(), "INVALID_FILE"), (b"plain bytes", "INVALID_FILE"), (S.make_cfb({("EncryptedPackage",): b"x" * 20}), "UNSUPPORTED_FILE")):
        with pytest.raises(office.OfficeError) as e:
            office.extract(data, DOCX)
        assert _code(e) == code


def test_docx_xml_size_and_compression_ratio_caps(monkeypatch):
    bomb = S.make_docx("", raw_document=b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>' + b" " * (6 * 1024 * 1024) + b"</w:t></w:r></w:p></w:body></w:document>")
    with pytest.raises(office.OfficeError) as e:
        office.extract(bomb, DOCX)                                            # 6MB 가 수 KB 로 압축(비율 > 200)
    assert _code(e) == "UNSUPPORTED_FILE"
    monkeypatch.setattr(office, "MAX_XML_BYTES", 200)
    with pytest.raises(office.OfficeError) as e:
        office.extract(S.make_docx(S.p("가" * 500)), DOCX)
    assert _code(e) == "UNSUPPORTED_FILE"


def test_extract_unknown_mime_is_unsupported():
    with pytest.raises(office.OfficeError) as e:
        office.extract(b"x", "application/pdf")
    assert _code(e) == "UNSUPPORTED_FILE"


# ------------------------------------------------------------------ ④ 구간 분할
def test_to_blocks_groups_by_paragraph_and_caps_size():
    paras = [f"{i}. " + "가" * 97 for i in range(100)]       # 문단 약 100자 × 100
    blocks = office.to_blocks(paras)
    assert 4 <= len(blocks) <= 8 and all(len(b) <= office.BLOCK_MAX for b in blocks)
    assert "\n".join(blocks).split("\n") == paras             # 문단은 쪼개거나 합치지 않고 경계에서만 구간을 자른다
    assert office.to_blocks([]) == []


def test_to_blocks_splits_one_huge_paragraph_without_losing_text():
    huge = "한 문장입니다. " * 1500 + "x" * 7000                 # 문장 경계가 있는 부분 + 경계 없는 긴 줄
    blocks = office.to_blocks([huge])
    assert all(len(b) <= office.BLOCK_MAX for b in blocks) and len(blocks) >= 5
    assert "".join(b.replace("\n", "").replace(" ", "") for b in blocks) == huge.replace(" ", "")


# ------------------------------------------------------------------ ⑤ 등록 시점 검사
def test_sniff_accepts_real_and_rejects_renamed_files():
    assert office.sniff(HWP, S.make_hwp(LINES)) and office.sniff(DOCX, S.make_docx(S.p("본문")))
    xlsx_like = io.BytesIO()
    with zipfile.ZipFile(xlsx_like, "w") as z:
        z.writestr("xl/workbook.xml", "<x/>")
    assert not office.sniff(DOCX, xlsx_like.getvalue())
    assert not office.sniff(HWP, S.make_cfb({("Workbook",): b"x" * 50})) and not office.sniff(HWP, b"%PDF-1.4 ...") and not office.sniff(DOCX, b"")
    assert storage.detect_mime("a.docx", S.make_docx(S.p("x"))) == DOCX and storage.detect_mime("a.hwp", S.make_hwp(LINES)) == HWP
    assert storage.detect_mime("a.hwp", b"%PDF-1.4") is None and storage.detect_mime("a.docx", b"%PDF-1.4") is None


def _rand_token() -> str:
    return uuid.uuid4().hex.translate(str.maketrans("0123456789abcdef", "ghijklmnopqrstuv"))     # 숫자 없는 토큰(모델명·버전 오인 방지)


def test_register_rejects_renamed_and_wrong_type_files(scenario):
    _, _, admin = scenario
    xlsx_like = io.BytesIO()
    with zipfile.ZipFile(xlsx_like, "w") as z:
        z.writestr("xl/workbook.xml", _rand_token())
    cases = [("a.docx", xlsx_like.getvalue(), "MANUAL"), ("b.hwp", b"%PDF-1.4 " + _rand_token().encode(), "MANUAL"), ("c.hwp", S.make_cfb({("Workbook",): _rand_token().encode()}), "MANUAL"),
             ("d.docx", S.make_docx(S.p("본문 " + _rand_token())), "SERVICE_REPORT"), ("e.hwp", S.make_hwp([_rand_token()]), "QC_CAL")]     # 유형이 허용하지 않는 형식
    for name, data, dt in cases:
        r = admin.post("/api/imports", data={"data_type": dt, "attested": "true"}, files={"files": (name, data, "application/octet-stream")})
        assert r.status_code == 200, r.text
        assert r.json()["results"][0]["outcome"] == "REJECTED", (name, r.json()["results"][0])


def test_chat_attachment_rejects_docx_and_hwp(scenario):
    _, _, admin = scenario
    sid = admin.post("/api/sessions", json={}).json()["session_id"]
    for name, data in (("g.docx", S.make_docx(S.p("본문 " + _rand_token()))), ("h.hwp", S.make_hwp([_rand_token()]))):
        r = admin.post(f"/api/sessions/{sid}/attachments", files={"files": (name, data, "application/octet-stream")})
        assert r.status_code == 200, r.text
        it = r.json()["items"][0]
        assert it["outcome"] == "REJECTED" and "관리자" in it["detail"] and "document_id" not in it


# ------------------------------------------------------------------ ⑥ worker → 후보 → 승인 → 검색 E2E
def _body_paras(token: str) -> list[str]:
    intro = [f"{i}. 전원 사양과 설치 환경 조건(온도, 습도, 접지, 수평 상태)을 사전에 확인하십시오." for i in range(1, 41)]    # 약 2400자 → 구간 1 을 채운다
    leak = [f"{i}. 시약 라인과 배수 필터를 점검하고 누액 여부를 확인합니다." for i in range(1, 25)]
    return ["SYNTHETIC 3100 사용자 매뉴얼", "Ver. 2.1", "개정일 2026-01-10", f"관리 {token}"] + intro + ["3. 누액 점검 방법"] + leak


def _upload_and_wait(admin, name: str, data: bytes, mime: str, until=("NEEDS_REVIEW", "FAILED"), timeout=120):
    r = admin.post("/api/imports", data={"data_type": "MANUAL", "attested": "true"}, files={"files": (name, data, mime)})
    assert r.status_code == 200, r.text
    res = r.json()["results"][0]
    assert res["outcome"] == "REGISTERED", res
    did = uuid.UUID(res["document_id"])
    end = time.monotonic() + timeout
    with SessionLocal() as db:
        while time.monotonic() < end:
            db.expire_all()
            if db.get(Document, did).status in until:
                return did
            time.sleep(0.5)
    raise AssertionError(f"처리 대기 시간 초과(worker 가 현재 코드로 기동 중인지 확인): {did}")


@pytest.mark.parametrize("fmt", ["docx", "hwp"])
def test_office_manual_end_to_end(scenario, fmt):
    data, _, admin = scenario
    paras = _body_paras(_rand_token())
    if fmt == "docx":
        raw, mime, label = S.make_docx("".join(S.p(t) for t in paras), media=1), DOCX, "DOCX"
    else:
        raw, mime, label = S.make_hwp(paras, noise=True, images=1), HWP, "HWP"
    expected = office.extract(raw, mime).blocks
    assert len(expected) >= 2 and "누액 점검 방법" not in expected[0]      # 검색 근거가 2번째 구간 이후에 있어야 '구간 번호' 인용을 검증할 수 있다
    did = _upload_and_wait(admin, f"office_{uuid.uuid4().hex[:8]}.{fmt}", raw, mime)
    with SessionLocal() as db:
        d = db.get(Document, did)
        assert d.status == "NEEDS_REVIEW", d.last_error
        assert d.page_count == len(expected)
        pg = list(db.scalars(select(Page).where(Page.document_id == did).order_by(Page.page_no)))
        assert [p.ocr_text for p in pg] == expected
        assert {p.text_source for p in pg} == {label + "_TEXT"} and all(p.status == "DONE" and p.words is None and p.ocr_engine == "office-extract" for p in pg)
        cand = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == did, RecordCandidate.status != "SUPERSEDED"))
        flds = {f.field_name: f for f in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == cand.candidate_id))}
        assert flds["models"].normalized_value == "3100" and flds["models"].page_no == 1       # Master 표준명, 근거 '구간' 번호
        assert flds["doc_version"].normalized_value == "2.1" and flds["doc_version"].page_no == 1
        assert "SYNTHETIC 3100" in (flds["title"].normalized_value or flds["title"].raw_value or "")
        cid = cand.candidate_id
    det = admin.get(f"/api/candidates/{cid}").json()
    codes = [i["code"] for i in (det.get("latest_case") or {}).get("items", [])]
    assert "HAL-01" not in codes, codes
    # 원문 구간 조회(검수 화면)는 텍스트로, 이미지는 없다
    pt = admin.get(f"/api/sources/documents/{did}/pages/1").json()["page"]
    assert pt["text_source"] == label + "_TEXT" and "SYNTHETIC 3100" in pt["ocr_text"]
    assert admin.get(f"/api/sources/documents/{did}/pages/1/image").status_code == 404
    ap = admin.post(f"/api/candidates/{cid}/approve", json={})
    assert ap.status_code == 200, ap.text
    with SessionLocal() as db:
        k = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == did))
        assert k.models == ["3100"] and k.doc_version == "2.1"
        chunks = list(db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.knowledge_id == k.knowledge_id).order_by(KnowledgeChunk.page_no)))
        assert [c.text for c in chunks] == expected
        ctx, _ = _ctx(db, data)
        r = tools.execute(ctx, "search_manuals", {"query": "누액 점검 방법", "model": "3100", "limit": 3})
        assert r["status"] == "OK"
        top = r["records"][0]
        assert top["source_format"] == label and top["models"] == ["3100"]
        assert top["locator"] == f"본문 {top['page_no']}번째 구간(원본 쪽 번호 아님)" and "쪽" not in top["locator"].replace("원본 쪽 번호 아님", "")
        assert "누액" in top["excerpt"] and top["page_no"] >= 2


def test_pdf_search_result_keeps_page_locator(scenario):
    from tests.test_pilot_manual_stage1 import _mk_doc
    data, _, _ = scenario
    with SessionLocal() as db:
        ctx, u = _ctx(db, data)
        _mk_doc(db, u, "쪽 인용 시험", ["3100"], {1: "표지", 4: "누액 점검 방법 안내"})
        rec = tools.execute(ctx, "search_manuals", {"query": "누액 점검", "limit": 3})["records"][0]
        assert rec["source_format"] == "PDF" and rec["locator"] == "4쪽" and rec["page_no"] == 4
        db.rollback()


def test_unsupported_and_empty_office_files_fail_without_retry(scenario):
    _, _, admin = scenario
    enc = S.make_hwp(["본문 " + _rand_token()], flags=0x02)
    did = _upload_and_wait(admin, f"enc_{uuid.uuid4().hex[:8]}.hwp", enc, HWP)
    img_only = S.make_docx(S.p(""), media=1, raw_document=None)
    did2 = _upload_and_wait(admin, f"img_{uuid.uuid4().hex[:8]}.docx", img_only + b"", DOCX)
    with SessionLocal() as db:
        d, d2 = db.get(Document, did), db.get(Document, did2)
        assert d.status == "FAILED" and "UNSUPPORTED_FILE" in (d.last_error or "") and "암호" in d.last_error
        assert d2.status == "FAILED" and "NO_TEXT" in (d2.last_error or "")
        assert db.scalar(select(RecordCandidate).where(RecordCandidate.document_id.in_([did, did2]))) is None      # 후보를 만들지 않는다
