# API 목록 (자동 생성 — 상세 스키마는 실행 중 서버의 `/docs`, `/openapi.json`)

인증: httpOnly 쿠키(`/api/auth/login`). 변경 요청은 헤더 `X-Requested-With: labmediline` 필수(CSRF). 오류 형식: `{detail:{code,message}}`.

| 메서드 | 경로 | 요약 | 태그 |
|---|---|---|---|
| GET | `/api/activities` | List Activities | practice |
| GET | `/api/activities/kpi` | Activity Kpi | practice |
| GET | `/api/activities/review/flagged` | Flagged Activities | practice |
| GET | `/api/activities/{activity_id}` | Get Activity | practice |
| POST | `/api/activities/{activity_id}/confirm` | Confirm Activity | practice |
| PUT | `/api/activities/{activity_id}/participants` | Set Participants | practice |
| POST | `/api/admin/asset-reconcile/apply` | Apply | asset-reconcile |
| POST | `/api/admin/asset-reconcile/hold` | Hold | asset-reconcile |
| POST | `/api/admin/asset-reconcile/partners` | Register Partners | asset-reconcile |
| POST | `/api/admin/asset-reconcile/preview` | Preview | asset-reconcile |
| POST | `/api/admin/asset-reconcile/refresh` | Refresh | asset-reconcile |
| GET | `/api/admin/audit` | Audit Log |  |
| POST | `/api/admin/hermes/answer-rules/run` | Coach Run | hermes |
| POST | `/api/admin/hermes/answer-rules/{rule_id}` | Coach Rule | hermes |
| GET | `/api/admin/hermes/changes` | Hermes Changes | hermes |
| POST | `/api/admin/hermes/changes/{audit_id}/undo` | Hermes Change Undo | hermes |
| GET | `/api/admin/hermes/cleanup` | Cleanup List | hermes |
| POST | `/api/admin/hermes/cleanup` | Cleanup | hermes |
| GET | `/api/admin/hermes/conversation` | Conversation | hermes |
| GET | `/api/admin/hermes/image/{image_id}` | Get Image | hermes |
| POST | `/api/admin/hermes/instruct` | Instruct | hermes |
| GET | `/api/admin/hermes/instruct/{job_id}` | Instruct Result | hermes |
| POST | `/api/admin/hermes/kill` | Kill | hermes |
| GET | `/api/admin/hermes/learning` | Learning | hermes |
| GET | `/api/admin/hermes/overview` | Overview | hermes |
| POST | `/api/admin/hermes/skills/{name}/activate` | Skill Activate | hermes |
| POST | `/api/admin/hermes/skills/{name}/rollback` | Skill Rollback | hermes |
| GET | `/api/admin/hermes/status` | Status | hermes |
| GET | `/api/admin/hermes/tasks` | Tasks | hermes |
| POST | `/api/admin/hermes/tasks/{task_id}/decide` | Decide | hermes |
| GET | `/api/admin/hermes/tasks/{task_id}/dev-spec` | Dev Spec | hermes |
| POST | `/api/admin/hermes/tasks/{task_id}/stage` | Task Stage | hermes |
| POST | `/api/admin/hermes/upload` | Upload Image | hermes |
| GET | `/api/admin/ops-readonly` | Admin List Queries | ops-readonly |
| GET | `/api/admin/ops-readonly/{name}` | Admin Query | ops-readonly |
| GET | `/api/admin/practice-roles` | List Roles | practice |
| POST | `/api/admin/practice-roles` | Grant Role | practice |
| POST | `/api/admin/practice-roles/{role_id}/revoke` | Revoke Role | practice |
| GET | `/api/admin/sr-diagnostics` | Sr Diagnostics | sr-diagnostics |
| POST | `/api/admin/sr-reprocess` | Start | sr-reprocess |
| GET | `/api/admin/sr-reprocess/candidates` | Candidates | sr-reprocess |
| GET | `/api/admin/sr-reprocess/status` | Status | sr-reprocess |
| POST | `/api/admin/sr-transcript/import` | Import  | sr-transcript |
| GET | `/api/admin/sr-transcript/reviewers` | Reviewers | sr-transcript |
| GET | `/api/admin/sr/customer-suggestions` | Customer Suggestions | sr-diagnostics |
| POST | `/api/admin/sr/force-approve` | Force Approve | sr-transcript |
| GET | `/api/admin/users` | Users |  |
| POST | `/api/admin/users` | Create User | users |
| PATCH | `/api/admin/users/{user_id}` | Patch User | users |
| POST | `/api/admin/users/{user_id}/reset-password` | Reset Password | users |
| GET | `/api/analytics/failures` | Failures | cbr |
| GET | `/api/asset-holdings` | List Holdings | asset-reconcile |
| GET | `/api/auth/config` | Auth Config | auth |
| POST | `/api/auth/login` | Login | auth |
| POST | `/api/auth/login-form` | Login Form | auth |
| POST | `/api/auth/logout` | Logout | auth |
| GET | `/api/auth/me` | Me | auth |
| POST | `/api/auth/password` | Change Password | users |
| GET | `/api/auth/session` | Session | auth |
| GET | `/api/cal` | Cal | records |
| GET | `/api/calls` | List Calls | calls |
| POST | `/api/calls` | Create Call | calls |
| PATCH | `/api/calls/{call_id}` | Patch Call | calls |
| GET | `/api/candidates` | List Candidates | candidates |
| POST | `/api/candidates/approve-verified` | Approve Verified | candidates |
| POST | `/api/candidates/discard` | Discard Bulk | candidates |
| GET | `/api/candidates/duplicates` | Duplicates | candidates |
| GET | `/api/candidates/{candidate_id}` | Get Candidate | candidates |
| PATCH | `/api/candidates/{candidate_id}` | Revise | candidates |
| POST | `/api/candidates/{candidate_id}/approve` | Approve | candidates |
| GET | `/api/candidates/{candidate_id}/customers` | Customer Options | candidates |
| POST | `/api/candidates/{candidate_id}/discard` | Discard One | candidates |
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
| GET | `/api/comparisons` | List Studies | comparisons |
| GET | `/api/comparisons/convertible` | Convertible | comparisons |
| GET | `/api/comparisons/documents` | List Documents | comparisons |
| GET | `/api/comparisons/documents/{document_id}` | Document Detail | comparisons |
| PUT | `/api/comparisons/documents/{document_id}` | Link Document | comparisons |
| POST | `/api/comparisons/documents/{document_id}/approve` | Approve Document | comparisons |
| POST | `/api/comparisons/documents/{document_id}/convert` | Convert | comparisons |
| POST | `/api/comparisons/documents/{document_id}/reject` | Reject Document | comparisons |
| POST | `/api/comparisons/documents/{document_id}/reread` | Reread | comparisons |
| GET | `/api/comparisons/{study_id}` | Get Study | comparisons |
| PUT | `/api/comparisons/{study_id}` | Link Study | comparisons |
| DELETE | `/api/comparisons/{study_id}` | Void Study | comparisons |
| POST | `/api/comparisons/{study_id}/approve` | Approve Study | comparisons |
| POST | `/api/comparisons/{study_id}/reject` | Reject Study | comparisons |
| GET | `/api/customer-notes/pending` | Pending Notes | practice |
| POST | `/api/customer-notes/{note_id}/review` | Review Note | practice |
| GET | `/api/customers` | Customers | records |
| GET | `/api/customers/{customer_id}` | Customer Detail | records |
| PUT | `/api/customers/{customer_id}/location` | Set Customer Location | records |
| GET | `/api/customers/{customer_id}/nearby-same-model` | Nearby Same Model | records |
| POST | `/api/customers/{customer_id}/notes` | Add Note | records |
| DELETE | `/api/customers/{customer_id}/notes/{note_id}` | Del Note | records |
| GET | `/api/customers/{customer_id}/sales` | Customer Sales | records |
| GET | `/api/dashboard/summary` | Dashboard | records |
| GET | `/api/devices` | Devices | records |
| GET | `/api/devices/source-check.csv` | Device Source Check Csv | records |
| POST | `/api/direct-records` | Register | direct-records |
| GET | `/api/direct-records` | Records | direct-records |
| GET | `/api/direct-records/eligible` | Eligible | direct-records |
| GET | `/api/documents` | List Documents | imports |
| GET | `/api/documents/{document_id}` | Document Detail | imports |
| GET | `/api/files/generated/{file_id}` | Generated File | sessions |
| GET | `/api/graph` | Graph | graph |
| GET | `/api/graph/find` | Find | graph |
| GET | `/api/graph/neighbors` | Neighbors | graph |
| GET | `/api/graph/semantic` | Semantic Cases | graph |
| GET | `/api/harness/versions` | Harness Versions | harness |
| POST | `/api/harness/versions` | Create Version | harness |
| POST | `/api/harness/versions/{version}/activate` | Activate | harness |
| POST | `/api/harness/versions/{version}/regression` | Regression | harness |
| POST | `/api/harness/versions/{version}/rollback` | Rollback | harness |
| GET | `/api/health` | Health |  |
| POST | `/api/hermes/mcp` | Mcp | hermes |
| GET | `/api/imports` | List Batches | imports |
| POST | `/api/imports` | Upload | imports |
| POST | `/api/imports/documents/{document_id}/reprocess` | Reprocess | imports |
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
| GET | `/api/knowledge` | List Knowledge | knowledge |
| POST | `/api/knowledge/from-message` | From Message | knowledge |
| PUT | `/api/knowledge/{knowledge_id}` | Edit Knowledge | knowledge |
| DELETE | `/api/knowledge/{knowledge_id}` | Delete Knowledge | knowledge |
| GET | `/api/lookup/customers` | Lookup Customers | records |
| GET | `/api/lookup/devices` | Lookup Devices | records |
| GET | `/api/lookup/staff` | Lookup Staff | records |
| GET | `/api/manuals` | List Manuals | manuals |
| POST | `/api/manuals` | Upload | manuals |
| POST | `/api/manuals/{document_id}/register` | Register | manuals |
| GET | `/api/manuals/{knowledge_id}/original` | Original | manuals |
| POST | `/api/master-changes` | Create | master-changes |
| GET | `/api/master-changes` | List Requests | master-changes |
| GET | `/api/master-changes/targets` | Targets | master-changes |
| GET | `/api/master-changes/{rid}` | Get One | master-changes |
| PATCH | `/api/master-changes/{rid}` | Edit | master-changes |
| POST | `/api/master-changes/{rid}/apply-now` | Apply Now | master-changes |
| POST | `/api/master-changes/{rid}/approve` | Approve | master-changes |
| POST | `/api/master-changes/{rid}/cancel` | Cancel | master-changes |
| POST | `/api/master-changes/{rid}/reject` | Reject | master-changes |
| POST | `/api/master-changes/{rid}/submit` | Submit | master-changes |
| GET | `/api/me/badges` | Badges | personal_agent |
| GET | `/api/memories` | Memories | sessions |
| POST | `/api/memories` | Add Memory | sessions |
| DELETE | `/api/memories/{memory_id}` | Del Memory | sessions |
| GET | `/api/monitor/checkpoints` | List Checkpoints | monitor |
| GET | `/api/monitor/jobs` | List Jobs | monitor |
| POST | `/api/monitor/jobs/{job_id}/requeue` | Requeue | monitor |
| GET | `/api/monitor/overview` | Overview | monitor |
| GET | `/api/monitor/storage` | Storage Health | monitor |
| POST | `/api/ops/backup/run` | Backup Run | ops |
| GET | `/api/ops/backup/status` | Backup Status | ops |
| GET | `/api/ops/load` | Status | ops |
| POST | `/api/ops/load` | Load | ops |
| GET | `/api/ops/readonly` | List Queries | ops-readonly |
| GET | `/api/ops/readonly/{name}` | Query | ops-readonly |
| POST | `/api/ops/reject-pending` | Reject Pending | ops |
| GET | `/api/oversight/staff/{user_id}` | Staff | oversight |
| GET | `/api/oversight/summary` | Summary | oversight |
| GET | `/api/personal-agent` | Overview | personal_agent |
| GET | `/api/personal-agent/briefings` | Briefings | personal_agent |
| POST | `/api/personal-agent/briefings/{briefing_id}/read` | Mark Read | personal_agent |
| POST | `/api/personal-agent/chat` | Personal Chat | personal_agent |
| GET | `/api/personal-agent/guide` | Proactive Guide | personal_agent |
| POST | `/api/personal-agent/schedule-notifications/{notification_id}/acknowledge` | Acknowledge Schedule Notification | personal_agent |
| PATCH | `/api/personal-agent/settings` | Patch Settings | personal_agent |
| GET | `/api/practical/tasks` | List Tasks | practical_work |
| POST | `/api/practical/tasks` | Create Task | practical_work |
| PATCH | `/api/practical/tasks/{task_id}` | Patch Task | practical_work |
| GET | `/api/practical/tasks/{task_id}/history` | History | practical_work |
| POST | `/api/practical/tasks/{task_id}/links` | Link Task | practical_work |
| GET | `/api/practical/team` | Team Preview | practical_work |
| GET | `/api/public/request` | Public Info | service-requests |
| POST | `/api/public/request` | Submit Request | service-requests |
| POST | `/api/public/request/excel` | Read Excel | service-requests |
| GET | `/api/public/request/form.xlsx` | Excel Form | service-requests |
| GET | `/api/public/request/status/{key}` | Request Status | service-requests |
| GET | `/api/qc` | Qc | records |
| GET | `/api/qc/export.csv` | Qc Csv | records |
| GET | `/api/quality/cases` | List Cases | quality |
| GET | `/api/quality/cases/{case_id}` | Case Detail | quality |
| POST | `/api/quality/cases/{case_id}/reviews` | Add Review | quality |
| GET | `/api/quality/issue-types` | Issue Types | quality |
| GET | `/api/quality/summary` | Summary | quality |
| POST | `/api/questions` | Ask | questions |
| GET | `/api/questions/asked` | Asked | questions |
| GET | `/api/questions/mine` | Mine | questions |
| POST | `/api/questions/{task_id}/answer` | Answer | questions |
| GET | `/api/reports` | Reports | records |
| POST | `/api/reports/direct/sync` | Sync Direct Reports | report-edit |
| PUT | `/api/reports/{report_id}` | Edit Report | report-edit |
| GET | `/api/reports/{report_id}` | Report Detail | records |
| POST | `/api/reports/{report_id}/email` | Report Email | records |
| GET | `/api/reports/{report_id}/pdf` | Report Pdf | records |
| POST | `/api/reports/{report_id}/pdf` | Report Pdf Signed | records |
| POST | `/api/reports/{report_id}/signed` | Save Signed | records |
| GET | `/api/reports/{report_id}/signed` | List Signed | records |
| GET | `/api/reports/{report_id}/signed/{signed_id}` | Get Signed | records |
| POST | `/api/schedule/batch/apply` | Batch Apply | schedule_optimization |
| POST | `/api/schedule/batch/preview` | Batch Preview | schedule_optimization |
| GET | `/api/schedule/events/{event_id}/planning` | Get Planning | schedule_optimization |
| PUT | `/api/schedule/events/{event_id}/planning` | Planning | schedule_optimization |
| GET | `/api/schedule/issues` | Issues | schedule_optimization |
| GET | `/api/schedule/recommend/{customer_id}` | Recommend | schedule_optimization |
| GET | `/api/schedule/route-review` | Route Review | schedule_optimization |
| POST | `/api/schedule/visit-rules` | Draft | schedule_optimization |
| GET | `/api/schedule/visit-rules/{customer_id}` | List Rules | schedule_optimization |
| POST | `/api/schedule/visit-rules/{rule_id}/approve` | Approve | schedule_optimization |
| GET | `/api/service-requests` | List Requests | service-requests |
| GET | `/api/service-requests/plans` | My Plans | service-requests |
| GET | `/api/service-requests/qr` | Qr | service-requests |
| GET | `/api/service-requests/{request_id}` | Get Request | service-requests |
| POST | `/api/service-requests/{request_id}/accept` | Accept | service-requests |
| POST | `/api/service-requests/{request_id}/assign` | Assign | service-requests |
| POST | `/api/service-requests/{request_id}/claim` | Claim | service-requests |
| GET | `/api/service-requests/{request_id}/photos/{n}` | Photo | service-requests |
| POST | `/api/service-requests/{request_id}/precheck` | Precheck | service-requests |
| POST | `/api/service-requests/{request_id}/precheck/guide` | Precheck Guide | service-requests |
| POST | `/api/service-requests/{request_id}/precheck/{action_id}` | Precheck Done | service-requests |
| POST | `/api/service-requests/{request_id}/reject` | Reject | service-requests |
| POST | `/api/service-requests/{request_id}/release` | Release | service-requests |
| POST | `/api/service-requests/{request_id}/repair-in` | Repair In | service-requests |
| GET | `/api/sessions` | List Sessions | sessions |
| POST | `/api/sessions` | Create Session | sessions |
| PATCH | `/api/sessions/{session_id}` | Patch Session | sessions |
| DELETE | `/api/sessions/{session_id}` | Delete Session | sessions |
| POST | `/api/sessions/{session_id}/attachments` | Attach | attachments |
| GET | `/api/sessions/{session_id}/attachments/{document_id}` | Attachment Status | attachments |
| GET | `/api/sessions/{session_id}/attachments/{document_id}/preview` | Attachment Preview | attachments |
| POST | `/api/sessions/{session_id}/attachments/{document_id}/retype` | Retype | attachments |
| GET | `/api/sessions/{session_id}/inbox` | Inbox | sessions |
| GET | `/api/sessions/{session_id}/messages` | Messages | sessions |
| POST | `/api/sessions/{session_id}/messages/{message_id}/feedback` | Answer Feedback | sessions |
| POST | `/api/sessions/{session_id}/save-proposals/{proposal_id}` | Decide Save Proposal | sessions |
| GET | `/api/sessions/{session_id}/work-record` | Get Work Record | sessions |
| PATCH | `/api/sessions/{session_id}/work-record` | Edit Work Record | sessions |
| POST | `/api/sessions/{session_id}/work-record/submit` | Submit Work Record | sessions |
| GET | `/api/settings/status` | Status |  |
| GET | `/api/sources/documents/{document_id}/original` | Original | imports |
| GET | `/api/sources/documents/{document_id}/pages/{page_no}` | Page Text | imports |
| GET | `/api/sources/documents/{document_id}/pages/{page_no}/image` | Page Image | imports |
| GET | `/api/sr-review/mine` | My Queue | sr-transcript |
| GET | `/api/team/events` | Events | team |
| POST | `/api/team/events` | Create Event | team |
| POST | `/api/team/events/changes/{change_id}/undo` | Undo Schedule Change | team |
| PATCH | `/api/team/events/{event_id}` | Update Event | team |
| DELETE | `/api/team/events/{event_id}` | Delete Event | team |
| GET | `/api/team/events/{event_id}/recommend` | Recommend Engineers | team |
| POST | `/api/team/events/{event_id}/schedule` | Schedule Undated | team |
| GET | `/api/team/members` | Members | team |
| POST | `/api/team/members/bulk` | Add Members | team |
| PATCH | `/api/team/members/{member_id}` | Patch Member | team |
| GET | `/api/team/week` | Team Week | team |
| POST | `/api/v1/agent/runs` | Create Run | sessions |
| GET | `/api/v1/agent/runs/{run_id}` | Get Run | sessions |
| POST | `/api/v1/agent/runs/{run_id}/cancel` | Cancel Run | sessions |
| GET | `/api/v1/agent/runs/{run_id}/events` | Run Events | sessions |
| GET | `/api/web-search/log` | Web Log | sessions |
