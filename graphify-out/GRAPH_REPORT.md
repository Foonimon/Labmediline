# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 270 files · ~265,150 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2924 nodes · 10848 edges · 116 communities (95 shown, 21 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 866 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `7a1b7d11`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_a33_work_tools.py
- app/integration.py
- models.py
- runtime.py
- app/cbr.py
- tools.py
- audit
- versions.py
- allowed_customer_ids
- identify.py
- RecordCandidate
- api/master_changes.py
- parse_uuid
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
- db.py
- context.py
- End-to-End Browser Tests
- dashboard/page.tsx
- versions.py
- sqlalchemy
- Import OCR Worker
- schedule_mutations.py
- useToast
- test_wp01_scope_history.py
- get
- orchestrator.py
- allowed_customer_ids
- claims.py
- ModelRequest
- Document
- test_0018_practice.py
- gemini_native.py
- Tests Package Init
- err
- create_user
- work_tools.py
- clean_master.py
- test_schedule_contract_isolated.py
- package.json
- live.py
- cbr_tools.py
- get_settings
- pathlib
- conftest.py
- test_direct_agent.py
- ocr.py
- json
- test_ai.py
- fingerprint
- compilerOptions
- db.py
- websearch.py
- test_grounding_distance.py
- parse_uuid
- jsonable
- run_e2e.cjs
- parse_uuid
- available_for
- json
- agent_for
- test_f06_wire_payload.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- events
- deploy
- test_c03_cbr_tool.py
- test_c06_audit.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- Device
- api
- web
- db
- a29-browser.cjs
- useMe
- UUID
- worker
- deploy
- agent_calendar.py
- services
- environment
- environment
- tunnel
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 277 edges
2. `get_settings()` - 137 edges
3. `Customer` - 123 edges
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
- `fault()` --indirect_call--> `calls()`  [INFERRED]
  backend/tests/test_a27_batch.py → backend/app/providers/gemini_native.py
- `excluded_counts()` --uses--> `ExtractedField`  [INFERRED]
  backend/app/cbr.py → backend/app/models.py
- `_fields_dict()` --uses--> `ExtractedField`  [INFERRED]
  backend/app/integration.py → backend/app/models.py

## Import Cycles
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 3-file cycle: `backend/app/candidates.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 3-file cycle: `backend/app/harness/direct_agent.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/cbr_tools.py -> backend/app/cbr.py`
- 5-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/harness/orchestrator.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`

## Communities (116 total, 21 thin omitted)

### Community 0 - "test_a33_work_tools.py"
Cohesion: 0.46
Nodes (11): tool_status(), block(), _done(), _drafts(), _email(), install(), run(), test_forbidden_device_and_invalid_field_create_nothing() (+3 more)

### Community 1 - "app/integration.py"
Cohesion: 0.09
Nodes (29): build_draft(), _sentences(), detect_models(), model_keys(), _tokens(), _label_re(), norm_key(), _attrs() (+21 more)

### Community 2 - "models.py"
Cohesion: 0.05
Nodes (23): Base, ensure_setting(), setting(), CaseRevision, created(), fk(), JobLog, PersonalAgentSetting (+15 more)

### Community 3 - "runtime.py"
Cohesion: 0.06
Nodes (45): _job(), list_jobs(), overview(), requeue(), new_trace(), remember_cases(), new_task(), put_task() (+37 more)

### Community 4 - "app/cbr.py"
Cohesion: 0.07
Nodes (46): failures(), aggregate(), _apply_revisions(), _case_query(), case_rows(), classify_outcome(), classify_symptom(), dictionary_version() (+38 more)

### Community 5 - "tools.py"
Cohesion: 0.09
Nodes (38): EventIn, get_recommendation(), ProposalIn, RecommendIn, RosterIn, _active_org_devices(), CalHistoryIn, ConsultationsIn (+30 more)

### Community 6 - "audit"
Cohesion: 0.11
Nodes (19): add_synonym(), CaseFix, fix_case(), get_request(), get_settings(), knowledge(), propose_settings(), retry_request() (+11 more)

### Community 7 - "versions.py"
Cohesion: 0.07
Nodes (40): activate(), create_version(), harness_versions(), HarnessIn, _hv(), regression(), rollback(), activate() (+32 more)

### Community 8 - "allowed_customer_ids"
Cohesion: 0.10
Nodes (31): list_candidates(), Paging, eligible(), records(), RegisterIn, add_note(), cal(), _check_customer() (+23 more)

### Community 9 - "identify.py"
Cohesion: 0.14
Nodes (18): _has(), keywords(), plan(), _switch_customer(), wants_draft(), _alias_rows(), choseong(), _cust_dict() (+10 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.15
Nodes (30): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+22 more)

### Community 11 - "api/master_changes.py"
Cohesion: 0.11
Nodes (33): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+25 more)

### Community 12 - "parse_uuid"
Cohesion: 0.10
Nodes (21): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+13 more)

### Community 13 - "ui.tsx"
Cohesion: 0.18
Nodes (20): Account(), save(), DirectRecords(), ROW_COLS, TYPES, DirectSourcePanel(), MC_STATUS, Box (+12 more)

### Community 14 - "schedule_optimize.py"
Cohesion: 0.20
Nodes (21): approve(), draft(), note_for(), applicable(), check_visit(), eligible_swap(), forbidden(), issues() (+13 more)

### Community 15 - "schedule_optimize.py"
Cohesion: 0.19
Nodes (17): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+9 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.21
Nodes (14): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), reject() (+6 more)

### Community 17 - "seed.py"
Cohesion: 0.09
Nodes (27): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+19 more)

### Community 18 - "schedule_runtime.py"
Cohesion: 0.13
Nodes (20): get_members(), normalized_department(), roster(), handle(), last_assistant(), normalized_label(), own_scope(), previous_refs() (+12 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.12
Nodes (40): Analytics(), pct(), AttachmentCard(), Bubble(), EV_LABEL, Msg, ScheduleUndo(), TABS (+32 more)

### Community 20 - "jobs.py"
Cohesion: 0.10
Nodes (23): enqueue_due(), execute(), slot(), checkpoint_data(), claim(), claim_and_process(), complete_in_tx(), _dispatch() (+15 more)

### Community 21 - "User"
Cohesion: 0.14
Nodes (34): row(), del_note(), add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session() (+26 more)

### Community 22 - "extract.py"
Cohesion: 0.14
Nodes (17): flag(), _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row() (+9 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.06
Nodes (45): correct(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage() (+37 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.15
Nodes (18): err(), register(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview, get_planning() (+10 more)

### Community 26 - "db.py"
Cohesion: 0.09
Nodes (24): _client_ip(), login(), LoginIn, logout(), me(), me_dict(), session(), _test_ai() (+16 more)

### Community 27 - "context.py"
Cohesion: 0.06
Nodes (41): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+33 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.35
Nodes (13): clear_faults(), inject_fault(), _ai(), _assistant_count(), _db(), _expire(), _job(), test_crash_after_final_commit_not_reexecuted() (+5 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "versions.py"
Cohesion: 0.16
Nodes (15): FailureItem, HarnessVersion, RegressionCase, RegressionRun, ValidationCase, holds(), activate(), draft() (+7 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.06
Nodes (30): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+22 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.15
Nodes (14): _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated(), test_dictionary_versioning(), test_login_lockout_and_public_config() (+6 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.13
Nodes (25): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, _authorization(), Change (+17 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (33): Monitor(), act(), pct(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send() (+25 more)

### Community 35 - "test_wp01_scope_history.py"
Cohesion: 0.57
Nodes (5): _ask_devices(), _email(), _staff_id(), test_ai_answer_hidden_after_scope_revoked(), test_ai_answer_still_visible_when_other_scope_changes()

### Community 36 - "get"
Cohesion: 0.12
Nodes (20): auth_config(), case_dict(), tools(), meta(), list_checkpoints(), status(), add_review(), case_detail() (+12 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.14
Nodes (20): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context() (+12 more)

### Community 38 - "allowed_customer_ids"
Cohesion: 0.18
Nodes (13): overview(), build(), _task(), approval_refs(), build(), visible_briefing(), current_refs(), own_events() (+5 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (54): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+46 more)

### Community 40 - "ModelRequest"
Cohesion: 0.13
Nodes (9): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), ManualProvider (+1 more)

### Community 41 - "Document"
Cohesion: 0.11
Nodes (28): fail(), register(), dt(), number(), register_uploaded_document(), scoped(), source_allowed(), source_digest() (+20 more)

### Community 42 - "test_0018_practice.py"
Cohesion: 0.16
Nodes (18): call(), install(), run(), text(), _cid(), _new_activity(), test_activity_draft_from_chat_confirm_by_performer_only(), test_activity_kpi_counts_confirmed_only_and_null_time_not_zero() (+10 more)

### Community 43 - "gemini_native.py"
Cohesion: 0.22
Nodes (7): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), corrupt_once()

### Community 44 - "Tests Package Init"
Cohesion: 0.07
Nodes (18): SalesLine, normalize_name(), category(), _date(), import_file(), name_index(), _num(), relink() (+10 more)

### Community 45 - "err"
Cohesion: 0.18
Nodes (17): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, _get(), _m() (+9 more)

### Community 46 - "create_user"
Cohesion: 0.22
Nodes (10): change_password(), create_user(), _dict(), list_users(), PasswordIn, patch_user(), reset_password(), _temp_password() (+2 more)

### Community 47 - "work_tools.py"
Cohesion: 0.09
Nodes (25): ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, _code(), draft_master_change(), DraftMasterChangeIn, get_activity_kpi(), link_record_material() (+17 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.17
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "live.py"
Cohesion: 0.40
Nodes (3): clear(), get_text(), set_text()

### Community 52 - "cbr_tools.py"
Cohesion: 0.11
Nodes (18): parts_of(), _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities() (+10 more)

### Community 53 - "get_settings"
Cohesion: 0.10
Nodes (21): get_settings(), Settings, Agent, Org, UserCustomerScope, hash_password(), issue_token(), main() (+13 more)

### Community 54 - "pathlib"
Cohesion: 0.11
Nodes (15): required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping(), _fields_dict() (+7 more)

### Community 55 - "conftest.py"
Cohesion: 0.27
Nodes (6): admin(), client_for(), staff_a(), staff_b(), test_attachment_in_history_and_ocr_text_readable(), handler()

### Community 56 - "test_direct_agent.py"
Cohesion: 0.09
Nodes (31): run_chat(), _anthropic_sse(), _call(), _gemini_script(), handler(), _last_assistant(), _last_tool(), test_ai_registers_new_device_when_user_asks() (+23 more)

### Community 57 - "ocr.py"
Cohesion: 0.06
Nodes (32): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+24 more)

### Community 58 - "json"
Cohesion: 0.06
Nodes (31): _recent(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+23 more)

### Community 60 - "fingerprint"
Cohesion: 0.17
Nodes (18): confirm_pending(), confirm(), receipt_message(), calendar_lock(), confirm(), direct_request(), fingerprint(), finish() (+10 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "db.py"
Cohesion: 0.09
Nodes (42): today(), AuditLog, CustomerAlias, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit() (+34 more)

### Community 64 - "websearch.py"
Cohesion: 0.06
Nodes (24): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), GeminiWebSearchProvider, get_provider(), injection_flags(), MockSearchProvider, run_web_search() (+16 more)

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.10
Nodes (12): DistanceProvider, Location, LocationProvider, rank_candidates(), RoutesMatrixProvider, straight_line(), StraightLineProvider, locate() (+4 more)

### Community 66 - "parse_uuid"
Cohesion: 0.09
Nodes (34): parse_uuid(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches() (+26 more)

### Community 68 - "jsonable"
Cohesion: 0.22
Nodes (10): jsonable(), customer_sales(), gen(), add_link(), base(), create(), link_allowed(), links() (+2 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "parse_uuid"
Cohesion: 0.17
Nodes (13): attach(), attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn (+5 more)

### Community 72 - "available_for"
Cohesion: 0.18
Nodes (10): _ai_models(), enabled(), option(), user_allowed(), default_provider(), preflight(), provider_for_user(), status() (+2 more)

### Community 73 - "json"
Cohesion: 0.32
Nodes (11): anthropic_body(), encode(), evidence_json(), _exact_json(), gemini_messages(), history(), PayloadError, _read_json_prefix() (+3 more)

### Community 75 - "agent_for"
Cohesion: 0.32
Nodes (8): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), patch_settings(), personal_chat(), setting_dict(), SettingsPatch

### Community 76 - "test_f06_wire_payload.py"
Cohesion: 0.21
Nodes (9): receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send(), test_gemini_actual_http_body_preserves_full_evidence(), test_payload_tamper_rebuild_then_exact_wire() (+1 more)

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

### Community 81 - "events"
Cohesion: 0.33
Nodes (4): events(), event_dict(), own_task(), dashboard_changes()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 87 - "test_c03_cbr_tool.py"
Cohesion: 0.25
Nodes (9): execute(), test_material_lot_link_reuses_material_and_respects_scope(), test_exact_inventory_models_with_complete_scoped_counts(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication(), test_scope_limited_staff_sees_only_allowed_customers() (+1 more)

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "Device"
Cohesion: 0.14
Nodes (13): customer_detail(), check(), expected_map(), model_class(), prepare(), prepare_visit_tool(), PrepareVisitIn, _terminal() (+5 more)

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

### Community 99 - "UUID"
Cohesion: 0.06
Nodes (30): resume_choice(), display_aliases(), equipment_site_names(), register_aliases(), client(), main(), one_chat(), pct() (+22 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "agent_calendar.py"
Cohesion: 0.19
Nodes (17): change_history_visible(), create_candidate(), existing_candidate(), get_event(), history_visible(), plan_rows(), proposal_message(), propose() (+9 more)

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
- **21 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `test_a33_work_tools.py`, `app/integration.py`, `models.py`, `runtime.py`, `app/cbr.py`, `tools.py`, `audit`, `versions.py`, `allowed_customer_ids`, `api/master_changes.py`, `parse_uuid`, `schedule_optimize.py`, `schedule_optimize.py`, `api/candidates.py`, `seed.py`, `schedule_runtime.py`, `jobs.py`, `schedule_opt.py`, `db.py`, `context.py`, `versions.py`, `Import OCR Worker`, `schedule_mutations.py`, `test_wp01_scope_history.py`, `get`, `orchestrator.py`, `allowed_customer_ids`, `claims.py`, `Document`, `test_0018_practice.py`, `Tests Package Init`, `err`, `create_user`, `get_settings`, `test_direct_agent.py`, `db.py`, `parse_uuid`, `jsonable`, `parse_uuid`, `available_for`, `agent_for`, `events`, `test_c03_cbr_tool.py`, `Device`, `UUID`, `agent_calendar.py`?**
  _High betweenness centrality (0.100) - this node is a cross-community bridge._
- **Are the 122 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 122 INFERRED edges - model-reasoned connections that need verification._
- **Should `app/integration.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08695652173913043 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `models.py`, `runtime.py`, `tools.py`, `versions.py`, `schedule_optimize.py`, `seed.py`, `jobs.py`, `db.py`, `context.py`, `End-to-End Browser Tests`, `versions.py`, `Import OCR Worker`, `get`, `allowed_customer_ids`, `ModelRequest`, `Document`, `test_0018_practice.py`, `Tests Package Init`, `create_user`, `test_direct_agent.py`, `ocr.py`, `json`, `test_ai.py`, `db.py`, `websearch.py`, `parse_uuid`, `available_for`, `agent_for`, `test_f06_wire_payload.py`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **Are the 59 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 59 INFERRED edges - model-reasoned connections that need verification._
- **Should `models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05456095481670929 - nodes in this community are weakly interconnected._
- **Why does `audit()` connect `audit` to `app/integration.py`, `runtime.py`, `versions.py`, `allowed_customer_ids`, `RecordCandidate`, `api/master_changes.py`, `parse_uuid`, `schedule_optimize.py`, `schedule_optimize.py`, `schedule_runtime.py`, `jobs.py`, `User`, `schedule_opt.py`, `db.py`, `versions.py`, `get`, `Document`, `err`, `create_user`, `work_tools.py`, `get_settings`, `json`, `fingerprint`, `db.py`, `parse_uuid`, `parse_uuid`, `agent_for`, `UUID`, `agent_calendar.py`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._