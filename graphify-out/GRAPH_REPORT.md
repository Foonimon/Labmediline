# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 271 files · ~267,690 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2941 nodes · 10911 edges · 114 communities (95 shown, 19 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 845 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `4d19885b`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Customer
- schedule_chat.py
- models.py
- runtime.py
- harness/personal.py
- tools.py
- app/practice.py
- versions.py
- allowed_customer_ids
- Device
- RecordCandidate
- audit_service_reports.py
- api/practice.py
- ui.tsx
- schedule_optimize.py
- schedule_optimize.py
- api/candidates.py
- seed.py
- schedule_runtime.py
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
- test_f09_postgres_gate.py
- sqlalchemy
- Import OCR Worker
- schedule_mutations.py
- useToast
- versions.py
- security.py
- orchestrator.py
- ChatSession
- claims.py
- ModelRequest
- app/integration.py
- UUID
- json
- Tests Package Init
- err
- config.py
- work_tools.py
- clean_master.py
- test_schedule_contract_isolated.py
- package.json
- referenced_customer_ids
- cbr_tools.py
- test_direct_agent.py
- worker.py
- direct_agent.py
- TeamEvent
- err
- compilerOptions
- datetime
- gemini_grounding.py
- test_grounding_distance.py
- audit
- app/cbr.py
- websearch.py
- run_e2e.cjs
- parse_uuid
- get_settings
- seed.py
- api/direct_records.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- get_provider
- deploy
- _test_ai_setup
- test_grounding_distance.py
- conftest.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- api
- web
- db
- a29-browser.cjs
- useMe
- qa_gemini_planner_live.py
- test_release_gate.py
- worker
- deploy
- harness/practical.py
- httpx
- services
- environment
- RoutesMatrixProvider
- environment
- tunnel
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 276 edges
2. `get_settings()` - 136 edges
3. `Customer` - 124 edges
4. `err()` - 115 edges
5. `audit()` - 110 edges
6. `Device` - 108 edges
7. `allowed_customer_ids()` - 104 edges
8. `RecordCandidate` - 91 edges
9. `Base` - 87 edges
10. `get()` - 82 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `cal()` --uses--> `CalEvent`  [INFERRED]
  backend/app/api/records.py → backend/app/models.py
- `customer_detail()` --uses--> `CalEvent`  [INFERRED]
  backend/app/api/records.py → backend/app/models.py
- `report_detail()` --uses--> `CalEvent`  [INFERRED]
  backend/app/api/records.py → backend/app/models.py

## Import Cycles
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/candidates.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 3-file cycle: `backend/app/harness/direct_agent.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/cbr_tools.py -> backend/app/cbr.py`
- 5-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/harness/orchestrator.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`

## Communities (114 total, 19 thin omitted)

### Community 0 - "Customer"
Cohesion: 0.08
Nodes (28): Customer, EquipmentModel, MemoryVersion, RecordRegistration, create_sheet(), submit(), test_explicit_upload_auto_register_valid_only(), test_invalid_source_and_scope() (+20 more)

### Community 1 - "schedule_chat.py"
Cohesion: 0.18
Nodes (11): handle(), last_assistant(), previous_refs(), proposal_result(), ScheduleQueryIn, assignees(), invalid_explicit_time(), parse_date() (+3 more)

### Community 2 - "models.py"
Cohesion: 0.09
Nodes (15): Base, _memory(), deliver(), sweep(), Consultation, created(), CustomerNameHistory, fk() (+7 more)

### Community 3 - "runtime.py"
Cohesion: 0.09
Nodes (24): new_trace(), remember_cases(), new_task(), put_task(), resume_choice(), _assistant(), cancel(), _cancelled() (+16 more)

### Community 4 - "harness/personal.py"
Cohesion: 0.11
Nodes (26): overview(), _last_checked(), trusted(), build(), _task(), approval_refs(), build(), enqueue_due() (+18 more)

### Community 5 - "tools.py"
Cohesion: 0.11
Nodes (36): get_recommendation(), _active_org_devices(), CalHistoryIn, category_matches(), ConsultationsIn, CustomerProfileIn, _device_checked(), fuzzy_customers() (+28 more)

### Community 6 - "app/practice.py"
Cohesion: 0.19
Nodes (6): aggregate(), scope_filter(), UserPracticeRole, can_review(), note_label(), team_lead_role()

### Community 7 - "versions.py"
Cohesion: 0.10
Nodes (23): _case_findings(), _replay(), ReplayUnavailable, run_gate(), test_activation_accepts_matching_gate_and_rejects_stale_dataset(), test_agent_security_code_is_not_replayed_from_record(), test_blocked_historical_response_without_exact_raw_is_not_reproducible(), test_both_exceptions_are_not_pass() (+15 more)

### Community 8 - "allowed_customer_ids"
Cohesion: 0.14
Nodes (35): get_request(), get_settings(), knowledge(), retry_request(), Paging, parse_uuid(), row(), list_documents() (+27 more)

### Community 9 - "Device"
Cohesion: 0.08
Nodes (33): build_draft(), _sentences(), detect_models(), _has(), keywords(), model_keys(), plan(), _switch_customer() (+25 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.14
Nodes (30): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+22 more)

### Community 11 - "audit_service_reports.py"
Cohesion: 0.31
Nodes (4): audit_org(), main(), _n(), test_audit_read_only_counts_only()

### Community 12 - "api/practice.py"
Cohesion: 0.15
Nodes (17): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+9 more)

### Community 13 - "ui.tsx"
Cohesion: 0.18
Nodes (20): Account(), save(), DirectRecords(), ROW_COLS, TYPES, DirectSourcePanel(), MC_STATUS, Box (+12 more)

### Community 14 - "schedule_optimize.py"
Cohesion: 0.22
Nodes (19): all_owned_events(), applicable(), check_visit(), eligible_swap(), forbidden(), issues(), linked_task(), move_guard() (+11 more)

### Community 15 - "schedule_optimize.py"
Cohesion: 0.23
Nodes (14): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+6 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.14
Nodes (26): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+18 more)

### Community 17 - "seed.py"
Cohesion: 0.12
Nodes (18): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+10 more)

### Community 18 - "schedule_runtime.py"
Cohesion: 0.10
Nodes (37): change_history_visible(), confirm_pending(), create_candidate(), EventIn, existing_candidate(), get_members(), history_visible(), normalized_department() (+29 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.12
Nodes (40): Analytics(), pct(), AttachmentCard(), Bubble(), EV_LABEL, Msg, ScheduleUndo(), TABS (+32 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (25): execute(), checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue(), _enqueue_sweep() (+17 more)

### Community 21 - "User"
Cohesion: 0.14
Nodes (31): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record(), get_run() (+23 more)

### Community 22 - "extract.py"
Cohesion: 0.16
Nodes (15): flag(), _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row() (+7 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.06
Nodes (45): correct(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage() (+37 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.14
Nodes (22): err(), jsonable(), approve(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview (+14 more)

### Community 26 - "api/practical.py"
Cohesion: 0.25
Nodes (13): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+5 more)

### Community 27 - "context.py"
Cohesion: 0.14
Nodes (26): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+18 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.29
Nodes (15): claim_and_process(), clear_faults(), drain(), inject_fault(), _ai(), _assistant_count(), _db(), _expire() (+7 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "test_f09_postgres_gate.py"
Cohesion: 0.44
Nodes (9): activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass(), test_pg_real_replay_savepoint_activation_and_rollback() (+1 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (30): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+22 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.12
Nodes (17): resolve_equipment_model(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated(), test_dictionary_versioning() (+9 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.13
Nodes (25): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, _authorization(), Change (+17 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (33): Monitor(), act(), pct(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send() (+25 more)

### Community 35 - "versions.py"
Cohesion: 0.11
Nodes (28): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+20 more)

### Community 36 - "security.py"
Cohesion: 0.06
Nodes (35): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+27 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (21): AggregateIn, execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context(), PublishIn (+13 more)

### Community 38 - "ChatSession"
Cohesion: 0.11
Nodes (15): AnthropicStructuredExtractor, extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since(), _open_record() (+7 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "ModelRequest"
Cohesion: 0.08
Nodes (19): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+11 more)

### Community 41 - "app/integration.py"
Cohesion: 0.07
Nodes (48): field_names(), fail(), register(), dt(), number(), register_uploaded_document(), scoped(), source_allowed() (+40 more)

### Community 42 - "UUID"
Cohesion: 0.07
Nodes (54): execute(), call(), install(), run(), text(), tool_status(), _cid(), _new_activity() (+46 more)

### Community 43 - "json"
Cohesion: 0.14
Nodes (19): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode() (+11 more)

### Community 44 - "Tests Package Init"
Cohesion: 0.07
Nodes (30): device_source_check_csv(), check(), expected_map(), model_class(), Agent, CustomerAlias, SalesLine, normalize_name() (+22 more)

### Community 45 - "err"
Cohesion: 0.16
Nodes (18): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+10 more)

### Community 46 - "config.py"
Cohesion: 0.10
Nodes (16): change_password(), create_user(), _dict(), list_users(), PasswordIn, patch_user(), reset_password(), _temp_password() (+8 more)

### Community 47 - "work_tools.py"
Cohesion: 0.08
Nodes (26): ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, _code(), draft_master_change(), DraftMasterChangeIn, get_activity_kpi(), link_record_material() (+18 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.16
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 52 - "cbr_tools.py"
Cohesion: 0.13
Nodes (15): case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities(), search_failure_cases(), ServiceReportGetIn (+7 more)

### Community 56 - "test_direct_agent.py"
Cohesion: 0.08
Nodes (35): run_chat(), _anthropic_sse(), _call(), claude_on(), gemini_on(), _gemini_script(), handler(), _last_assistant() (+27 more)

### Community 57 - "worker.py"
Cohesion: 0.06
Nodes (34): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+26 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.10
Nodes (20): AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec(), _gemini() (+12 more)

### Community 60 - "TeamEvent"
Cohesion: 0.38
Nodes (7): apply(), move(), run_for(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

### Community 61 - "err"
Cohesion: 0.13
Nodes (28): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+20 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "datetime"
Cohesion: 0.10
Nodes (40): today(), AuditLog, PersonalBriefing, UserCustomerScope, apply(), current(), fixture(), preview() (+32 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.18
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.16
Nodes (9): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate(), rank() (+1 more)

### Community 66 - "audit"
Cohesion: 0.09
Nodes (30): attach(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches() (+22 more)

### Community 67 - "app/cbr.py"
Cohesion: 0.07
Nodes (48): add_synonym(), CaseFix, failures(), fix_case(), symptoms(), SynIn, aggregate(), _apply_revisions() (+40 more)

### Community 68 - "websearch.py"
Cohesion: 0.17
Nodes (9): build_query(), conflicts_with_internal(), injection_flags(), run_web_search(), sanitize(), tier_of(), WebSearchOutcome, WebSearchRequest (+1 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "parse_uuid"
Cohesion: 0.20
Nodes (12): attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn, session_attachments_evidence() (+4 more)

### Community 72 - "get_settings"
Cohesion: 0.10
Nodes (23): _ai_models(), get_settings(), payload_budgets(), enabled(), option(), user_allowed(), default_provider(), provider_for_user() (+15 more)

### Community 74 - "seed.py"
Cohesion: 0.33
Nodes (9): main(), approve_verified(), base(), copy_to_data_import(), folder_register(), log(), main(), reset() (+1 more)

### Community 75 - "api/direct_records.py"
Cohesion: 0.31
Nodes (5): eligible(), records(), register(), RegisterIn, serialize()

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

### Community 82 - "get_provider"
Cohesion: 0.16
Nodes (6): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider, test_live_disabled_even_with_settings()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 86 - "test_grounding_distance.py"
Cohesion: 0.31
Nodes (6): locs(), response(), test_grounding_exact_wire(), handler(), test_grounding_reject(), test_route_matrix_indices_and_missing()

### Community 88 - "conftest.py"
Cohesion: 0.12
Nodes (10): detect(), main(), admin(), client_for(), staff_a(), staff_b(), test_detect_target_between_schedule_and_verb(), test_session_delete_hides_everywhere_but_preserves_source() (+2 more)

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

### Community 98 - "qa_gemini_planner_live.py"
Cohesion: 0.14
Nodes (13): AgentMemory, ContextCheckpoint, ContextHandoff, ContextUsage, RunEvent, ensure(), isolation(), load_proof() (+5 more)

### Community 100 - "test_release_gate.py"
Cohesion: 0.11
Nodes (9): required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping(), test_required_retrieval_answer_set_zero_missing() (+1 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "harness/practical.py"
Cohesion: 0.20
Nodes (15): get_event(), add_link(), base(), create(), event_dict(), event_visible(), link_allowed(), links() (+7 more)

### Community 108 - "httpx"
Cohesion: 0.15
Nodes (6): main(), start(), client(), main(), one_chat(), pct()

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

- **Why does `User` connect `User` to `Customer`, `schedule_chat.py`, `models.py`, `runtime.py`, `harness/personal.py`, `tools.py`, `app/practice.py`, `allowed_customer_ids`, `api/practice.py`, `schedule_optimize.py`, `api/candidates.py`, `schedule_runtime.py`, `jobs.py`, `schedule_opt.py`, `api/practical.py`, `context.py`, `test_f09_postgres_gate.py`, `Import OCR Worker`, `schedule_mutations.py`, `versions.py`, `security.py`, `orchestrator.py`, `claims.py`, `app/integration.py`, `UUID`, `Tests Package Init`, `err`, `config.py`, `test_direct_agent.py`, `TeamEvent`, `err`, `datetime`, `audit`, `app/cbr.py`, `parse_uuid`, `get_settings`, `seed.py`, `api/direct_records.py`, `test_grounding_distance.py`, `qa_gemini_planner_live.py`, `test_release_gate.py`, `harness/practical.py`?**
  _High betweenness centrality (0.102) - this node is a cross-community bridge._
- **Are the 120 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 120 INFERRED edges - model-reasoned connections that need verification._
- **Should `Customer` be split into smaller, more focused modules?**
  _Cohesion score 0.08020050125313283 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `Customer`, `models.py`, `runtime.py`, `harness/personal.py`, `tools.py`, `schedule_optimize.py`, `seed.py`, `schedule_runtime.py`, `jobs.py`, `context.py`, `End-to-End Browser Tests`, `Import OCR Worker`, `versions.py`, `security.py`, `ModelRequest`, `UUID`, `Tests Package Init`, `config.py`, `test_direct_agent.py`, `worker.py`, `direct_agent.py`, `TeamEvent`, `datetime`, `gemini_grounding.py`, `audit`, `websearch.py`, `seed.py`, `json`, `get_provider`, `_test_ai_setup`, `test_grounding_distance.py`, `conftest.py`, `qa_gemini_planner_live.py`?**
  _High betweenness centrality (0.049) - this node is a cross-community bridge._
- **Are the 59 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 59 INFERRED edges - model-reasoned connections that need verification._
- **Should `models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0944741532976827 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `Customer` to `models.py`, `runtime.py`, `harness/personal.py`, `tools.py`, `allowed_customer_ids`, `Device`, `RecordCandidate`, `api/practice.py`, `schedule_optimize.py`, `schedule_optimize.py`, `api/candidates.py`, `schedule_runtime.py`, `schedule_opt.py`, `context.py`, `Import OCR Worker`, `schedule_mutations.py`, `security.py`, `ChatSession`, `app/integration.py`, `UUID`, `Tests Package Init`, `err`, `config.py`, `work_tools.py`, `cbr_tools.py`, `test_direct_agent.py`, `TeamEvent`, `err`, `datetime`, `audit`, `app/cbr.py`, `websearch.py`, `get_settings`, `seed.py`, `api/direct_records.py`, `qa_gemini_planner_live.py`, `harness/practical.py`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._