"""Owner 2026-12-09: 압축파일(.zip) 하나로 매뉴얼 여러 개 등록 — 안의 파일을 풀어 각각 일반 업로드와 같은 검사. 합성 데이터만."""
import io
import uuid
import zipfile

from sqlalchemy import select

from app.api.imports import expand_zip
from app.db import SessionLocal
from app.models import Document
from tests import office_synth as S
from tests.conftest import client_for
from tests.test_pilot_office_formats import _rand_token


def _docx(head):
    tok = _rand_token()
    return S.make_docx("".join(S.p(t) for t in [head, "목차"] + [f"{i}. 합성 점검 {tok}" for i in range(1, 6)]))


def _zip(entries, cp949_names=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries:
            if name in cp949_names:   # Windows 탐색기 압축처럼 UTF-8 표시 없이 CP949 이름(바이트 그대로 기록)
                class _Cp949Info(zipfile.ZipInfo):
                    __slots__ = ()

                    def _encodeFilenameFlags(self):
                        return self.filename.encode("cp437"), self.flag_bits
                z.writestr(_Cp949Info(name.encode("cp949").decode("cp437")), data)
            else:
                z.writestr(name, data)
    return buf.getvalue()


def test_expand_zip_rules():
    inner = _zip([("a.pdf", b"x")])
    data = _zip([("폴더/합성 매뉴얼.docx", b"d"), ("__MACOSX/._x.docx", b"m"), (".hidden.pdf", b"h"), ("~$temp.docx", b"t"),
                 ("중첩.zip", inner), ("한글이름.hwp", b"h2")], cp949_names=("한글이름.hwp",))
    out, skipped = expand_zip("묶음.zip", data)
    names = [n for n, _, _ in out]
    assert names == ["합성 매뉴얼.docx", "한글이름.hwp"]                       # 숨김·시스템·임시 파일 제외, CP949 이름 복원
    assert out[0][2] == "zip:묶음.zip/폴더/합성 매뉴얼.docx"
    assert [s["filename"] for s in skipped] == ["중첩.zip"]                    # 압축 안의 압축은 풀지 않음
    assert expand_zip("x.zip", b"not a zip")[1][0]["outcome"] == "REJECTED"


def test_zip_upload_registers_each_manual():
    admin = client_for("admin@demo.local")
    a, b = f"합성A-{uuid.uuid4().hex[:6]}.docx", f"합성B-{uuid.uuid4().hex[:6]}.docx"
    data = _zip([(a, _docx("합성 장비 A 설명서")), (b, _docx("합성 장비 B 설명서")), ("메모.txt", b"text")])
    r = admin.post("/api/imports", data={"data_type": "MANUAL", "attested": "true"},
                   files={"files": (f"manuals-{uuid.uuid4().hex[:6]}.zip", data, "application/zip")})
    assert r.status_code == 200, r.text
    res = {x["filename"]: x["outcome"] for x in r.json()["results"]}
    assert res[a] == "REGISTERED" and res[b] == "REGISTERED" and res["메모.txt"] == "REJECTED"
    assert r.json()["reconciliation"]["reconciled"] is True
    with SessionLocal() as db:
        d = db.scalar(select(Document).where(Document.filename == a))
        assert d.data_type == "MANUAL" and d.origin_path.startswith("zip:manuals-") and d.origin_path.endswith("/" + a)
    staff = client_for("staff.a@demo.local")
    assert staff.post("/api/imports", data={"data_type": "MANUAL", "attested": "true"},
                      files={"files": ("x.zip", data, "application/zip")}).status_code == 403
