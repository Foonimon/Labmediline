# Labmediline 개발 지침

CLAUDE.md 및 docs/handoff/03_Owner_추가요구사항_원문.md의 최신 Owner 지시(A28 포함), docs/handoff/04_구현현황_STATUS.md, docs/handoff/08_REQUIREMENTS_TRACEABILITY.md를 우선 참조한다. Claude 전용 Hook 자동 실행을 가정하지 않는다. A26 브랜치 격리/자동 배포 금지 부분은 A28 데모 단계 SUPERSEDED. 검증된 논리 단위 Commit→전체 전송 이력 보안·실제 Railway 백업/복원·증분 migration 및 호환 확인→명시 Push→Railway/실웹 검증. 미입증 배포만 차단하고 로컬 개발 지속. 운영 데이터 보호, 비용·자격 증명·실직원 활성 제한 및 기존 A21~A27 범위 유지.


A29: 원본 private dev DAG를 release/remote에 merge하지 않는다. 비식별 release parent·source checkpoint·tree·SHA 대응과 전체 전송 이력 보안 검사를 유지한다. 실제 PG18 DB/원본 volume 보호 gate 미입증 시 배포만 BLOCKED.


A31: activated model planner precedes natural-language rule paths; model may only use typed tools, no self-approval/SQL/authority bypass. Offline restricted clearly labeled. Preserve actual source, safety, pending and scope; do not claim Mock as real inference. Remaining A31/A21~A30 obligations retained.
