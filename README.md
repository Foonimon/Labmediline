# Labmediline — 통합 AI 업무지원 시스템 (MVP 1~4단계, 개발 중)

> ⚠️ 진행 중인 WIP 브랜치입니다. 로컬 개발 전용이며 실제 회사 데이터·유료 API·외부 배포를 사용하지 않습니다.

- **인수인계 시작점:** [`docs/handoff/00_인수인계_프롬프트.md`](docs/handoff/00_인수인계_프롬프트.md)
- 구현 현황·실행 방법: [`docs/handoff/04_구현현황_STATUS.md`](docs/handoff/04_구현현황_STATUS.md)
- UI 설계 시안(정적, 합성 예시): [`docs/ui-prototype/index.html`](docs/ui-prototype/index.html)
- 요구사항 정본: `docs/handoff/01`(기획서 v2.2) · `02`(실행 프롬프트) · `03`(Owner 추가 요구 원문)

## 빠른 실행 (백엔드)
```bash
cp .env.example .env          # POSTGRES_PASSWORD, SECRET_KEY 입력
docker compose up -d db
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed --reset   # ⚠️ 로컬 DB 를 초기화합니다
.venv/bin/uvicorn app.main:app --port 8000 # http://127.0.0.1:8000/docs
```
OCR 은 호스트에 `tesseract-ocr tesseract-ocr-kor poppler-utils fonts-nanum` 이 필요합니다. 프론트엔드(`frontend/`)는 아직 없으며 `docker compose up` 전체 실행은 현재 동작하지 않습니다.
