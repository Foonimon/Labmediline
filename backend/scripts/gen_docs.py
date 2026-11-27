"""ERD(Mermaid)·API 목록 자동 생성 → docs/ERD.md, docs/API.md (코드가 정본, 문서는 파생)."""
from app.config import REPO_DIR
from app.db import Base
from app import models  # noqa: F401
from app.main import app

def erd() -> str:
    lines = ["# ERD (자동 생성: `python -m scripts.gen_docs`)", "", "모든 테이블·FK 는 `backend/app/models.py` 와 Alembic migration 이 정본이다.", "", "```mermaid", "erDiagram"]
    for t in sorted(Base.metadata.tables.values(), key=lambda t: t.name):
        lines.append(f"  {t.name} {{")
        for c in t.columns:
            typ = type(c.type).__name__.replace(" ", "")
            key = " PK" if c.primary_key else (" FK" if c.foreign_keys else "")
            lines.append(f"    {typ} {c.name}{key}")
        lines.append("  }")
    for t in Base.metadata.tables.values():
        for fk in t.foreign_keys:
            lines.append(f"  {fk.column.table.name} ||--o{{ {t.name} : \"{fk.parent.name}\"")
    lines.append("```")
    return "\n".join(lines) + "\n"

def api() -> str:
    spec = app.openapi()
    out = ["# API 목록 (자동 생성 — 상세 스키마는 실행 중 서버의 `/docs`, `/openapi.json`)", "",
           "인증: httpOnly 쿠키(`/api/auth/login`). 변경 요청은 헤더 `X-Requested-With: labmediline` 필수(CSRF). 오류 형식: `{detail:{code,message}}`.", "",
           "| 메서드 | 경로 | 요약 | 태그 |", "|---|---|---|---|"]
    for path, ops in sorted(spec["paths"].items()):
        for m, op in ops.items():
            out.append(f"| {m.upper()} | `{path}` | {op.get('summary','')} | {', '.join(op.get('tags', []))} |")
    return "\n".join(out) + "\n"

if __name__ == "__main__":
    (REPO_DIR / "docs" / "ERD.md").write_text(erd(), encoding="utf-8")
    (REPO_DIR / "docs" / "API.md").write_text(api(), encoding="utf-8")
    print("docs/ERD.md, docs/API.md 생성")
