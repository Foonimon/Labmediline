# API 목록 (자동 생성 — 상세 스키마는 실행 중 서버의 `/docs`, `/openapi.json`)

인증: httpOnly 쿠키(`/api/auth/login`). 변경 요청은 헤더 `X-Requested-With: labmediline` 필수(CSRF). 오류 형식: `{detail:{code,message}}`.

| 메서드 | 경로 | 요약 | 태그 |
|---|---|---|---|
| GET | `/api/admin/audit` | Audit Log |  |
| GET | `/api/admin/users` | Users |  |
| GET | `/api/analytics/failures` | Failures | cbr |
| GET | `/api/auth/config` | Auth Config | auth |
| POST | `/api/auth/login` | Login | auth |
| POST | `/api/auth/logout` | Logout | auth |
| GET | `/api/auth/me` | Me | auth |
| GET | `/api/auth/session` | Session | auth |
| GET | `/api/cal` | Cal | records |
| GET | `/api/candidates` | List Candidates | candidates |
| GET | `/api/candidates/{candidate_id}` | Get Candidate | candidates |
| PATCH | `/api/candidates/{candidate_id}` | Revise | candidates |
| POST | `/api/candidates/{candidate_id}/approve` | Approve | candidates |
| GET | `/api/candidates/{candidate_id}/customers` | Customer Options | candidates |
| POST | `/api/candidates/{candidate_id}/reject` | Reject | candidates |
| POST | `/api/candidates/{candidate_id}/validate` | Revalidate | candidates |
| PATCH | `/api/cbr/cases/{case_id}` | Fix Case | cbr |
| GET | `/api/cbr/knowledge` | Knowledge | cbr |
| GET | `/api/cbr/requests/{request_id}` | Get Request | cbr |
| POST | `/api/cbr/requests/{request_id}/retry` | Retry Request | cbr |
| GET | `/api/cbr/settings` | Get Settings | cbr |
| POST | `/api/cbr/settings` | Propose Settings | cbr |
| GET | `/api/cbr/symptoms` | Symptoms | cbr |
| POST | `/api/cbr/symptoms/{code}/synonyms` | Add Synonym | cbr |
| GET | `/api/cbr/tools` | Tools | cbr |
| GET | `/api/customers` | Customers | records |
| GET | `/api/customers/{customer_id}` | Customer Detail | records |
| GET | `/api/customers/{customer_id}/sales` | Customer Sales | records |
| GET | `/api/dashboard/summary` | Dashboard | records |
| GET | `/api/devices` | Devices | records |
| GET | `/api/documents` | List Documents | imports |
| GET | `/api/documents/{document_id}` | Document Detail | imports |
| GET | `/api/harness/versions` | Harness Versions | harness |
| POST | `/api/harness/versions` | Create Version | harness |
| POST | `/api/harness/versions/{version}/activate` | Activate | harness |
| POST | `/api/harness/versions/{version}/regression` | Regression | harness |
| POST | `/api/harness/versions/{version}/rollback` | Rollback | harness |
| GET | `/api/health` | Health |  |
| GET | `/api/imports` | List Batches | imports |
| POST | `/api/imports` | Upload | imports |
| POST | `/api/imports/documents/{document_id}/retry` | Retry | imports |
| GET | `/api/imports/{batch_id}` | Batch Detail | imports |
| GET | `/api/integration/files/{document_id}` | File Detail | integration |
| POST | `/api/integration/files/{document_id}/approve-verified` | Approve Verified | integration |
| POST | `/api/integration/files/{document_id}/revalidate` | Revalidate File | integration |
| GET | `/api/integration/files/{document_id}/rows` | File Rows | integration |
| GET | `/api/integration/folders` | Folders | integration |
| POST | `/api/integration/folders/import` | Folder Import | integration |
| PUT | `/api/integration/mappings/{mapping_id}` | Update Mapping | integration |
| GET | `/api/integration/master/customers/{customer_id}` | Customer Master | integration |
| GET | `/api/integration/meta` | Meta | integration |
| GET | `/api/integration/models` | Models | integration |
| GET | `/api/integration/overview` | Overview | integration |
| POST | `/api/integration/revalidate-unlinked` | Revalidate Unlinked | integration |
| POST | `/api/master-changes` | Create | master-changes |
| GET | `/api/master-changes` | List Requests | master-changes |
| GET | `/api/master-changes/targets` | Targets | master-changes |
| GET | `/api/master-changes/{rid}` | Get One | master-changes |
| PATCH | `/api/master-changes/{rid}` | Edit | master-changes |
| POST | `/api/master-changes/{rid}/approve` | Approve | master-changes |
| POST | `/api/master-changes/{rid}/cancel` | Cancel | master-changes |
| POST | `/api/master-changes/{rid}/reject` | Reject | master-changes |
| POST | `/api/master-changes/{rid}/submit` | Submit | master-changes |
| GET | `/api/memories` | Memories | sessions |
| POST | `/api/memories` | Add Memory | sessions |
| DELETE | `/api/memories/{memory_id}` | Del Memory | sessions |
| GET | `/api/monitor/checkpoints` | List Checkpoints | monitor |
| GET | `/api/monitor/jobs` | List Jobs | monitor |
| POST | `/api/monitor/jobs/{job_id}/requeue` | Requeue | monitor |
| GET | `/api/monitor/overview` | Overview | monitor |
| GET | `/api/qc` | Qc | records |
| GET | `/api/qc/export.csv` | Qc Csv | records |
| GET | `/api/quality/cases` | List Cases | quality |
| GET | `/api/quality/cases/{case_id}` | Case Detail | quality |
| POST | `/api/quality/cases/{case_id}/reviews` | Add Review | quality |
| GET | `/api/quality/issue-types` | Issue Types | quality |
| GET | `/api/quality/summary` | Summary | quality |
| GET | `/api/reports` | Reports | records |
| GET | `/api/reports/{report_id}` | Report Detail | records |
| GET | `/api/sessions` | List Sessions | sessions |
| POST | `/api/sessions` | Create Session | sessions |
| PATCH | `/api/sessions/{session_id}` | Patch Session | sessions |
| GET | `/api/sessions/{session_id}/inbox` | Inbox | sessions |
| GET | `/api/sessions/{session_id}/messages` | Messages | sessions |
| GET | `/api/sessions/{session_id}/work-record` | Get Work Record | sessions |
| PATCH | `/api/sessions/{session_id}/work-record` | Edit Work Record | sessions |
| POST | `/api/sessions/{session_id}/work-record/submit` | Submit Work Record | sessions |
| GET | `/api/settings/status` | Status |  |
| GET | `/api/sources/documents/{document_id}/original` | Original | imports |
| GET | `/api/sources/documents/{document_id}/pages/{page_no}` | Page Text | imports |
| GET | `/api/sources/documents/{document_id}/pages/{page_no}/image` | Page Image | imports |
| POST | `/api/v1/agent/runs` | Create Run | sessions |
| GET | `/api/v1/agent/runs/{run_id}` | Get Run | sessions |
| POST | `/api/v1/agent/runs/{run_id}/cancel` | Cancel Run | sessions |
| GET | `/api/v1/agent/runs/{run_id}/events` | Run Events | sessions |
| POST | `/api/v1/agent/runs/{run_id}/manual-result` | Manual Result | sessions |
| GET | `/api/web-search/log` | Web Log | sessions |
