# Graph Report - Labmediline  (2026-11-30)

## Corpus Check
- 280 files · ~284,805 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 3174 nodes · 12479 edges · 126 communities (108 shown, 18 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 1380 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `aab6830c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Frontend App Pages
- Document
- db.py
- runtime.py
- models.py
- tools.py
- Record Candidate Approval
- test_f09_regression_gate.py
- allowed_customer_ids
- re
- RecordCandidate
- User
- test_a33_t01_native.py
- test_h01_s014.py
- test_h01_s014.py
- schedule_opt.py
- api/candidates.py
- seed.py
- allowed_customer_ids
- Frontend Package Dependencies
- jobs.py
- User
- extract.py
- Shell.tsx
- errMsg
- harness/personal.py
- get_settings
- ChatSession
- End-to-End Browser Tests
- dashboard/page.tsx
- test_practical_personal.py
- sqlalchemy
- Import OCR Worker
- schedule_mutations.py
- useToast
- versions.py
- Message
- orchestrator.py
- llm_planner.py
- claims.py
- ModelRequest
- Next.js Config
- Next.js Type Declarations
- UUID
- Tests Package Init
- err
- test_gemini_plan.py
- err
- final_response.py
- test_schedule_contract_isolated.py
- package.json
- gemini_plan.py
- cbr_tools.py
- monitor.py
- schedule_batch.py
- EquipmentModel
- test_scope_is_enforced_on_tool_calls
- ocr.py
- direct_agent.py
- test_ai.py
- TeamEvent
- models.py
- compilerOptions
- run_chat
- websearch.py
- test_grounding_distance.py
- imports.py
- json
- harness/practical.py
- run_e2e.cjs
- attachments.py
- _test_ai_setup
- storage.py
- payload.py
- LocalStorage
- agent_for
- test_f06_wire_payload.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- test_f06_context_guard.py
- qa_gemini_planner_live.py
- deploy
- test_f05_remaining.py
- quality.py
- api/practical.py
- test_f09_postgres_gate.py
- qa_kill_recovery.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- memory_delivery.py
- api
- web
- db
- a29-browser.cjs
- reports/page.tsx
- OwnerLiveApproval
- conftest.py
- tabular.py
- worker
- deploy
- schedule_chat.py
- test_f05_claim_guard.py
- release_gate.py
- services
- environment
- environment
- tunnel
- Evidence.tsx
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 292 edges
2. `get_settings()` - 154 edges
3. `Customer` - 140 edges
4. `Device` - 129 edges
5. `RecordCandidate` - 113 edges
6. `err()` - 106 edges
7. `audit()` - 102 edges
8. `allowed_customer_ids()` - 101 edges
9. `execute_run()` - 96 edges
10. `Document` - 87 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `_claude()` --indirect_call--> `content()`  [INFERRED]
  backend/app/harness/direct_agent.py → backend/tests/test_a33_t01_native.py
- `alive()` --indirect_call--> `run()`  [INFERRED]
  backend/app/harness/llm_planner.py → backend/app/harness/direct_agent.py
- `finish()` --indirect_call--> `run()`  [INFERRED]
  backend/app/harness/llm_planner.py → backend/app/harness/direct_agent.py

## Import Cycles
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/candidates.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 3-file cycle: `backend/app/harness/direct_agent.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 3-file cycle: `backend/app/harness/runtime.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 3-file cycle: `backend/app/harness/llm_planner.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/llm_planner.py`
- 3-file cycle: `backend/app/harness/runtime.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 4-file cycle: `backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/cbr.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/live_harness.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/llm_planner.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/live_harness.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/live_harness.py`
- 4-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 4-file cycle: `backend/app/harness/runtime.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 4-file cycle: `backend/app/harness/runtime.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 4-file cycle: `backend/app/harness/runtime.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 5-file cycle: `backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/cbr_tools.py -> backend/app/cbr.py`

## Communities (126 total, 18 thin omitted)

### Community 0 - "Frontend App Pages"
Cohesion: 0.09
Nodes (78): _analysis(), _cross(), fin(), _devices_then(), script(), _done(), _fact(), _fr() (+70 more)

### Community 1 - "Document"
Cohesion: 0.08
Nodes (41): file_detail(), overview(), update_mapping(), field_names(), required_fields(), register_uploaded_document(), _label_re(), claim() (+33 more)

### Community 2 - "db.py"
Cohesion: 0.17
Nodes (9): _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent(), session() (+1 more)

### Community 3 - "runtime.py"
Cohesion: 0.09
Nodes (37): decorate_outcome(), remember_cases(), new_task(), put_task(), same_requested(), _assistant(), _blocks(), cancel() (+29 more)

### Community 4 - "models.py"
Cohesion: 0.07
Nodes (48): add_synonym(), CaseFix, failures(), fix_case(), propose_settings(), SettingIn, SynIn, aggregate() (+40 more)

### Community 5 - "tools.py"
Cohesion: 0.09
Nodes (41): trusted(), get_recommendation(), _active_org_devices(), CalHistoryIn, category_matches(), ConsultationsIn, CustomerProfileIn, _device_checked() (+33 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.14
Nodes (42): Analytics(), pct(), Changes(), DirectRecords(), FileDetail(), Monitor(), act(), pct() (+34 more)

### Community 7 - "test_f09_regression_gate.py"
Cohesion: 0.11
Nodes (21): _case_findings(), _replay(), ReplayUnavailable, run_gate(), test_activation_accepts_matching_gate_and_rejects_stale_dataset(), test_agent_security_code_is_not_replayed_from_record(), test_blocked_historical_response_without_exact_raw_is_not_reproducible(), test_both_exceptions_are_not_pass() (+13 more)

### Community 8 - "allowed_customer_ids"
Cohesion: 0.08
Nodes (48): list_candidates(), get_request(), get_settings(), knowledge(), retry_request(), symptoms(), Paging, parse_uuid() (+40 more)

### Community 9 - "re"
Cohesion: 0.11
Nodes (24): calendar_hints(), calendar_work(), inventory_query(), prepare(), remember_models(), _has(), keywords(), memory_command() (+16 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.12
Nodes (34): approve_verified(), new_trace(), approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction() (+26 more)

### Community 11 - "User"
Cohesion: 0.25
Nodes (17): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+9 more)

### Community 12 - "test_a33_t01_native.py"
Cohesion: 0.15
Nodes (35): tools(), tool_definitions(), ToolCall, completion(), content(), enable(), mock_response(), native_req() (+27 more)

### Community 13 - "test_h01_s014.py"
Cohesion: 0.21
Nodes (19): UserCustomerScope, block(), scenario(), dev(), send(), test_s014(), test_s014_distance_unavailable_and_stale_choice(), test_s014_less_than_limit_and_no_match_and_failure() (+11 more)

### Community 14 - "test_h01_s014.py"
Cohesion: 0.30
Nodes (16): ev(), fixture_roster(), query(), result(), sid(), test_every_preemptive_route_is_model_first(), handler(), test_oqa01_departments_and_oqa02_all_team() (+8 more)

### Community 15 - "schedule_opt.py"
Cohesion: 0.10
Nodes (37): approve(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview, draft(), get_planning() (+29 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.24
Nodes (14): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), reject() (+6 more)

### Community 17 - "seed.py"
Cohesion: 0.09
Nodes (28): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+20 more)

### Community 18 - "allowed_customer_ids"
Cohesion: 0.10
Nodes (42): change_history_visible(), confirm_pending(), create_candidate(), EventIn, existing_candidate(), get_event(), get_members(), history_visible() (+34 more)

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.09
Nodes (33): AttachmentCard(), Bubble(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send() (+25 more)

### Community 20 - "jobs.py"
Cohesion: 0.10
Nodes (23): enqueue_due(), execute(), slot(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue() (+15 more)

### Community 21 - "User"
Cohesion: 0.11
Nodes (32): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record(), get_run() (+24 more)

### Community 22 - "extract.py"
Cohesion: 0.10
Nodes (27): build_draft(), _sentences(), model_keys(), _tokens(), _closest(), extract(), Extraction, Line (+19 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.08
Nodes (34): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+26 more)

### Community 24 - "errMsg"
Cohesion: 0.09
Nodes (31): Account(), save(), correct(), upload(), act(), saveMap(), Integration(), folderImport() (+23 more)

### Community 25 - "harness/personal.py"
Cohesion: 0.09
Nodes (27): eligible(), register(), RegisterIn, fail(), register(), dt(), number(), scoped() (+19 more)

### Community 26 - "get_settings"
Cohesion: 0.09
Nodes (27): auth_config(), change_password(), create_user(), _dict(), list_users(), PasswordIn, patch_user(), reset_password() (+19 more)

### Community 27 - "ChatSession"
Cohesion: 0.15
Nodes (23): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+15 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.21
Nodes (18): claim_and_process(), clear_faults(), drain(), inject_fault(), ContextHandoff, ContextUsage, _assistant_count(), _db() (+10 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "test_practical_personal.py"
Cohesion: 0.12
Nodes (36): today(), PersonalBriefing, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals() (+28 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.06
Nodes (26): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+18 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.16
Nodes (12): _db(), test_case_revision_preserves_original(), test_corrupt_pdf_failed_not_fabricated(), test_login_lockout_and_public_config(), test_master_first_unlinked_preserved(), test_missing_outcome_is_unknown_and_no_followup_unknown(), test_numeric_mismatch_blocks_approval(), test_regression_registration() (+4 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.13
Nodes (31): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, Change, _customer() (+23 more)

### Community 34 - "useToast"
Cohesion: 0.12
Nodes (27): Brief(), Events(), PersonalAgentPage(), PersonalChat(), send(), ScheduleIssues(), ScheduleNotice, ScheduleNotifications() (+19 more)

### Community 35 - "versions.py"
Cohesion: 0.17
Nodes (16): activate(), active_config(), _case_signature(), ensure_baseline(), _evaluate_controls(), _evaluate_replay(), HarnessError, _registered_cases() (+8 more)

### Community 36 - "Message"
Cohesion: 0.11
Nodes (17): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+9 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.14
Nodes (20): AggregateIn, execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context(), PublishIn (+12 more)

### Community 38 - "llm_planner.py"
Cohesion: 0.13
Nodes (22): case_state(), FinalResponse, _asked_count(), authorize_args(), Call, current_scope(), Decision, normalized_call() (+14 more)

### Community 39 - "claims.py"
Cohesion: 0.15
Nodes (24): approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim, render_device_claim() (+16 more)

### Community 40 - "ModelRequest"
Cohesion: 0.14
Nodes (12): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, generate(), preflight(), ManualProvider (+4 more)

### Community 41 - "Next.js Config"
Cohesion: 0.18
Nodes (18): _read_answer(), test_explicit_web_only_stops_before_http_with_mock_disclosure(), test_live_gemini_moves_another_users_event_and_keeps_commit_receipt(), cancel(), decide(), test_live_schedule_network_failure_cannot_fall_back_to_rule_engine_write(), test_model_context_survives_mock_web_then_uses_exact_counts_in_one_turn(), decide() (+10 more)

### Community 42 - "Next.js Type Declarations"
Cohesion: 0.13
Nodes (16): company_targets(), entity_tokens(), _evidence_tokens(), _evidence_without_model_names(), mask_model_designations(), provenance(), _segments(), verify() (+8 more)

### Community 43 - "UUID"
Cohesion: 0.10
Nodes (30): Customer, Device, RecordRegistration, ServiceReport, audit_org(), main(), _n(), create_sheet() (+22 more)

### Community 44 - "Tests Package Init"
Cohesion: 0.07
Nodes (35): detect_models(), CustomerAlias, SalesLine, normalize_name(), display_aliases(), equipment_site_names(), force_finalize(), holds() (+27 more)

### Community 45 - "err"
Cohesion: 0.13
Nodes (23): planning(), PlanningIn, save_planning(), add_members(), _apply(), create_event(), delete_event(), _e() (+15 more)

### Community 46 - "test_gemini_plan.py"
Cohesion: 0.09
Nodes (37): response_part(), generate(), handler(), client(), assert_count_matches_generation(), owner_trial(), test_cached_request_rechecks_permission_and_sealed_body(), test_count_cache_reuses_only_identical_sealed_wire_and_stays_in_run() (+29 more)

### Community 47 - "err"
Cohesion: 0.09
Nodes (25): _code(), draft_master_change(), make(), DraftMasterChangeIn, ProposeRegistrationIn, _summary(), apply(), _clean() (+17 more)

### Community 48 - "final_response.py"
Cohesion: 0.15
Nodes (17): _analysis_guard(), _code_tokens(), _contains_value(), _labels_match(), _numeric_tokens(), _path(), ResponseClaim, ResponseSegment (+9 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.18
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.11
Nodes (22): dependencies, next@15.1.12, react@19.0.0, react-dom@19.0.0, devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3 (+14 more)

### Community 51 - "gemini_plan.py"
Cohesion: 0.14
Nodes (22): tool_schemas(), calls(), declarations(), NativeError, validate_turns(), _body(), check(), _generate_once() (+14 more)

### Community 52 - "cbr_tools.py"
Cohesion: 0.18
Nodes (12): parts_of(), _case_record(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities(), search_failure_cases() (+4 more)

### Community 53 - "monitor.py"
Cohesion: 0.20
Nodes (14): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+6 more)

### Community 54 - "schedule_batch.py"
Cohesion: 0.20
Nodes (13): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+5 more)

### Community 55 - "EquipmentModel"
Cohesion: 0.14
Nodes (12): lookup(), resume_choice(), execute(), EquipmentModel, test_exact_inventory_models_with_complete_scoped_counts(), test_inventory_aggregate_claims_bind_model_and_count(), _dev(), _run() (+4 more)

### Community 56 - "test_scope_is_enforced_on_tool_calls"
Cohesion: 0.10
Nodes (24): _call(), claude_on(), gemini_on(), _gemini_script(), handler(), _last_assistant(), _last_tool(), test_attachment_in_history_and_ocr_text_readable() (+16 more)

### Community 57 - "ocr.py"
Cohesion: 0.20
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.10
Nodes (19): gen(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+11 more)

### Community 59 - "test_ai.py"
Cohesion: 0.11
Nodes (15): payload_budgets(), model_request(), enabled(), option(), user_allowed(), allowed_users(), api_key(), available_for() (+7 more)

### Community 60 - "TeamEvent"
Cohesion: 0.26
Nodes (17): confirm(), TeamEvent, session(), setup(), test_direct_ambiguity_and_conflict_no_change(), test_direct_date_move_preserves_same_event(), test_direct_other_owner_denied(), apply() (+9 more)

### Community 61 - "models.py"
Cohesion: 0.10
Nodes (16): ensure_dictionary(), Base, created(), fk(), KnowledgeChunk, Org, pk(), SymptomCode (+8 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "run_chat"
Cohesion: 0.11
Nodes (16): run_chat(), test_new_session_restores_related_context_only(), test_orchestrator_concurrent_requests_isolated(), go(), test_personal_memory_relevance_filter(), test_chat_profile_tool_lists_devices(), test_general_question_gets_org_summary(), test_staff_registers_device_via_chat_then_admin_approves() (+8 more)

### Community 64 - "websearch.py"
Cohesion: 0.07
Nodes (23): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), GeminiWebSearchProvider, get_provider(), injection_flags(), MockSearchProvider, run_web_search() (+15 more)

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.09
Nodes (18): DistanceProvider, Location, LocationProvider, rank_candidates(), RoutesMatrixProvider, straight_line(), StraightLineProvider, locate() (+10 more)

### Community 66 - "imports.py"
Cohesion: 0.12
Nodes (25): err(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches() (+17 more)

### Community 67 - "json"
Cohesion: 0.12
Nodes (12): seal(), backup(), _compose(), _counts(), _sha(), verify(), client(), main() (+4 more)

### Community 68 - "harness/practical.py"
Cohesion: 0.23
Nodes (18): jsonable(), overview(), add_link(), base(), create(), event_dict(), link_allowed(), links() (+10 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "attachments.py"
Cohesion: 0.20
Nodes (13): attach(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn, session_attachments_evidence() (+5 more)

### Community 71 - "_test_ai_setup"
Cohesion: 0.13
Nodes (4): _test_ai_setup(), fake_post(), test_test_ai_auth_error_no_fallback(), test_test_ai_skips_busy_fallback_to_lite()

### Community 72 - "storage.py"
Cohesion: 0.23
Nodes (8): backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage, test_worker_resume_after_interruption()

### Community 73 - "payload.py"
Cohesion: 0.26
Nodes (13): snapshot(), anthropic_body(), encode(), evidence_json(), _exact_json(), gemini_messages(), history(), PayloadError (+5 more)

### Community 75 - "agent_for"
Cohesion: 0.26
Nodes (8): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), patch_settings(), personal_chat(), setting_dict(), SettingsPatch

### Community 76 - "test_f06_wire_payload.py"
Cohesion: 0.19
Nodes (10): receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send(), test_gemini_actual_http_body_preserves_full_evidence(), test_payload_tamper_rebuild_then_exact_wire() (+2 more)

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

### Community 81 - "test_f06_context_guard.py"
Cohesion: 0.21
Nodes (16): original(), ContextCheckpoint, revoke_after_first(), assert_quarantined(), force_compact(), mock_spec(), test_f06_corrupt_pending_handoff_never_calls_model(), corrupt() (+8 more)

### Community 82 - "qa_gemini_planner_live.py"
Cohesion: 0.29
Nodes (9): RunEvent, FreeTierProof, Trial, ensure(), isolation(), load_proof(), main(), authorize() (+1 more)

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "test_f05_remaining.py"
Cohesion: 0.27
Nodes (9): approved_cal_rows(), render_cal_claim(), verified_cal_lines(), verify_cal_claim(), verify_stats_claim(), cal_evidence(), test_cal_and_stats_rendered_text(), test_cal_claim_binding() (+1 more)

### Community 85 - "quality.py"
Cohesion: 0.21
Nodes (13): case_dict(), add_review(), case_detail(), _issue_filter(), issue_types(), list_cases(), ReviewIn, summary() (+5 more)

### Community 86 - "api/practical.py"
Cohesion: 0.13
Nodes (18): load(), _read(), reject_pending(), RejectIn, create_task(), CreateTask, fail(), get_task() (+10 more)

### Community 87 - "test_f09_postgres_gate.py"
Cohesion: 0.44
Nodes (9): activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass(), test_pg_real_replay_savepoint_activation_and_rollback() (+1 more)

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "memory_delivery.py"
Cohesion: 0.36
Nodes (3): deliver(), sweep(), SessionInbox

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

### Community 97 - "reports/page.tsx"
Cohesion: 0.36
Nodes (8): Combo(), onKey(), pick(), CustomerPicker(), CustomerSel, DevicePicker(), DeviceSel, Opt

### Community 99 - "conftest.py"
Cohesion: 0.22
Nodes (6): main(), admin(), client_for(), staff_a(), staff_b(), test_session_isolation_and_restore()

### Community 100 - "tabular.py"
Cohesion: 0.12
Nodes (9): _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping(), _infer_date_columns(), _make_mapping() (+1 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "schedule_chat.py"
Cohesion: 0.15
Nodes (11): _multi_customer_schedule(), assignees(), detect(), invalid_explicit_time(), parse_date(), parse_kind(), parse_time(), _today() (+3 more)

### Community 104 - "test_f05_claim_guard.py"
Cohesion: 0.36
Nodes (5): evidence(), test_f05_general_numbers_not_overblocked(), test_f05_history_numbers_are_not_current_fact(), test_f05_qc_structured_binding_and_render(), test_f05_swapped_measurements_are_not_verified()

### Community 108 - "release_gate.py"
Cohesion: 0.10
Nodes (10): _store_rows(), SourceRow, majority(), norm(), client(), main(), norm(), traverse() (+2 more)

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

### Community 117 - "Evidence.tsx"
Cohesion: 0.18
Nodes (17): ReviewDetail(), action(), go(), revise(), SEV(), cut(), EvidencePanel(), EvItem (+9 more)

## Knowledge Gaps
- **18 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `Frontend App Pages`, `Document`, `db.py`, `runtime.py`, `models.py`, `tools.py`, `allowed_customer_ids`, `RecordCandidate`, `test_a33_t01_native.py`, `test_h01_s014.py`, `test_h01_s014.py`, `schedule_opt.py`, `api/candidates.py`, `seed.py`, `allowed_customer_ids`, `jobs.py`, `User`, `harness/personal.py`, `get_settings`, `ChatSession`, `test_practical_personal.py`, `Import OCR Worker`, `schedule_mutations.py`, `orchestrator.py`, `Next.js Config`, `UUID`, `Tests Package Init`, `err`, `err`, `monitor.py`, `schedule_batch.py`, `EquipmentModel`, `test_scope_is_enforced_on_tool_calls`, `TeamEvent`, `models.py`, `test_grounding_distance.py`, `imports.py`, `harness/practical.py`, `attachments.py`, `storage.py`, `agent_for`, `test_f06_context_guard.py`, `qa_gemini_planner_live.py`, `test_f05_remaining.py`, `quality.py`, `api/practical.py`, `test_f09_postgres_gate.py`, `memory_delivery.py`, `schedule_chat.py`, `test_f05_claim_guard.py`?**
  _High betweenness centrality (0.091) - this node is a cross-community bridge._
- **Are the 213 inferred relationships involving `User` (e.g. with `attach()` and `attachment_status()`) actually correct?**
  _`User` has 213 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend App Pages` be split into smaller, more focused modules?**
  _Cohesion score 0.08555399719495091 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `Frontend App Pages`, `Document`, `db.py`, `runtime.py`, `tools.py`, `re`, `test_a33_t01_native.py`, `test_h01_s014.py`, `test_h01_s014.py`, `seed.py`, `jobs.py`, `extract.py`, `harness/personal.py`, `ChatSession`, `End-to-End Browser Tests`, `test_practical_personal.py`, `Import OCR Worker`, `schedule_mutations.py`, `versions.py`, `llm_planner.py`, `ModelRequest`, `Next.js Config`, `Tests Package Init`, `test_gemini_plan.py`, `gemini_plan.py`, `schedule_batch.py`, `test_scope_is_enforced_on_tool_calls`, `ocr.py`, `direct_agent.py`, `test_ai.py`, `TeamEvent`, `models.py`, `websearch.py`, `test_grounding_distance.py`, `imports.py`, `json`, `harness/practical.py`, `_test_ai_setup`, `storage.py`, `payload.py`, `test_f06_wire_payload.py`, `qa_gemini_planner_live.py`, `OwnerLiveApproval`, `conftest.py`?**
  _High betweenness centrality (0.039) - this node is a cross-community bridge._
- **Are the 76 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 76 INFERRED edges - model-reasoned connections that need verification._
- **Should `Document` be split into smaller, more focused modules?**
  _Cohesion score 0.07782898105478751 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `UUID` to `Frontend App Pages`, `Document`, `runtime.py`, `models.py`, `tools.py`, `allowed_customer_ids`, `re`, `RecordCandidate`, `User`, `test_h01_s014.py`, `test_h01_s014.py`, `schedule_opt.py`, `api/candidates.py`, `seed.py`, `allowed_customer_ids`, `extract.py`, `harness/personal.py`, `get_settings`, `ChatSession`, `test_practical_personal.py`, `schedule_mutations.py`, `Message`, `llm_planner.py`, `Tests Package Init`, `err`, `err`, `cbr_tools.py`, `schedule_batch.py`, `EquipmentModel`, `test_scope_is_enforced_on_tool_calls`, `TeamEvent`, `models.py`, `websearch.py`, `imports.py`, `harness/practical.py`, `qa_gemini_planner_live.py`?**
  _High betweenness centrality (0.020) - this node is a cross-community bridge._