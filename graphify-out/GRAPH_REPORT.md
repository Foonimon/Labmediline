# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 270 files · ~267,857 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2942 nodes · 10837 edges · 115 communities (96 shown, 19 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 776 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `77ec5068`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- models.py
- schedule_runtime.py
- schedule_optimize.py
- runtime.py
- allowed_customer_ids
- tools.py
- test_f06_wire_payload.py
- versions.py
- err
- Device
- RecordCandidate
- visit_prep.py
- api/practice.py
- ui.tsx
- parse_uuid
- schedule_batch.py
- api/candidates.py
- seed.py
- UUID
- chat/page.tsx
- jobs.py
- User
- extract.py
- Shell.tsx
- errMsg
- schedule_opt.py
- api/practical.py
- context.py
- End-to-End Browser Tests
- dashboard/page.tsx
- record_findings
- sqlalchemy
- Import OCR Worker
- schedule_mutations.py
- useToast
- row
- security.py
- orchestrator.py
- ChatSession
- claims.py
- api/personal.py
- app/integration.py
- UUID
- json
- Tests Package Init
- err
- audit
- work_tools.py
- clean_master.py
- test_schedule_contract_isolated.py
- package.json
- get_provider
- cbr_tools.py
- Org
- GeminiGrounding
- FailureCase
- test_direct_agent.py
- ocr.py
- direct_agent.py
- UUID
- TeamEvent
- err
- compilerOptions
- test_practical_personal.py
- gemini_grounding.py
- test_grounding_distance.py
- aggregate
- app/cbr.py
- websearch.py
- run_e2e.cjs
- parse_uuid
- get_settings
- app/direct_records.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- deploy
- datetime
- _test_ai_setup
- RoutesMatrixProvider
- storage.py
- conftest.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- api
- web
- db
- a29-browser.cjs
- useMe
- worker
- deploy
- audit_service_reports.py
- services
- environment
- environment
- tunnel
- httpx
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 274 edges
2. `get_settings()` - 134 edges
3. `Customer` - 115 edges
4. `err()` - 115 edges
5. `audit()` - 110 edges
6. `allowed_customer_ids()` - 106 edges
7. `Device` - 100 edges
8. `RecordCandidate` - 88 edges
9. `Base` - 87 edges
10. `get()` - 82 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `fault()` --indirect_call--> `calls()`  [INFERRED]
  backend/tests/test_a27_batch.py → backend/app/providers/gemini_native.py
- `register()` --uses--> `CandidateError`  [INFERRED]
  backend/app/api/direct_records.py → backend/app/candidates.py

## Import Cycles
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/candidates.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 3-file cycle: `backend/app/harness/direct_agent.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/cbr_tools.py -> backend/app/cbr.py`
- 5-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/harness/orchestrator.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`

## Communities (115 total, 19 thin omitted)

### Community 0 - "models.py"
Cohesion: 0.07
Nodes (23): Agent, created(), EquipmentModel, fk(), Org, pk(), UserCustomerScope, _uuid() (+15 more)

### Community 1 - "schedule_runtime.py"
Cohesion: 0.09
Nodes (30): confirm_pending(), get_members(), normalized_department(), roster(), confirm(), receipt_message(), calendar_lock(), confirm() (+22 more)

### Community 2 - "schedule_optimize.py"
Cohesion: 0.22
Nodes (17): get_recommendation(), applicable(), check_visit(), eligible_swap(), forbidden(), linked_task(), move_guard(), occupied_parts() (+9 more)

### Community 3 - "runtime.py"
Cohesion: 0.11
Nodes (23): new_trace(), remember_cases(), new_task(), put_task(), _assistant(), cancel(), _cancelled(), _direct_agent() (+15 more)

### Community 4 - "allowed_customer_ids"
Cohesion: 0.12
Nodes (25): overview(), build(), _task(), approval_refs(), build(), visible_briefing(), current_refs(), add_link() (+17 more)

### Community 5 - "tools.py"
Cohesion: 0.07
Nodes (46): detect_models(), _active_org_devices(), CalHistoryIn, category_matches(), ConsultationsIn, CustomerProfileIn, _device_checked(), execute() (+38 more)

### Community 6 - "test_f06_wire_payload.py"
Cohesion: 0.08
Nodes (20): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+12 more)

### Community 7 - "versions.py"
Cohesion: 0.05
Nodes (59): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+51 more)

### Community 8 - "err"
Cohesion: 0.10
Nodes (33): attach(), err(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role() (+25 more)

### Community 9 - "Device"
Cohesion: 0.11
Nodes (24): build_draft(), _sentences(), _has(), keywords(), model_keys(), plan(), _switch_customer(), wants_draft() (+16 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.13
Nodes (35): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+27 more)

### Community 11 - "visit_prep.py"
Cohesion: 0.29
Nodes (4): prepare(), prepare_visit_tool(), PrepareVisitIn, _terminal()

### Community 12 - "api/practice.py"
Cohesion: 0.13
Nodes (20): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+12 more)

### Community 13 - "ui.tsx"
Cohesion: 0.18
Nodes (20): Account(), save(), DirectRecords(), ROW_COLS, TYPES, DirectSourcePanel(), MC_STATUS, Box (+12 more)

### Community 14 - "parse_uuid"
Cohesion: 0.11
Nodes (31): Paging, parse_uuid(), list_documents(), file_rows(), add_note(), cal(), _check_customer(), customer_detail() (+23 more)

### Community 15 - "schedule_batch.py"
Cohesion: 0.21
Nodes (17): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+9 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.12
Nodes (28): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+20 more)

### Community 17 - "seed.py"
Cohesion: 0.09
Nodes (28): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+20 more)

### Community 18 - "UUID"
Cohesion: 0.13
Nodes (20): change_history_visible(), create_candidate(), EventIn, existing_candidate(), get_event(), history_visible(), plan_rows(), proposal_message() (+12 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.12
Nodes (40): Analytics(), pct(), AttachmentCard(), Bubble(), EV_LABEL, Msg, ScheduleUndo(), TABS (+32 more)

### Community 20 - "jobs.py"
Cohesion: 0.08
Nodes (27): enqueue_due(), execute(), slot(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue() (+19 more)

### Community 21 - "User"
Cohesion: 0.14
Nodes (30): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record(), get_run() (+22 more)

### Community 22 - "extract.py"
Cohesion: 0.20
Nodes (12): _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row(), parse_date() (+4 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.06
Nodes (45): correct(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage() (+37 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.11
Nodes (25): auth_config(), tools(), jsonable(), approve(), batch_apply(), batch_preview(), BatchApply, BatchMove (+17 more)

### Community 26 - "api/practical.py"
Cohesion: 0.27
Nodes (12): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+4 more)

### Community 27 - "context.py"
Cohesion: 0.11
Nodes (26): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+18 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.25
Nodes (17): claim_and_process(), clear_faults(), drain(), inject_fault(), run_chat(), _ai(), _assistant_count(), _db() (+9 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "record_findings"
Cohesion: 0.15
Nodes (12): flag(), record_findings(), cust_findings(), dev_findings(), in_batch_dup(), serial_corruption(), _today(), _dnorm() (+4 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (30): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+22 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.12
Nodes (18): classify_outcome(), resolve_equipment_model(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated() (+10 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.13
Nodes (27): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, _authorization(), Change (+19 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (33): Monitor(), act(), pct(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send() (+25 more)

### Community 35 - "row"
Cohesion: 0.28
Nodes (11): add_synonym(), CaseFix, get_request(), get_settings(), knowledge(), propose_settings(), retry_request(), SettingIn (+3 more)

### Community 36 - "security.py"
Cohesion: 0.09
Nodes (21): _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent(), session() (+13 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (22): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context() (+14 more)

### Community 38 - "ChatSession"
Cohesion: 0.11
Nodes (19): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+11 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (54): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+46 more)

### Community 40 - "api/personal.py"
Cohesion: 0.22
Nodes (11): acknowledge_schedule_notification(), agent_for(), briefings(), patch_settings(), personal_chat(), setting_dict(), SettingsPatch, ensure_setting() (+3 more)

### Community 41 - "app/integration.py"
Cohesion: 0.07
Nodes (42): field_names(), required_fields(), _label_re(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel() (+34 more)

### Community 42 - "UUID"
Cohesion: 0.08
Nodes (48): call(), install(), run(), text(), tool_status(), _cid(), _new_activity(), test_activity_draft_from_chat_confirm_by_performer_only() (+40 more)

### Community 43 - "json"
Cohesion: 0.14
Nodes (18): tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode(), evidence_json() (+10 more)

### Community 44 - "Tests Package Init"
Cohesion: 0.07
Nodes (29): check(), expected_map(), model_class(), CustomerAlias, SalesLine, normalize_name(), display_aliases(), _drain() (+21 more)

### Community 45 - "err"
Cohesion: 0.15
Nodes (20): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+12 more)

### Community 46 - "audit"
Cohesion: 0.12
Nodes (17): load(), _read(), reject_pending(), RejectIn, status(), change_password(), create_user(), _dict() (+9 more)

### Community 47 - "work_tools.py"
Cohesion: 0.09
Nodes (25): Base, _out(), ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, DraftMasterChangeIn, get_activity_kpi(), link_record_material() (+17 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.16
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "get_provider"
Cohesion: 0.16
Nodes (6): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider, test_live_disabled_even_with_settings()

### Community 52 - "cbr_tools.py"
Cohesion: 0.13
Nodes (15): parts_of(), _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities() (+7 more)

### Community 53 - "Org"
Cohesion: 0.22
Nodes (10): classify_symptom(), ensure_dictionary(), symptom_dict(), SymptomCode, SymptomCodeHistory, bindings(), constraints(), main() (+2 more)

### Community 54 - "GeminiGrounding"
Cohesion: 0.24
Nodes (6): GeminiWebSearchProvider, GeminiGrounding, response(), test_grounding_exact_wire(), handler(), test_grounding_reject()

### Community 55 - "FailureCase"
Cohesion: 0.19
Nodes (14): failures(), aggregate(), _case_query(), case_rows(), dictionary_version(), excluded_counts(), rank_actions(), settings() (+6 more)

### Community 56 - "test_direct_agent.py"
Cohesion: 0.07
Nodes (33): _anthropic_sse(), _call(), claude_on(), gemini_on(), _gemini_script(), handler(), _last_assistant(), _last_tool() (+25 more)

### Community 57 - "ocr.py"
Cohesion: 0.16
Nodes (15): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+7 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.09
Nodes (22): gen(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+14 more)

### Community 59 - "UUID"
Cohesion: 0.09
Nodes (23): lookup(), resume_choice(), Customer, Device, equipment_site_names(), client(), main(), one_chat() (+15 more)

### Community 60 - "TeamEvent"
Cohesion: 0.43
Nodes (7): apply(), move(), run_for(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

### Community 61 - "err"
Cohesion: 0.10
Nodes (37): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+29 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_practical_personal.py"
Cohesion: 0.11
Nodes (38): today(), AuditLog, PersonalBriefing, WorkJob, apply(), current(), fixture(), preview() (+30 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.27
Nodes (5): exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.17
Nodes (7): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate()

### Community 67 - "app/cbr.py"
Cohesion: 0.13
Nodes (18): fix_case(), _apply_revisions(), error_code_of(), extract_guidelines(), guidelines_for(), is_routine(), _last_checked(), rebuild_all() (+10 more)

### Community 68 - "websearch.py"
Cohesion: 0.22
Nodes (7): build_query(), conflicts_with_internal(), injection_flags(), run_web_search(), sanitize(), tier_of(), WebSearchOutcome

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "parse_uuid"
Cohesion: 0.18
Nodes (12): attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn, session_attachments_evidence() (+4 more)

### Community 72 - "get_settings"
Cohesion: 0.13
Nodes (21): _ai_models(), get_settings(), Settings, payload_budgets(), enabled(), option(), user_allowed(), default_provider() (+13 more)

### Community 75 - "app/direct_records.py"
Cohesion: 0.13
Nodes (20): register(), RegisterIn, fail(), register(), dt(), number(), register_uploaded_document(), scoped() (+12 more)

### Community 77 - "a25-browser-initial.cjs"
Cohesion: 0.15
Nodes (7): assert, bad, blocked, { chromium }, errors, fs, results

### Community 78 - "a25-browser-resume.cjs"
Cohesion: 0.15
Nodes (7): assert, bad, blocked, { chromium }, errors, fs, results

### Community 79 - "a28-browser.cjs"
Cohesion: 0.15
Nodes (7): assert, bad, blocked, {chromium}, errors, fs, results

### Community 80 - "ref_playwright"
Cohesion: 0.15
Nodes (6): { chromium }, { chromium }, { chromium }, { chromium }, { chromium }, { chromium }

### Community 81 - "json"
Cohesion: 0.47
Nodes (5): backup(), _compose(), _counts(), _sha(), verify()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "datetime"
Cohesion: 0.14
Nodes (8): claim(), run(), JobLog, create_sheet(), submit(), test_explicit_upload_auto_register_valid_only(), test_invalid_source_and_scope(), test_qc_cal_direct_and_review_queue()

### Community 86 - "RoutesMatrixProvider"
Cohesion: 0.20
Nodes (5): RoutesMatrixProvider, locs(), rank(), test_all_candidates_before_sort(), test_route_matrix_indices_and_missing()

### Community 87 - "storage.py"
Cohesion: 0.12
Nodes (10): backend(), derived_dir(), LocalStorage, original_path(), originals_key(), save_original(), sha256_bytes(), StorageBackend (+2 more)

### Community 88 - "conftest.py"
Cohesion: 0.19
Nodes (5): admin(), client_for(), staff_a(), staff_b(), test_verify_flag_without_value_change()

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 93 - "api"
Cohesion: 0.20
Nodes (10): build, command, depends_on, env_file, ports, restart, volumes, condition (+2 more)

### Community 94 - "web"
Cohesion: 0.20
Nodes (10): API_INTERNAL_URL, args, context, API_INTERNAL_URL, web, build, depends_on, environment (+2 more)

### Community 95 - "db"
Cohesion: 0.20
Nodes (10): healthcheck, image, ports, restart, volumes, interval, retries, test (+2 more)

### Community 96 - "a29-browser.cjs"
Cohesion: 0.22
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 97 - "useMe"
Cohesion: 0.11
Nodes (26): Activities(), iso(), Kpi(), TYPE, Changes(), Reports(), ActivityCard(), hm() (+18 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 108 - "audit_service_reports.py"
Cohesion: 0.16
Nodes (7): audit_org(), main(), _n(), main(), test_audit_read_only_counts_only(), is_server_ready(), main()

### Community 109 - "services"
Cohesion: 0.33
Nodes (5): name, services, volumes, originals, pgdata

### Community 110 - "environment"
Cohesion: 0.40
Nodes (6): environment, DATA_IMPORT_DIR, DATABASE_URL, FIXTURES_DIR, STORAGE_DIR, environment

### Community 115 - "environment"
Cohesion: 0.40
Nodes (5): environment, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ

### Community 116 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

## Knowledge Gaps
- **19 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `models.py`, `schedule_runtime.py`, `runtime.py`, `allowed_customer_ids`, `tools.py`, `versions.py`, `err`, `api/practice.py`, `parse_uuid`, `schedule_batch.py`, `api/candidates.py`, `seed.py`, `UUID`, `jobs.py`, `schedule_opt.py`, `api/practical.py`, `context.py`, `Import OCR Worker`, `schedule_mutations.py`, `row`, `security.py`, `orchestrator.py`, `claims.py`, `api/personal.py`, `app/integration.py`, `UUID`, `Tests Package Init`, `err`, `audit`, `work_tools.py`, `Org`, `FailureCase`, `test_direct_agent.py`, `UUID`, `err`, `test_practical_personal.py`, `app/cbr.py`, `parse_uuid`, `get_settings`, `app/direct_records.py`, `datetime`, `conftest.py`?**
  _High betweenness centrality (0.098) - this node is a cross-community bridge._
- **Are the 105 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 105 INFERRED edges - model-reasoned connections that need verification._
- **Should `models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06680080482897384 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `models.py`, `runtime.py`, `allowed_customer_ids`, `tools.py`, `test_f06_wire_payload.py`, `versions.py`, `err`, `schedule_batch.py`, `seed.py`, `jobs.py`, `schedule_opt.py`, `context.py`, `End-to-End Browser Tests`, `Import OCR Worker`, `security.py`, `api/personal.py`, `app/integration.py`, `UUID`, `json`, `Tests Package Init`, `err`, `audit`, `get_provider`, `GeminiGrounding`, `test_direct_agent.py`, `ocr.py`, `direct_agent.py`, `UUID`, `TeamEvent`, `test_practical_personal.py`, `websearch.py`, `json`, `datetime`, `_test_ai_setup`, `storage.py`, `audit_service_reports.py`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._
- **Are the 52 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 52 INFERRED edges - model-reasoned connections that need verification._
- **Should `schedule_runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09408033826638477 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `UUID` to `models.py`, `schedule_runtime.py`, `schedule_optimize.py`, `allowed_customer_ids`, `tools.py`, `err`, `Device`, `RecordCandidate`, `visit_prep.py`, `api/practice.py`, `parse_uuid`, `schedule_batch.py`, `api/candidates.py`, `seed.py`, `UUID`, `schedule_opt.py`, `context.py`, `Import OCR Worker`, `schedule_mutations.py`, `security.py`, `ChatSession`, `app/integration.py`, `UUID`, `Tests Package Init`, `err`, `work_tools.py`, `cbr_tools.py`, `Org`, `FailureCase`, `test_direct_agent.py`, `err`, `test_practical_personal.py`, `app/cbr.py`, `websearch.py`, `get_settings`, `app/direct_records.py`, `datetime`?**
  _High betweenness centrality (0.027) - this node is a cross-community bridge._