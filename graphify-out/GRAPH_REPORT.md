# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 274 files · ~271,671 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2977 nodes · 10974 edges · 120 communities (101 shown, 19 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 770 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d948b8ec`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_settings
- UUID
- schedule_optimize.py
- runtime.py
- allowed_customer_ids
- tools.py
- gateway.py
- test_f09_regression_gate.py
- err
- norm_key
- RecordCandidate
- Pill
- api/practice.py
- ui.tsx
- parse_uuid
- schedule_batch.py
- api/candidates.py
- seed.py
- config.py
- chat/page.tsx
- jobs.py
- User
- re
- Shell.tsx
- errMsg
- main.py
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
- auth.py
- orchestrator.py
- ChatSession
- claims.py
- Base
- app/integration.py
- UUID
- json
- sales_import.py
- err
- versions.py
- monitor.py
- test_f09_postgres_gate.py
- test_schedule_contract_isolated.py
- package.json
- get_provider
- cbr_tools.py
- Org
- GeminiGrounding
- test_f06_wire_payload.py
- test_direct_agent.py
- ocr.py
- direct_agent.py
- Customer
- gemini_native.py
- err
- compilerOptions
- models.py
- gemini_grounding.py
- test_grounding_distance.py
- LocalStorage
- app/cbr.py
- websearch.py
- run_e2e.cjs
- parse_uuid
- test_ops_data.py
- get_settings
- memory_delivery.py
- MasterChange.tsx
- app/direct_records.py
- subprocess
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- ReviewDetail
- deploy
- worker.py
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
- json
- services
- environment
- environment
- tunnel
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 278 edges
2. `get_settings()` - 136 edges
3. `err()` - 118 edges
4. `Customer` - 116 edges
5. `audit()` - 114 edges
6. `allowed_customer_ids()` - 106 edges
7. `Device` - 105 edges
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
- `enqueue_due()` --uses--> `Agent`  [INFERRED]
  backend/app/harness/personal.py → backend/app/models.py
- `execute()` --uses--> `Agent`  [INFERRED]
  backend/app/harness/personal.py → backend/app/models.py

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
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`

## Communities (120 total, 19 thin omitted)

### Community 0 - "get_settings"
Cohesion: 0.08
Nodes (28): change_password(), create_user(), _dict(), list_users(), PasswordIn, reset_password(), _temp_password(), UserIn (+20 more)

### Community 1 - "UUID"
Cohesion: 0.08
Nodes (51): planning_allowed(), change_history_visible(), confirm_pending(), create_candidate(), existing_candidate(), get_event(), get_members(), get_recommendation() (+43 more)

### Community 2 - "schedule_optimize.py"
Cohesion: 0.16
Nodes (26): approve(), draft(), note_for(), planning_view(), all_owned_events(), applicable(), check_visit(), eligible_swap() (+18 more)

### Community 3 - "runtime.py"
Cohesion: 0.09
Nodes (24): new_trace(), new_task(), put_task(), resume_choice(), _assistant(), cancel(), _cancelled(), _direct_agent() (+16 more)

### Community 4 - "allowed_customer_ids"
Cohesion: 0.13
Nodes (18): add_link(), base(), create(), link_allowed(), links(), own_task(), record_revision(), serialize() (+10 more)

### Community 5 - "tools.py"
Cohesion: 0.07
Nodes (44): EventIn, ProposalIn, RecommendIn, RosterIn, _target_identities(), lookup(), _active_org_devices(), CalHistoryIn (+36 more)

### Community 6 - "gateway.py"
Cohesion: 0.13
Nodes (11): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), default_provider(), generate() (+3 more)

### Community 7 - "test_f09_regression_gate.py"
Cohesion: 0.10
Nodes (23): _case_findings(), _replay(), ReplayUnavailable, run_gate(), test_activation_accepts_matching_gate_and_rejects_stale_dataset(), test_agent_security_code_is_not_replayed_from_record(), test_blocked_historical_response_without_exact_raw_is_not_reproducible(), test_both_exceptions_are_not_pass() (+15 more)

### Community 8 - "err"
Cohesion: 0.09
Nodes (33): attach(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches() (+25 more)

### Community 9 - "norm_key"
Cohesion: 0.06
Nodes (43): apply(), _dir(), load_upload(), _model_same(), parse_ledger(), reconcile(), _request(), _resolver() (+35 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.11
Nodes (38): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+30 more)

### Community 11 - "Pill"
Cohesion: 0.22
Nodes (25): Analytics(), pct(), Changes(), FileDetail(), Monitor(), pct(), Dashboard(), Quality() (+17 more)

### Community 12 - "api/practice.py"
Cohesion: 0.11
Nodes (26): err(), load(), _read(), reject_pending(), acknowledge_schedule_notification(), mark_read(), activity_dict(), activity_kpi() (+18 more)

### Community 13 - "ui.tsx"
Cohesion: 0.12
Nodes (24): ORDER, DirectRecords(), upload(), LoginPage(), submit(), ROW_COLS, DirectSourcePanel(), markLoginNotice() (+16 more)

### Community 14 - "parse_uuid"
Cohesion: 0.11
Nodes (35): me(), Paging, parse_uuid(), list_documents(), file_rows(), add_note(), cal(), _check_customer() (+27 more)

### Community 15 - "schedule_batch.py"
Cohesion: 0.27
Nodes (13): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+5 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.14
Nodes (26): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+18 more)

### Community 17 - "seed.py"
Cohesion: 0.12
Nodes (19): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+11 more)

### Community 18 - "config.py"
Cohesion: 0.08
Nodes (4): Settings, erd(), test_verify_flag_without_value_change(), generate()

### Community 19 - "chat/page.tsx"
Cohesion: 0.12
Nodes (28): AttachmentCard(), Bubble(), EV_LABEL, Msg, ScheduleUndo(), TABS, TERMINAL, CaseDetail() (+20 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (23): checkpoint(), checkpoint_data(), claim(), claim_and_process(), complete_in_tx(), _dispatch(), drain(), enqueue() (+15 more)

### Community 21 - "User"
Cohesion: 0.14
Nodes (30): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record(), get_run() (+22 more)

### Community 22 - "re"
Cohesion: 0.08
Nodes (20): build_draft(), _sentences(), _closest(), extract(), Extraction, Line, _normalize_field(), page_lines() (+12 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.09
Nodes (31): metadata, RootLayout(), viewport, apply(), COLLAPSE, COLLAPSIBLE, LayoutControls(), LayoutKey (+23 more)

### Community 24 - "errMsg"
Cohesion: 0.07
Nodes (42): correct(), AssetReconcile(), apply(), upload(), ChatPage(), deleteSession(), follow(), onPaste() (+34 more)

### Community 25 - "main.py"
Cohesion: 0.07
Nodes (23): apply(), ApplyIn, preview(), RejectIn, status(), batch_apply(), batch_preview(), BatchApply (+15 more)

### Community 26 - "api/practical.py"
Cohesion: 0.19
Nodes (13): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+5 more)

### Community 27 - "context.py"
Cohesion: 0.13
Nodes (23): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+15 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.37
Nodes (13): clear_faults(), inject_fault(), _ai(), _assistant_count(), _db(), _expire(), _job(), test_crash_after_final_commit_not_reexecuted() (+5 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "record_findings"
Cohesion: 0.13
Nodes (13): extract_guidelines(), recompute_validity(), record_findings(), cust_findings(), dev_findings(), in_batch_dup(), serial_corruption(), _today() (+5 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (30): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+22 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.13
Nodes (19): aggregate(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_cbr_statistics_exact(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated() (+11 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.13
Nodes (27): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, _authorization(), Change (+19 more)

### Community 34 - "useToast"
Cohesion: 0.13
Nodes (24): Account(), save(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send(), ScheduleIssues() (+16 more)

### Community 35 - "row"
Cohesion: 0.18
Nodes (15): add_synonym(), CaseFix, failures(), fix_case(), get_request(), get_settings(), knowledge(), propose_settings() (+7 more)

### Community 36 - "auth.py"
Cohesion: 0.12
Nodes (18): auth_config(), _client_ip(), login(), LoginIn, logout(), me_dict(), _recent(), session() (+10 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.14
Nodes (20): AggregateIn, execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context(), PublishIn (+12 more)

### Community 38 - "ChatSession"
Cohesion: 0.11
Nodes (21): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+13 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "Base"
Cohesion: 0.06
Nodes (52): jsonable(), agent_for(), briefings(), overview(), patch_settings(), personal_chat(), setting_dict(), SettingsPatch (+44 more)

### Community 41 - "app/integration.py"
Cohesion: 0.07
Nodes (38): field_names(), required_fields(), _label_re(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel() (+30 more)

### Community 42 - "UUID"
Cohesion: 0.07
Nodes (57): execute(), call(), install(), run(), text(), tool_status(), _cid(), _new_activity() (+49 more)

### Community 43 - "json"
Cohesion: 0.27
Nodes (11): anthropic_body(), encode(), evidence_json(), _exact_json(), gemini_messages(), history(), PayloadError, _read_json_prefix() (+3 more)

### Community 44 - "sales_import.py"
Cohesion: 0.23
Nodes (10): normalize_name(), category(), _date(), import_file(), name_index(), _num(), relink(), test_display_forms_and_tags() (+2 more)

### Community 45 - "err"
Cohesion: 0.14
Nodes (20): planning(), PlanningIn, save_planning(), add_members(), _apply(), create_event(), delete_event(), _e() (+12 more)

### Community 46 - "versions.py"
Cohesion: 0.19
Nodes (15): activate(), active_config(), _case_signature(), ensure_baseline(), _evaluate_controls(), _evaluate_replay(), HarnessError, _registered_cases() (+7 more)

### Community 47 - "monitor.py"
Cohesion: 0.19
Nodes (14): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+6 more)

### Community 48 - "test_f09_postgres_gate.py"
Cohesion: 0.31
Nodes (10): ToolCall, activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass() (+2 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.18
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "get_provider"
Cohesion: 0.17
Nodes (5): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider

### Community 52 - "cbr_tools.py"
Cohesion: 0.13
Nodes (14): parts_of(), _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities() (+6 more)

### Community 53 - "Org"
Cohesion: 0.21
Nodes (11): classify_symptom(), ensure_dictionary(), symptom_dict(), FailureCase, SymptomCode, SymptomCodeHistory, bindings(), constraints() (+3 more)

### Community 54 - "GeminiGrounding"
Cohesion: 0.24
Nodes (6): GeminiWebSearchProvider, GeminiGrounding, response(), test_grounding_exact_wire(), handler(), test_grounding_reject()

### Community 55 - "test_f06_wire_payload.py"
Cohesion: 0.21
Nodes (9): receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send(), test_gemini_actual_http_body_preserves_full_evidence(), test_payload_tamper_rebuild_then_exact_wire() (+1 more)

### Community 56 - "test_direct_agent.py"
Cohesion: 0.08
Nodes (33): run_chat(), _anthropic_sse(), _call(), _gemini_script(), handler(), _last_assistant(), _last_tool(), test_ai_registers_new_device_when_user_asks() (+25 more)

### Community 57 - "ocr.py"
Cohesion: 0.18
Nodes (15): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+7 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.11
Nodes (18): AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec(), _gemini() (+10 more)

### Community 59 - "Customer"
Cohesion: 0.10
Nodes (26): Customer, CustomerAlias, display_aliases(), _drain(), equipment_site_names(), force_finalize(), holds(), register_aliases() (+18 more)

### Community 60 - "gemini_native.py"
Cohesion: 0.20
Nodes (8): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), fault(), corrupt_once()

### Community 61 - "err"
Cohesion: 0.06
Nodes (50): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+42 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "models.py"
Cohesion: 0.07
Nodes (43): AuditLog, created(), EquipmentModel, fk(), pk(), _uuid(), apply(), current() (+35 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.27
Nodes (5): exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.17
Nodes (7): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate()

### Community 67 - "app/cbr.py"
Cohesion: 0.13
Nodes (23): _apply_revisions(), _case_query(), case_rows(), classify_outcome(), dictionary_version(), error_code_of(), excluded_counts(), guidelines_for() (+15 more)

### Community 68 - "websearch.py"
Cohesion: 0.17
Nodes (9): build_query(), conflicts_with_internal(), injection_flags(), run_web_search(), sanitize(), tier_of(), WebSearchOutcome, WebSearchRequest (+1 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "parse_uuid"
Cohesion: 0.18
Nodes (12): attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn, session_attachments_evidence() (+4 more)

### Community 71 - "test_ops_data.py"
Cohesion: 0.17
Nodes (6): test_admin_apply_now_direct_edit(), test_admin_user_management_ai_flag_and_password(), test_detect_models_real_style_names(), test_device_source_check_flags_category_mismatch(), test_ops_init_creates_admin_only_on_empty_db(), test_ops_load_refuses_demo_db()

### Community 72 - "get_settings"
Cohesion: 0.10
Nodes (15): _ai_models(), payload_budgets(), enabled(), option(), user_allowed(), provider_for_user(), allowed_users(), available_for() (+7 more)

### Community 73 - "memory_delivery.py"
Cohesion: 0.33
Nodes (5): _memory(), deliver(), sweep(), Outbox, SessionInbox

### Community 74 - "MasterChange.tsx"
Cohesion: 0.33
Nodes (7): MasterChangeCard(), act(), load(), save(), MC_STATUS, McStatus(), Picker()

### Community 75 - "app/direct_records.py"
Cohesion: 0.17
Nodes (14): eligible(), records(), register(), RegisterIn, fail(), register(), dt(), number() (+6 more)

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

### Community 82 - "ReviewDetail"
Cohesion: 0.50
Nodes (5): ReviewDetail(), action(), go(), revise(), SEV()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "worker.py"
Cohesion: 0.24
Nodes (9): register_uploaded_document(), claim(), _fail(), _log(), process(), _renew(), run(), JobLog (+1 more)

### Community 86 - "RoutesMatrixProvider"
Cohesion: 0.20
Nodes (5): RoutesMatrixProvider, locs(), rank(), test_all_candidates_before_sort(), test_route_matrix_indices_and_missing()

### Community 87 - "storage.py"
Cohesion: 0.23
Nodes (8): backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage, test_worker_resume_after_interruption()

### Community 88 - "conftest.py"
Cohesion: 0.13
Nodes (9): detect(), admin(), client_for(), staff_a(), staff_b(), _last_block(), test_symptom_report_is_not_a_master_change(), test_detect_target_between_schedule_and_verb() (+1 more)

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
Cohesion: 0.12
Nodes (21): Activities(), iso(), Kpi(), TYPE, Reports(), ActivityCard(), hm(), TYPE (+13 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 108 - "json"
Cohesion: 0.11
Nodes (13): main(), main(), start(), main(), client(), main(), one_chat(), pct() (+5 more)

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

- **Why does `User` connect `User` to `get_settings`, `UUID`, `schedule_optimize.py`, `runtime.py`, `allowed_customer_ids`, `tools.py`, `err`, `norm_key`, `RecordCandidate`, `api/practice.py`, `parse_uuid`, `schedule_batch.py`, `api/candidates.py`, `config.py`, `re`, `main.py`, `api/practical.py`, `context.py`, `Import OCR Worker`, `schedule_mutations.py`, `row`, `auth.py`, `orchestrator.py`, `claims.py`, `Base`, `UUID`, `err`, `monitor.py`, `test_f09_postgres_gate.py`, `Org`, `test_direct_agent.py`, `Customer`, `err`, `models.py`, `app/cbr.py`, `parse_uuid`, `test_ops_data.py`, `get_settings`, `memory_delivery.py`, `app/direct_records.py`?**
  _High betweenness centrality (0.066) - this node is a cross-community bridge._
- **Are the 102 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 102 INFERRED edges - model-reasoned connections that need verification._
- **Should `get_settings` be split into smaller, more focused modules?**
  _Cohesion score 0.08287961282516637 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `runtime.py`, `tools.py`, `gateway.py`, `err`, `norm_key`, `RecordCandidate`, `schedule_batch.py`, `seed.py`, `config.py`, `jobs.py`, `main.py`, `context.py`, `End-to-End Browser Tests`, `Import OCR Worker`, `auth.py`, `Base`, `UUID`, `json`, `versions.py`, `get_provider`, `GeminiGrounding`, `test_f06_wire_payload.py`, `test_direct_agent.py`, `ocr.py`, `direct_agent.py`, `models.py`, `websearch.py`, `test_ops_data.py`, `get_settings`, `json`, `worker.py`, `_test_ai_setup`, `storage.py`, `json`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._
- **Should `UUID` be split into smaller, more focused modules?**
  _Cohesion score 0.08448540706605223 - nodes in this community are weakly interconnected._
- **Why does `Device` connect `parse_uuid` to `get_settings`, `schedule_optimize.py`, `runtime.py`, `allowed_customer_ids`, `tools.py`, `err`, `norm_key`, `RecordCandidate`, `api/candidates.py`, `config.py`, `main.py`, `context.py`, `record_findings`, `ChatSession`, `claims.py`, `Base`, `app/integration.py`, `UUID`, `cbr_tools.py`, `Org`, `test_direct_agent.py`, `Customer`, `err`, `models.py`, `app/cbr.py`, `websearch.py`, `parse_uuid`, `test_ops_data.py`, `app/direct_records.py`, `conftest.py`?**
  _High betweenness centrality (0.022) - this node is a cross-community bridge._
- **Should `runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09413067552602436 - nodes in this community are weakly interconnected._