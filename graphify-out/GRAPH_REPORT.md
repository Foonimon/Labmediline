# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 270 files · ~267,558 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2938 nodes · 10831 edges · 138 communities (109 shown, 29 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 813 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `12db18ef`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_h01_s014.py
- schedule_chat.py
- runtime.py
- allowed_customer_ids
- tools.py
- test_f06_wire_payload.py
- versions.py
- User
- Device
- RecordCandidate
- ServiceReport
- models.py
- ui.tsx
- test_ops_data.py
- schedule_runtime.py
- api/candidates.py
- seed.py
- UUID
- chat/page.tsx
- jobs.py
- User
- re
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
- auth.py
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
- Org
- gen_synthetic.py
- FailureCase
- test_direct_agent.py
- ocr.py
- direct_agent.py
- run_chat
- TeamEvent
- err
- compilerOptions
- test_practical_personal.py
- gemini_grounding.py
- test_grounding_distance.py
- ImportBatch
- app/cbr.py
- websearch.py
- run_e2e.cjs
- parse_uuid
- test_c03_cbr_tool.py
- get_settings
- handler
- seed.py
- api/direct_records.py
- find_inventory_models
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- test_a27_optimize.py
- deploy
- worker.py
- _test_ai_setup
- test_grounding_distance.py
- storage.py
- conftest.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- LocalStorage
- api
- web
- db
- a29-browser.cjs
- useMe
- monitor.py
- sqlalchemy_dialects
- test_a27_batch.py
- worker
- deploy
- sqlalchemy_dialects_postgresql
- threading
- h01.py
- 0015_practical_personal.py
- ApplyScheduleIn
- json
- services
- environment
- UserCustomerScope
- test_c12_direct_master.py
- 0018_roles_materials_activities.py
- environment
- tunnel
- 0002_cbr_failure_cases_and_orchestrator.py
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh
- 0008_master_change_requests.py
- 0012_team_dashboard.py
- current_refs

## God Nodes (most connected - your core abstractions)
1. `User` - 273 edges
2. `get_settings()` - 134 edges
3. `Customer` - 121 edges
4. `err()` - 115 edges
5. `audit()` - 110 edges
6. `Device` - 104 edges
7. `allowed_customer_ids()` - 104 edges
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
- `candidate_dict()` --uses--> `Customer`  [INFERRED]
  backend/app/api/candidates.py → backend/app/models.py
- `customer_options()` --uses--> `Customer`  [INFERRED]
  backend/app/api/candidates.py → backend/app/models.py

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
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`

## Communities (138 total, 29 thin omitted)

### Community 0 - "test_h01_s014.py"
Cohesion: 0.15
Nodes (9): assert_quarantined(), force_compact(), block(), scenario(), dev(), send(), lookup(), _names() (+1 more)

### Community 1 - "schedule_chat.py"
Cohesion: 0.14
Nodes (17): exact_time(), direct_request(), finish(), handle(), last_assistant(), normalized_label(), previous_refs(), proposal_result() (+9 more)

### Community 3 - "runtime.py"
Cohesion: 0.11
Nodes (21): new_trace(), _assistant(), cancel(), _cancelled(), _direct_agent(), _direct_failure_reply(), _event(), execute_run() (+13 more)

### Community 4 - "allowed_customer_ids"
Cohesion: 0.11
Nodes (26): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), overview(), patch_settings(), personal_chat(), setting_dict() (+18 more)

### Community 5 - "tools.py"
Cohesion: 0.11
Nodes (34): EventIn, get_recommendation(), ProposalIn, RecommendIn, RosterIn, CalHistoryIn, ConsultationsIn, CustomerProfileIn (+26 more)

### Community 6 - "test_f06_wire_payload.py"
Cohesion: 0.12
Nodes (11): _Fail, TestAIProvider, receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send() (+3 more)

### Community 7 - "versions.py"
Cohesion: 0.10
Nodes (23): _case_findings(), _replay(), ReplayUnavailable, run_gate(), test_activation_accepts_matching_gate_and_rejects_stale_dataset(), test_agent_security_code_is_not_replayed_from_record(), test_blocked_historical_response_without_exact_raw_is_not_reproducible(), test_both_exceptions_are_not_pass() (+15 more)

### Community 8 - "User"
Cohesion: 0.06
Nodes (72): CaseFix, fix_case(), get_request(), get_settings(), knowledge(), propose_settings(), retry_request(), SettingIn (+64 more)

### Community 9 - "Device"
Cohesion: 0.14
Nodes (20): _has(), keywords(), plan(), _switch_customer(), wants_draft(), _alias_rows(), choseong(), _cust_dict() (+12 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.10
Nodes (44): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+36 more)

### Community 11 - "ServiceReport"
Cohesion: 0.16
Nodes (12): _qc_query(), rebuild_all(), trusted(), prepare(), prepare_visit_tool(), PrepareVisitIn, _terminal(), RecordRegistration (+4 more)

### Community 12 - "models.py"
Cohesion: 0.06
Nodes (37): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+29 more)

### Community 13 - "ui.tsx"
Cohesion: 0.18
Nodes (20): Account(), save(), DirectRecords(), ROW_COLS, TYPES, DirectSourcePanel(), MC_STATUS, Box (+12 more)

### Community 14 - "test_ops_data.py"
Cohesion: 0.09
Nodes (14): device_source_check_csv(), check(), expected_map(), model_class(), detect_models(), test_model_token_not_substring(), test_admin_apply_now_direct_edit(), test_admin_user_management_ai_flag_and_password() (+6 more)

### Community 15 - "schedule_runtime.py"
Cohesion: 0.10
Nodes (37): planning_allowed(), planning_view(), event_visible(), apply(), canonical(), digest(), interval(), now() (+29 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.13
Nodes (29): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+21 more)

### Community 17 - "seed.py"
Cohesion: 0.25
Nodes (10): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+2 more)

### Community 18 - "UUID"
Cohesion: 0.20
Nodes (18): change_history_visible(), confirm_pending(), create_candidate(), existing_candidate(), get_event(), get_members(), history_visible(), normalized_department() (+10 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.12
Nodes (40): Analytics(), pct(), AttachmentCard(), Bubble(), EV_LABEL, Msg, ScheduleUndo(), TABS (+32 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (25): enqueue_due(), execute(), slot(), checkpoint(), checkpoint_data(), claim(), claim_and_process(), complete_in_tx() (+17 more)

### Community 21 - "User"
Cohesion: 0.12
Nodes (29): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record(), get_run() (+21 more)

### Community 22 - "re"
Cohesion: 0.09
Nodes (28): build_draft(), _sentences(), model_keys(), _tokens(), _closest(), extract(), Extraction, Line (+20 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.06
Nodes (45): correct(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage() (+37 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.12
Nodes (23): err(), load(), _read(), reject_pending(), RejectIn, approve(), batch_apply(), batch_preview() (+15 more)

### Community 26 - "api/practical.py"
Cohesion: 0.14
Nodes (26): jsonable(), create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask (+18 more)

### Community 27 - "context.py"
Cohesion: 0.12
Nodes (26): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+18 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.37
Nodes (13): clear_faults(), inject_fault(), _ai(), _assistant_count(), _db(), _expire(), _job(), test_crash_after_final_commit_not_reexecuted() (+5 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "test_f09_postgres_gate.py"
Cohesion: 0.44
Nodes (9): activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass(), test_pg_real_replay_savepoint_activation_and_rollback() (+1 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.18
Nodes (7): downgrade(), upgrade(), upgrade(), upgrade(), downgrade(), downgrade(), upgrade()

### Community 32 - "Import OCR Worker"
Cohesion: 0.13
Nodes (19): aggregate(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_cbr_statistics_exact(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated() (+11 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.16
Nodes (25): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), _authorization(), Change, confirm() (+17 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (33): Monitor(), act(), pct(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send() (+25 more)

### Community 35 - "versions.py"
Cohesion: 0.19
Nodes (15): activate(), active_config(), _case_signature(), ensure_baseline(), _evaluate_controls(), _evaluate_replay(), HarnessError, _registered_cases() (+7 more)

### Community 36 - "auth.py"
Cohesion: 0.14
Nodes (12): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+4 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (21): AggregateIn, execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context(), PublishIn (+13 more)

### Community 38 - "ChatSession"
Cohesion: 0.11
Nodes (19): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), _messages_since(), _open_record() (+11 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "ModelRequest"
Cohesion: 0.15
Nodes (9): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+1 more)

### Community 41 - "app/integration.py"
Cohesion: 0.07
Nodes (43): field_names(), required_fields(), _label_re(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel() (+35 more)

### Community 42 - "UUID"
Cohesion: 0.08
Nodes (46): call(), install(), run(), text(), tool_status(), _cid(), _new_activity(), test_activity_draft_from_chat_confirm_by_performer_only() (+38 more)

### Community 43 - "json"
Cohesion: 0.14
Nodes (19): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode() (+11 more)

### Community 44 - "Tests Package Init"
Cohesion: 0.08
Nodes (26): CustomerAlias, SalesLine, normalize_name(), display_aliases(), _drain(), equipment_site_names(), force_finalize(), holds() (+18 more)

### Community 45 - "err"
Cohesion: 0.11
Nodes (26): planning(), PlanningIn, save_planning(), add_members(), _apply(), create_event(), delete_event(), _e() (+18 more)

### Community 46 - "config.py"
Cohesion: 0.15
Nodes (15): change_password(), create_user(), _dict(), list_users(), PasswordIn, patch_user(), reset_password(), _temp_password() (+7 more)

### Community 47 - "work_tools.py"
Cohesion: 0.11
Nodes (19): SettingsPatch, ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, DraftMasterChangeIn, get_activity_kpi(), link_record_material(), LinkMaterialIn (+11 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.19
Nodes (10): EventRef, period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates(), test_kst_relative_and_week() (+2 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 52 - "cbr_tools.py"
Cohesion: 0.14
Nodes (11): case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities(), remember_cases(), search_failure_cases() (+3 more)

### Community 53 - "Org"
Cohesion: 0.22
Nodes (12): add_synonym(), classify_symptom(), ensure_dictionary(), symptom_dict(), Org, SymptomCode, SymptomCodeHistory, bindings() (+4 more)

### Community 54 - "gen_synthetic.py"
Cohesion: 0.20
Nodes (9): _degrade(), _fields(), _font(), _header(), main(), _page_canvas(), render_pages(), render_text_pdf() (+1 more)

### Community 55 - "FailureCase"
Cohesion: 0.20
Nodes (12): failures(), _case_query(), case_rows(), dictionary_version(), excluded_counts(), guidelines_for(), _last_checked(), _recompute_recurrence() (+4 more)

### Community 56 - "test_direct_agent.py"
Cohesion: 0.15
Nodes (18): _call(), _gemini_script(), _last_assistant(), _last_tool(), test_ai_registers_new_device_when_user_asks(), s1(), s2(), s3() (+10 more)

### Community 57 - "ocr.py"
Cohesion: 0.21
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.10
Nodes (21): gen(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+13 more)

### Community 59 - "run_chat"
Cohesion: 0.15
Nodes (8): detect(), run_chat(), test_all_staff_ai_and_no_rule_engine(), _last_block(), test_symptom_report_is_not_a_master_change(), test_detect_target_between_schedule_and_verb(), test_session_delete_hides_everywhere_but_preserves_source(), test_work_record_status_follows_corrected_version()

### Community 60 - "TeamEvent"
Cohesion: 0.29
Nodes (10): dashboard_changes(), fingerprint(), apply(), move(), run_for(), schedule(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked() (+2 more)

### Community 61 - "err"
Cohesion: 0.10
Nodes (37): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+29 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_practical_personal.py"
Cohesion: 0.27
Nodes (16): today(), PersonalBriefing, test_create_planning_atomic_and_read_linked_task(), create(), enqueue_for(), event(), link(), patch() (+8 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.18
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.12
Nodes (8): DistanceProvider, Location, LocationProvider, rank_candidates(), RoutesMatrixProvider, straight_line(), StraightLineProvider, locate()

### Community 66 - "ImportBatch"
Cohesion: 0.33
Nodes (6): attach(), finish_batch(), register_file(), upload(), ImportBatch, folder_register()

### Community 67 - "app/cbr.py"
Cohesion: 0.12
Nodes (19): _apply_revisions(), classify_outcome(), error_code_of(), extract_guidelines(), is_routine(), parts_of(), rank_actions(), rebuild_device() (+11 more)

### Community 68 - "websearch.py"
Cohesion: 0.10
Nodes (14): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider(), injection_flags(), MockSearchProvider, run_web_search(), sanitize() (+6 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "parse_uuid"
Cohesion: 0.20
Nodes (12): attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn, session_attachments_evidence() (+4 more)

### Community 71 - "test_c03_cbr_tool.py"
Cohesion: 0.21
Nodes (11): execute(), fuzzy_customers(), _subseq(), test_material_lot_link_reuses_material_and_respects_scope(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication() (+3 more)

### Community 72 - "get_settings"
Cohesion: 0.12
Nodes (21): _ai_models(), get_settings(), Settings, payload_budgets(), status(), enabled(), option(), user_allowed() (+13 more)

### Community 73 - "handler"
Cohesion: 0.13
Nodes (10): _anthropic_sse(), handler(), test_call_timeout_moves_to_next_model(), test_claude_direct_tool_loop_and_web_search(), handler(), test_quota_429_waits_and_retries_once(), test_streaming_tool_calls_and_live_text(), handler() (+2 more)

### Community 74 - "seed.py"
Cohesion: 0.26
Nodes (9): EquipmentModel, approve_verified(), base(), copy_to_data_import(), log(), main(), reset(), revalidate() (+1 more)

### Community 75 - "api/direct_records.py"
Cohesion: 0.33
Nodes (4): eligible(), register(), RegisterIn, serialize()

### Community 76 - "find_inventory_models"
Cohesion: 0.19
Nodes (10): lookup(), _active_org_devices(), category_matches(), find_inventory_models(), model_identity(), model_index(), numeric_model_name(), OrgDeviceSearchIn (+2 more)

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

### Community 82 - "test_a27_optimize.py"
Cohesion: 0.30
Nodes (10): approve(), draft(), event(), metadata(), rec(), site(), test_deadline_prevents_swap_and_forbidden_scope(), test_rule_change_issues_and_briefing() (+2 more)

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "worker.py"
Cohesion: 0.25
Nodes (8): register_uploaded_document(), claim(), _fail(), _log(), process(), _renew(), run(), JobLog

### Community 86 - "test_grounding_distance.py"
Cohesion: 0.29
Nodes (8): locs(), rank(), response(), test_all_candidates_before_sort(), test_grounding_exact_wire(), handler(), test_grounding_reject(), test_route_matrix_indices_and_missing()

### Community 87 - "storage.py"
Cohesion: 0.23
Nodes (8): backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage, test_worker_resume_after_interruption()

### Community 88 - "conftest.py"
Cohesion: 0.24
Nodes (6): admin(), client_for(), staff_a(), staff_b(), test_attachment_in_history_and_ocr_text_readable(), handler()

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

### Community 98 - "monitor.py"
Cohesion: 0.15
Nodes (17): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+9 more)

### Community 99 - "sqlalchemy_dialects"
Cohesion: 0.15
Nodes (4): upgrade(), upgrade(), upgrade(), upgrade()

### Community 100 - "test_a27_batch.py"
Cohesion: 0.35
Nodes (10): AuditLog, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals(), test_batch_stale_protection_and_atomic_rollback() (+2 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "sqlalchemy_dialects_postgresql"
Cohesion: 0.27
Nodes (7): downgrade(), fk(), stamp(), upgrade(), downgrade(), fk(), upgrade()

### Community 104 - "threading"
Cohesion: 0.25
Nodes (6): release_dead_local_locks(), start_background_loop(), lifespan(), start_background(), prog(), work()

### Community 105 - "h01.py"
Cohesion: 0.29
Nodes (3): new_task(), put_task(), resume_choice()

### Community 106 - "0015_practical_personal.py"
Cohesion: 0.53
Nodes (5): downgrade(), fk(), ident(), stamp(), upgrade()

### Community 108 - "json"
Cohesion: 0.09
Nodes (15): main(), start(), main(), client(), main(), one_chat(), pct(), client() (+7 more)

### Community 109 - "services"
Cohesion: 0.33
Nodes (5): name, services, volumes, originals, pgdata

### Community 110 - "environment"
Cohesion: 0.40
Nodes (6): environment, DATA_IMPORT_DIR, DATABASE_URL, FIXTURES_DIR, STORAGE_DIR, environment

### Community 112 - "test_c12_direct_master.py"
Cohesion: 0.53
Nodes (4): _draft(), test_same_name_customer_needs_confirmation_and_region(), test_staff_creates_customer_and_device_directly(), test_update_still_requires_admin_and_scope_enforced()

### Community 114 - "0018_roles_materials_activities.py"
Cohesion: 0.60
Nodes (4): downgrade(), fk(), ts(), upgrade()

### Community 115 - "environment"
Cohesion: 0.40
Nodes (5): environment, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ

### Community 116 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

## Knowledge Gaps
- **29 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `test_h01_s014.py`, `schedule_chat.py`, `runtime.py`, `allowed_customer_ids`, `tools.py`, `RecordCandidate`, `models.py`, `test_ops_data.py`, `schedule_runtime.py`, `api/candidates.py`, `UUID`, `jobs.py`, `User`, `schedule_opt.py`, `api/practical.py`, `context.py`, `test_f09_postgres_gate.py`, `Import OCR Worker`, `schedule_mutations.py`, `auth.py`, `orchestrator.py`, `claims.py`, `UUID`, `Tests Package Init`, `err`, `config.py`, `Org`, `FailureCase`, `test_direct_agent.py`, `TeamEvent`, `err`, `test_practical_personal.py`, `ImportBatch`, `parse_uuid`, `test_c03_cbr_tool.py`, `get_settings`, `seed.py`, `test_a27_optimize.py`, `test_grounding_distance.py`, `monitor.py`, `UserCustomerScope`?**
  _High betweenness centrality (0.085) - this node is a cross-community bridge._
- **Are the 119 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 119 INFERRED edges - model-reasoned connections that need verification._
- **Should `schedule_chat.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1383399209486166 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `test_h01_s014.py`, `env.py`, `runtime.py`, `allowed_customer_ids`, `tools.py`, `test_f06_wire_payload.py`, `User`, `models.py`, `test_ops_data.py`, `schedule_runtime.py`, `seed.py`, `jobs.py`, `re`, `context.py`, `End-to-End Browser Tests`, `Import OCR Worker`, `versions.py`, `auth.py`, `ModelRequest`, `UUID`, `Tests Package Init`, `config.py`, `gen_synthetic.py`, `test_direct_agent.py`, `ocr.py`, `direct_agent.py`, `run_chat`, `TeamEvent`, `test_practical_personal.py`, `gemini_grounding.py`, `ImportBatch`, `websearch.py`, `seed.py`, `json`, `worker.py`, `_test_ai_setup`, `test_grounding_distance.py`, `storage.py`, `test_a27_batch.py`, `threading`, `json`, `UserCustomerScope`?**
  _High betweenness centrality (0.057) - this node is a cross-community bridge._
- **Are the 58 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 58 INFERRED edges - model-reasoned connections that need verification._
- **Should `runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11428571428571428 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `Device` to `test_h01_s014.py`, `allowed_customer_ids`, `tools.py`, `User`, `RecordCandidate`, `ServiceReport`, `models.py`, `test_ops_data.py`, `schedule_runtime.py`, `api/candidates.py`, `UUID`, `re`, `schedule_opt.py`, `api/practical.py`, `context.py`, `Import OCR Worker`, `schedule_mutations.py`, `ChatSession`, `app/integration.py`, `UUID`, `Tests Package Init`, `err`, `work_tools.py`, `cbr_tools.py`, `Org`, `FailureCase`, `test_direct_agent.py`, `run_chat`, `TeamEvent`, `err`, `app/cbr.py`, `websearch.py`, `test_c03_cbr_tool.py`, `seed.py`, `test_a27_optimize.py`, `h01.py`, `UserCustomerScope`, `test_c12_direct_master.py`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._