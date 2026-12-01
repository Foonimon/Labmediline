# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 271 files · ~267,428 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2939 nodes · 10900 edges · 130 communities (108 shown, 22 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 845 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8bf4197d`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- app/direct_records.py
- memory_delivery.py
- models.py
- runtime.py
- app/cbr.py
- tools.py
- api/cbr.py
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
- gemini_native.py
- Tests Package Init
- err
- create_user
- work_tools.py
- clean_master.py
- test_schedule_contract_isolated.py
- package.json
- test_ai.py
- cbr_tools.py
- get_settings
- record_findings
- conftest.py
- test_ai_registers_new_device_when_user_asks
- storage.py
- direct_agent.py
- config.py
- TeamEvent
- err
- compilerOptions
- test_practical_personal.py
- gemini_grounding.py
- test_grounding_distance.py
- User
- qa_n10_upgrade.py
- websearch.py
- run_e2e.cjs
- parse_uuid
- test_direct_agent.py
- get_settings
- json
- seed.py
- db.py
- test_f06_wire_payload.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- get_provider
- deploy
- handler
- _test_ai_setup
- test_grounding_distance.py
- detect_models
- audit_service_reports.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- test_a27_optimize.py
- api
- web
- db
- a29-browser.cjs
- useMe
- qa_gemini_planner_live.py
- run_chat
- test_release_gate.py
- worker
- deploy
- agent_calendar.py
- h01.py
- test_f06_context_guard.py
- ApplyScheduleIn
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
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `run()` --calls--> `clear()`  [EXTRACTED]
  backend/app/harness/direct_agent.py → backend/app/harness/live.py
- `run()` --calls--> `set_text()`  [EXTRACTED]
  backend/app/harness/direct_agent.py → backend/app/harness/live.py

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
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`

## Communities (130 total, 22 thin omitted)

### Community 0 - "app/direct_records.py"
Cohesion: 0.10
Nodes (26): eligible(), register(), RegisterIn, fail(), owned_document(), register(), dt(), number() (+18 more)

### Community 1 - "memory_delivery.py"
Cohesion: 0.43
Nodes (4): _memory(), deliver(), sweep(), Outbox

### Community 2 - "models.py"
Cohesion: 0.09
Nodes (22): knowledge(), extract_guidelines(), Base, ActionGuideline, AgentMemory, Consultation, created(), EquipmentModel (+14 more)

### Community 3 - "runtime.py"
Cohesion: 0.09
Nodes (26): new_trace(), remember_cases(), _assistant(), cancel(), _cancelled(), _direct_agent(), _direct_failure_reply(), _event() (+18 more)

### Community 4 - "app/cbr.py"
Cohesion: 0.16
Nodes (15): _case_query(), classify_outcome(), error_code_of(), excluded_counts(), guidelines_for(), is_routine(), _last_checked(), rank_actions() (+7 more)

### Community 5 - "tools.py"
Cohesion: 0.11
Nodes (34): jsonable(), trusted(), EventIn, ProposalIn, RecommendIn, RosterIn, CalHistoryIn, ConsultationsIn (+26 more)

### Community 6 - "api/cbr.py"
Cohesion: 0.15
Nodes (13): CaseFix, failures(), fix_case(), get_settings(), propose_settings(), SettingIn, SynIn, _apply_revisions() (+5 more)

### Community 7 - "versions.py"
Cohesion: 0.11
Nodes (22): _replay(), ReplayUnavailable, run_gate(), test_activation_accepts_matching_gate_and_rejects_stale_dataset(), test_agent_security_code_is_not_replayed_from_record(), test_blocked_historical_response_without_exact_raw_is_not_reproducible(), test_both_exceptions_are_not_pass(), test_both_miss_expected_is_not_pass() (+14 more)

### Community 8 - "allowed_customer_ids"
Cohesion: 0.13
Nodes (35): get_request(), tools(), Paging, parse_uuid(), records(), list_documents(), file_rows(), status() (+27 more)

### Community 9 - "identify.py"
Cohesion: 0.17
Nodes (15): _has(), keywords(), plan(), _switch_customer(), wants_draft(), _alias_rows(), choseong(), _cust_dict() (+7 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.14
Nodes (32): approve_verified(), approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates() (+24 more)

### Community 11 - "api/master_changes.py"
Cohesion: 0.13
Nodes (21): _code(), draft_master_change(), make(), submit_master_change(), _summary(), apply(), _clean(), _cur_value() (+13 more)

### Community 12 - "parse_uuid"
Cohesion: 0.08
Nodes (26): activity_dict(), activity_kpi(), _activity_visible(), flagged_activities(), grant_role(), list_activities(), list_roles(), _note_dict() (+18 more)

### Community 13 - "ui.tsx"
Cohesion: 0.18
Nodes (20): Account(), save(), DirectRecords(), ROW_COLS, TYPES, DirectSourcePanel(), MC_STATUS, Box (+12 more)

### Community 14 - "schedule_optimize.py"
Cohesion: 0.22
Nodes (18): all_owned_events(), applicable(), check_visit(), eligible_swap(), forbidden(), linked_task(), move_guard(), occupied_parts() (+10 more)

### Community 15 - "schedule_optimize.py"
Cohesion: 0.23
Nodes (14): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+6 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.14
Nodes (25): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+17 more)

### Community 17 - "seed.py"
Cohesion: 0.08
Nodes (28): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+20 more)

### Community 18 - "schedule_runtime.py"
Cohesion: 0.14
Nodes (25): get_members(), normalized_department(), roster(), state(), confirm(), destination_conflict(), direct_request(), fingerprint() (+17 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.12
Nodes (40): Analytics(), pct(), AttachmentCard(), Bubble(), EV_LABEL, Msg, ScheduleUndo(), TABS (+32 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (21): enqueue_due(), ensure_setting(), execute(), setting(), slot(), checkpoint_data(), claim(), enqueue() (+13 more)

### Community 21 - "User"
Cohesion: 0.13
Nodes (30): row(), add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record() (+22 more)

### Community 22 - "extract.py"
Cohesion: 0.09
Nodes (29): build_draft(), _sentences(), model_keys(), learn_alias(), _tokens(), _closest(), extract(), Extraction (+21 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.06
Nodes (45): correct(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage() (+37 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.16
Nodes (17): approve(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview, draft(), get_planning() (+9 more)

### Community 26 - "api/practical.py"
Cohesion: 0.11
Nodes (27): overview(), setting_dict(), create_task(), CreateTask, fail(), get_task(), history(), link_task() (+19 more)

### Community 27 - "context.py"
Cohesion: 0.11
Nodes (28): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+20 more)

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
Nodes (21): aggregate(), resolve_equipment_model(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_cbr_statistics_exact(), test_combined_action_not_attributed() (+13 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.14
Nodes (28): confirm_pending(), acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), _authorization(), Change (+20 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (33): Monitor(), act(), pct(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send() (+25 more)

### Community 35 - "versions.py"
Cohesion: 0.13
Nodes (26): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+18 more)

### Community 36 - "auth.py"
Cohesion: 0.14
Nodes (12): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+4 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (23): AggregateIn, analyze(), _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state() (+15 more)

### Community 38 - "ChatSession"
Cohesion: 0.11
Nodes (20): session_settings(), AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema() (+12 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "ModelRequest"
Cohesion: 0.13
Nodes (9): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+1 more)

### Community 41 - "app/integration.py"
Cohesion: 0.09
Nodes (31): field_names(), required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping() (+23 more)

### Community 42 - "UUID"
Cohesion: 0.06
Nodes (58): execute(), call(), install(), run(), text(), tool_status(), _cid(), _new_activity() (+50 more)

### Community 43 - "gemini_native.py"
Cohesion: 0.20
Nodes (8): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), fault(), corrupt_once()

### Community 44 - "Tests Package Init"
Cohesion: 0.06
Nodes (33): check(), expected_map(), model_class(), CustomerAlias, SalesLine, display_forms(), normalize_name(), display_aliases() (+25 more)

### Community 45 - "err"
Cohesion: 0.12
Nodes (24): retry_request(), planning(), PlanningIn, save_planning(), add_members(), _apply(), create_event(), delete_event() (+16 more)

### Community 46 - "create_user"
Cohesion: 0.29
Nodes (9): change_password(), create_user(), _dict(), list_users(), PasswordIn, reset_password(), _temp_password(), UserIn (+1 more)

### Community 47 - "work_tools.py"
Cohesion: 0.12
Nodes (19): get_recommendation(), get_session_attachments(), _out(), ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, DraftMasterChangeIn, get_activity_kpi() (+11 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.17
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "test_ai.py"
Cohesion: 0.15
Nodes (10): _test_ai(), gen(), clear(), get_text(), set_text(), allowed_users(), available_for(), fallback_for() (+2 more)

### Community 52 - "cbr_tools.py"
Cohesion: 0.10
Nodes (21): parts_of(), _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities() (+13 more)

### Community 53 - "get_settings"
Cohesion: 0.16
Nodes (11): Agent, Org, UserCustomerScope, hash_password(), main(), main(), init(), log() (+3 more)

### Community 54 - "record_findings"
Cohesion: 0.31
Nodes (7): record_findings(), cust_findings(), dev_findings(), in_batch_dup(), serial_corruption(), _today(), Finding

### Community 55 - "conftest.py"
Cohesion: 0.43
Nodes (5): admin(), client_for(), staff_a(), staff_b(), fixture()

### Community 56 - "test_ai_registers_new_device_when_user_asks"
Cohesion: 0.19
Nodes (15): _call(), _gemini_script(), _last_tool(), test_ai_registers_new_device_when_user_asks(), s1(), s2(), s3(), test_gemini_direct_uses_db_tools_and_general_knowledge() (+7 more)

### Community 57 - "storage.py"
Cohesion: 0.12
Nodes (10): backend(), derived_dir(), LocalStorage, original_path(), originals_key(), save_original(), sha256_bytes(), StorageBackend (+2 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.11
Nodes (18): AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec(), _gemini() (+10 more)

### Community 59 - "config.py"
Cohesion: 0.12
Nodes (15): Settings, _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess() (+7 more)

### Community 60 - "TeamEvent"
Cohesion: 0.17
Nodes (13): TeamEvent, TeamMember, assignees(), test_create_other_assignee_planning_is_rolled_back(), apply(), move(), run_for(), schedule() (+5 more)

### Community 61 - "err"
Cohesion: 0.17
Nodes (20): err(), _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit() (+12 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_practical_personal.py"
Cohesion: 0.16
Nodes (20): PersonalBriefing, WorkJob, path(), test_create_planning_atomic_and_read_linked_task(), test_unknown_legacy_and_stale_editor(), send(), create(), enqueue_for() (+12 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.18
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.16
Nodes (9): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate(), rank() (+1 more)

### Community 66 - "User"
Cohesion: 0.10
Nodes (29): batch_detail(), _doc_dict(), document_detail(), _get_doc(), _get_doc_any_role(), list_batches(), original(), page_image() (+21 more)

### Community 67 - "qa_n10_upgrade.py"
Cohesion: 0.20
Nodes (13): add_synonym(), symptoms(), classify_symptom(), dictionary_version(), ensure_dictionary(), symptom_dict(), SymptomCode, SymptomCodeHistory (+5 more)

### Community 68 - "websearch.py"
Cohesion: 0.17
Nodes (9): build_query(), conflicts_with_internal(), injection_flags(), run_web_search(), sanitize(), tier_of(), WebSearchOutcome, WebSearchRequest (+1 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "parse_uuid"
Cohesion: 0.24
Nodes (8): attachment_preview(), attachment_status(), auto_retype_from_message(), retype(), _retype(), session_attachments_evidence(), _status(), uuid_of()

### Community 71 - "test_direct_agent.py"
Cohesion: 0.15
Nodes (10): _anthropic_sse(), claude_on(), gemini_on(), _last_assistant(), test_all_staff_ai_and_no_rule_engine(), test_call_timeout_moves_to_next_model(), test_claude_direct_tool_loop_and_web_search(), handler() (+2 more)

### Community 72 - "get_settings"
Cohesion: 0.14
Nodes (18): _ai_models(), get_settings(), claim(), _fail(), _log(), process(), _renew(), run() (+10 more)

### Community 73 - "json"
Cohesion: 0.37
Nodes (10): anthropic_body(), encode(), evidence_json(), _exact_json(), gemini_messages(), history(), PayloadError, _read_json_prefix() (+2 more)

### Community 74 - "seed.py"
Cohesion: 0.24
Nodes (9): approve_verified(), base(), copy_to_data_import(), folder_register(), log(), main(), reset(), revalidate() (+1 more)

### Community 75 - "db.py"
Cohesion: 0.08
Nodes (19): attach(), guess_type(), RetypeIn, type_from_text(), finish_batch(), register_file(), upload(), _folder() (+11 more)

### Community 76 - "test_f06_wire_payload.py"
Cohesion: 0.12
Nodes (11): _Fail, TestAIProvider, receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send() (+3 more)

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
Cohesion: 0.28
Nodes (7): seal(), backup(), _compose(), _counts(), _sha(), verify(), generate()

### Community 82 - "get_provider"
Cohesion: 0.16
Nodes (6): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider, test_live_disabled_even_with_settings()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "handler"
Cohesion: 0.17
Nodes (8): handler(), test_attachment_in_history_and_ocr_text_readable(), handler(), test_quota_429_waits_and_retries_once(), test_streaming_tool_calls_and_live_text(), handler(), sse(), test_unbacked_registration_claim_is_sent_back_to_model()

### Community 86 - "test_grounding_distance.py"
Cohesion: 0.31
Nodes (6): locs(), response(), test_grounding_exact_wire(), handler(), test_grounding_reject(), test_route_matrix_indices_and_missing()

### Community 87 - "detect_models"
Cohesion: 0.14
Nodes (13): lookup(), detect_models(), _active_org_devices(), category_matches(), find_inventory_models(), model_identity(), model_index(), numeric_model_name() (+5 more)

### Community 88 - "audit_service_reports.py"
Cohesion: 0.16
Nodes (7): audit_org(), main(), _n(), main(), test_audit_read_only_counts_only(), is_server_ready(), main()

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "test_a27_optimize.py"
Cohesion: 0.17
Nodes (18): AuditLog, CustomerNote, apply(), current(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals(), test_batch_stale_protection_and_atomic_rollback() (+10 more)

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
Cohesion: 0.50
Nodes (6): ensure(), isolation(), load_proof(), main(), authorize(), domain_snapshot()

### Community 99 - "run_chat"
Cohesion: 0.19
Nodes (6): detect(), run_chat(), _last_block(), test_symptom_report_is_not_a_master_change(), test_detect_target_between_schedule_and_verb(), test_session_delete_hides_everywhere_but_preserves_source()

### Community 100 - "test_release_gate.py"
Cohesion: 0.25
Nodes (3): test_required_retrieval_answer_set_zero_missing(), test_verify_flag_without_value_change(), test_work_record_status_follows_corrected_version()

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "agent_calendar.py"
Cohesion: 0.13
Nodes (24): change_history_visible(), create_candidate(), existing_candidate(), get_event(), history_visible(), plan_rows(), proposal_message(), propose() (+16 more)

### Community 104 - "h01.py"
Cohesion: 0.29
Nodes (3): new_task(), put_task(), resume_choice()

### Community 105 - "test_f06_context_guard.py"
Cohesion: 0.29
Nodes (3): assert_quarantined(), force_compact(), block()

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
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `app/direct_records.py`, `memory_delivery.py`, `models.py`, `runtime.py`, `tools.py`, `api/cbr.py`, `allowed_customer_ids`, `RecordCandidate`, `api/master_changes.py`, `parse_uuid`, `schedule_optimize.py`, `api/candidates.py`, `seed.py`, `schedule_runtime.py`, `jobs.py`, `User`, `schedule_opt.py`, `api/practical.py`, `context.py`, `test_f09_postgres_gate.py`, `Import OCR Worker`, `schedule_mutations.py`, `versions.py`, `auth.py`, `orchestrator.py`, `claims.py`, `UUID`, `Tests Package Init`, `err`, `create_user`, `test_ai.py`, `get_settings`, `TeamEvent`, `err`, `test_practical_personal.py`, `qa_n10_upgrade.py`, `parse_uuid`, `test_direct_agent.py`, `get_settings`, `seed.py`, `db.py`, `test_grounding_distance.py`, `test_a27_optimize.py`, `qa_gemini_planner_live.py`, `test_release_gate.py`, `agent_calendar.py`, `test_f06_context_guard.py`?**
  _High betweenness centrality (0.090) - this node is a cross-community bridge._
- **Are the 120 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 120 INFERRED edges - model-reasoned connections that need verification._
- **Should `app/direct_records.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1039136302294197 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `runtime.py`, `tools.py`, `parse_uuid`, `schedule_optimize.py`, `seed.py`, `jobs.py`, `api/practical.py`, `context.py`, `End-to-End Browser Tests`, `Import OCR Worker`, `versions.py`, `auth.py`, `ModelRequest`, `UUID`, `Tests Package Init`, `create_user`, `test_ai.py`, `get_settings`, `storage.py`, `direct_agent.py`, `config.py`, `TeamEvent`, `test_practical_personal.py`, `gemini_grounding.py`, `websearch.py`, `test_direct_agent.py`, `seed.py`, `db.py`, `test_f06_wire_payload.py`, `json`, `get_provider`, `_test_ai_setup`, `test_grounding_distance.py`, `audit_service_reports.py`, `qa_gemini_planner_live.py`, `env.py`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._
- **Are the 59 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 59 INFERRED edges - model-reasoned connections that need verification._
- **Should `models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09243697478991597 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `allowed_customer_ids` to `app/direct_records.py`, `models.py`, `app/cbr.py`, `tools.py`, `api/cbr.py`, `identify.py`, `RecordCandidate`, `api/master_changes.py`, `parse_uuid`, `schedule_optimize.py`, `schedule_optimize.py`, `api/candidates.py`, `seed.py`, `schedule_runtime.py`, `jobs.py`, `extract.py`, `schedule_opt.py`, `context.py`, `Import OCR Worker`, `schedule_mutations.py`, `ChatSession`, `app/integration.py`, `UUID`, `Tests Package Init`, `err`, `work_tools.py`, `cbr_tools.py`, `get_settings`, `TeamEvent`, `err`, `qa_n10_upgrade.py`, `websearch.py`, `test_direct_agent.py`, `seed.py`, `db.py`, `test_a27_optimize.py`, `qa_gemini_planner_live.py`, `run_chat`, `agent_calendar.py`, `h01.py`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._