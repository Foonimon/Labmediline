# 남은 구현·검증 리스트 — Owner 확정 로드맵 P1~P5 (2026-12-03 갱신)

근거: ADR-OWNER-20261203-OD(OD-01~10), `OWNER_APPROVED_PLAN_2026-12-03.md`. 이전판(2026-12-02 `e8ac0bf`)의 A/B/C 번호는 괄호로 유지(대체 관계 추적). 이전 예약 작업은 되살리지 않음.
상태 표기: IMPLEMENTED · MOCK_PASS · LOCAL_PASS · LIVE_PASS · DEPLOYED · OWNER_ACCEPTED · BLOCKED.
기준(실측 2026-12-03): GitHub wip = Railway api/web/hermes `f193cef`, 운영 DB revision 0019, SR·QC·Cal 0건.

## 종료·반려
- (B5) 신규 Gemini 모델(Hydrogen) — **반려**(OD-05).
- (B6) Anthropic 서면 문의 — **종료**(OD-01 해결 완료 지정).
- (B1) Hermes 채팅 열람 범위 — **결정됨**(OD-03: 업무 원문 허용, 개인 기억·업무 외·인증정보 제외).
- (B3)(B4) 메뉴·에이전트 화면 — **결정됨**(OD-08) → P4 구현.

## P1 안정화
| ID | 작업 | 완료 조건 | 상태 |
|---|---|---|---|
| P1-T1 (C7) | SR R2 정본 중복 수정: 같은 원본 재처리 = 같은 계보·새 버전, 정본은 개정(report_id 유지) | `test_sr_dup_repro` R2 strict xfail → PASS, 전체 회귀 PASS | **LOCAL_PASS**(격리 QA 256 PASS, xfail 0) · 운영 배포 전(승인 대기) |
| P1-T2 (A1) | 운영 웹검색 실제 출처 확인 | Owner 화면에서 "웹검색 실행 · 출처 n건" + web_sources>0 | BLOCKED(Owner QA) |
| P1-T3 (A2) | Hermes 실제 도구 호출·제안 생성 | Owner "시스템 상태 점검" → 도구 호출·제안 | **LIVE_PASS**(2026-12-03 Owner 화면: 운영 상태·실패 문서·격리 작업·후보 분포 보고, 토큰 30,995) |
| P1-T4 (A3) | Claude Pro 사용량 차감 실측 | claude.ai 사용량 화면 전후 | BLOCKED(Owner QA) |
| P1-T5 (A4) | 12/02 배포 UI 확인 | Owner 확인 | BLOCKED(Owner QA) |
| P1-T6 (C3) | Hermes 토큰 기준선(요청당 입력 4.9만~9.7만) 원인 계측·절감안 | 격리 동일 시나리오 전후 비교 | **LOCAL_PASS**(호출당 -50%, 점검 -45%) · DEPLOYED 후 Owner 화면 토큰 확인 |
| P1-T7 | 백업·복구·롤백 설계와 격리 시험(운영 Postgres 백업 0건) | 격리 복원 시험 PASS, 운영 적용은 Owner 승인(비용 시) | **LOCAL_PASS**(`BACKUP_RESTORE_PLAN.md`, DB·롤백·파일·Hermes 폴더) · 운영 백업 미활성(플랜·비용 승인 대기) |
| P1-T8 | D-6 쪽 분할 후속 연결 계획 | R2 수정 후 | **LOCAL_PASS** S1·S2 구현(`create_from_pages`, 쪽별 계보, SPLIT-01 경고) — `test_sr_page_split` 7건·전체 266 PASS. S3 전산화본 연결·S4 앵커 제약(migration, 백업 후) 남음 |
| P1-T9 (B2) | Google 검색 제안 칩 공식 조건·영향 보고 | 보고 후 Owner 결정 | **LOCAL_PASS** Owner A안 결정(2026-12-03) 구현: 칩 원문 격리 표시, 타 직원 웹 출처 도메인만, 2년 보관 정리, 의심 발췌 비표시 — MockTransport 시험 3건. 실제 칩 화면은 배포 후 Owner 확인 |

## P2 Hermes 완성 (백업·복구·권한 검증 통과 전 운영 자율 쓰기 금지)
- (C1) 작업별 선택 로딩 읽기 도구: 검수 후보·차단 코드·직접 등록·독립 검수·CBR 10종.
- OD-03 업무 채팅 원문 검수 도구(개인 기억·업무 외·인증정보 제외, 접근 감사, 직원 고지 확인 후 활성).
- OD-02/04 자율 데이터 정정 도구(제한된 관리 도구, 변경 전후 근거·작업 ID·롤백), Gemini 업무 지침 버전 관리.
- (C2) 검증 기준, (C4) 기억·스킬 분리·승격, 일일/중대 오류 보고, 스케줄러·cron 중복 방지, 재시작 복구 시험.

## P3 업무 데이터
- (C5) 책갈피1 SR 35쪽 적재(배포된 기능, Owner 업로드·지정 검토자), 수량 대사.
- (C6) 신규 SR Gemini 비전 판독·쪽 분할, QC/Cal 적재, A34 콜 접수→배정→처리→해결, RQ-01 구조화 기억, RQ-03 평가 저장소, (C10) Raw 3개월 미리보기, WP10 원본·행·후보·정본·참조·검수·검색 가능 수량과 볼륨 대사, A32 독립 검수·KPI 연결.

## P4 직원 환경
- OD-08 팀장 지정(관리자 직원 관리)·공용 메모 승인(팀장 업무 현황) 메뉴 복원, 실제 역할·부서 기준 지시 판별, 동료 배정 구분, 개인 메모 분리, TO DO·보고 실제 데이터 연동.
- (C8) 이력 기반 선제 일정, (C9) 고객 문의 응대 매뉴얼·담당자 일정 안내, KPI SQL 집계 ↔ AI 해석 분리(가중치·목표·인사 등급 미확정).

## P5 2027
- (C11) 음성 대화, Slack 콜방 대체 — 이번 범위로 앞당기지 않음.
