# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 269 files · ~264,390 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2918 nodes · 10828 edges · 126 communities (107 shown, 19 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 879 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `def01f12`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_a33_work_tools.py
- Document
- models.py
- runtime.py
- app/cbr.py
- tools.py
- err
- versions.py
- allowed_customer_ids
- re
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
- rules.py
- Shell.tsx
- errMsg
- schedule_opt.py
- db.py
- ChatSession
- End-to-End Browser Tests
- dashboard/page.tsx
- test_practical_personal.py
- sqlalchemy
- Import OCR Worker
- schedule_mutations.py
- useToast
- test_wp01_scope_history.py
- Message
- orchestrator.py
- get_provider
- claims.py
- ModelRequest
- Document
- test_0018_practice.py
- gemini_native.py
- Tests Package Init
- err
- RoutesMatrixProvider
- work_tools.py
- schedule_chat.py
- test_schedule_contract_isolated.py
- package.json
- gemini_grounding.py
- cbr_tools.py
- get_settings
- pathlib
- conftest.py
- test_direct_agent.py
- ocr.py
- direct_agent.py
- test_ai.py
- test_a33_schedule_mutations.py
- Org
- compilerOptions
- db.py
- websearch.py
- test_grounding_distance.py
- User
- hashlib
- harness/practical.py
- run_e2e.cjs
- parse_uuid
- _test_ai_setup
- available_for
- json
- LocalStorage
- agent_for
- test_f06_wire_payload.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- EventPlanning
- GeminiGrounding
- deploy
- app/__init__.py
- test_release_gate.py
- audit
- test_c03_cbr_tool.py
- json
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- harness/personal.py
- api
- web
- db
- a29-browser.cjs
- useMe
- memory_delivery.py
- test_master_combined.py
- reviewer.py
- worker
- deploy
- UUID
- h01.py
- ApplyScheduleIn
- services
- environment
- environment
- tunnel
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 276 edges
2. `get_settings()` - 137 edges
3. `Customer` - 123 edges
4. `err()` - 115 edges
5. `audit()` - 110 edges
6. `Device` - 108 edges
7. `allowed_customer_ids()` - 102 edges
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
- `test_admin_user_management_ai_flag_and_password()` --calls--> `get_settings()`  [EXTRACTED]
  backend/tests/test_ops_data.py → backend/app/config.py
- `_out()` --calls--> `base()`  [INFERRED]
  backend/app/harness/cbr_tools.py → backend/app/harness/practical.py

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
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`

## Communities (126 total, 19 thin omitted)

### Community 0 - "test_a33_work_tools.py"
Cohesion: 0.35
Nodes (13): call(), tool_status(), block(), _done(), _drafts(), _email(), install(), run() (+5 more)

### Community 1 - "Document"
Cohesion: 0.08
Nodes (37): field_names(), required_fields(), device_customer_at(), apply_mapping(), _attrs(), col_letter(), create_label_candidate(), create_row_candidate() (+29 more)

### Community 2 - "models.py"
Cohesion: 0.07
Nodes (33): Base, task_for(), approve_record(), CaseRevision, Consultation, created(), CustomerNameHistory, DeviceEvent (+25 more)

### Community 3 - "runtime.py"
Cohesion: 0.12
Nodes (21): remember_cases(), _assistant(), cancel(), _cancelled(), _direct_agent(), _direct_failure_reply(), _event(), execute_run() (+13 more)

### Community 4 - "app/cbr.py"
Cohesion: 0.09
Nodes (40): failures(), aggregate(), _apply_revisions(), _case_query(), case_rows(), classify_outcome(), classify_symptom(), dictionary_version() (+32 more)

### Community 5 - "tools.py"
Cohesion: 0.09
Nodes (41): get_recommendation(), lookup(), _active_org_devices(), CalHistoryIn, category_matches(), ConsultationsIn, CustomerProfileIn, _device_checked() (+33 more)

### Community 6 - "err"
Cohesion: 0.14
Nodes (17): err(), _folder(), activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job() (+9 more)

### Community 7 - "versions.py"
Cohesion: 0.07
Nodes (46): activate(), active_config(), _case_signature(), ensure_baseline(), _evaluate_controls(), _evaluate_replay(), HarnessError, _registered_cases() (+38 more)

### Community 8 - "allowed_customer_ids"
Cohesion: 0.13
Nodes (32): add_note(), cal(), _check_customer(), customer_detail(), customers(), dashboard(), del_note(), device_source_check_csv() (+24 more)

### Community 9 - "re"
Cohesion: 0.07
Nodes (41): build_draft(), _sentences(), detect_models(), _has(), keywords(), model_keys(), plan(), _switch_customer() (+33 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.14
Nodes (33): new_trace(), approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates() (+25 more)

### Community 11 - "api/master_changes.py"
Cohesion: 0.09
Nodes (37): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+29 more)

### Community 12 - "parse_uuid"
Cohesion: 0.12
Nodes (20): _get_doc_any_role(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+12 more)

### Community 13 - "ui.tsx"
Cohesion: 0.18
Nodes (20): Account(), save(), DirectRecords(), ROW_COLS, TYPES, DirectSourcePanel(), MC_STATUS, Box (+12 more)

### Community 14 - "schedule_optimize.py"
Cohesion: 0.20
Nodes (20): approve(), draft(), note_for(), all_owned_events(), applicable(), check_visit(), forbidden(), issues() (+12 more)

### Community 15 - "schedule_optimize.py"
Cohesion: 0.26
Nodes (12): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+4 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.14
Nodes (26): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+18 more)

### Community 17 - "seed.py"
Cohesion: 0.12
Nodes (19): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+11 more)

### Community 18 - "schedule_runtime.py"
Cohesion: 0.18
Nodes (23): confirm_pending(), get_members(), normalized_department(), roster(), confirm(), receipt_message(), calendar_lock(), confirm() (+15 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.12
Nodes (40): Analytics(), pct(), AttachmentCard(), Bubble(), EV_LABEL, Msg, ScheduleUndo(), TABS (+32 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (26): enqueue_due(), execute(), slot(), checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch() (+18 more)

### Community 21 - "User"
Cohesion: 0.10
Nodes (25): register(), RegisterIn, add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session() (+17 more)

### Community 22 - "rules.py"
Cohesion: 0.23
Nodes (6): flag(), parse_decimal(), _dnorm(), _hflag(), _num_tokens(), run_rules()

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.06
Nodes (45): correct(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage() (+37 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.15
Nodes (17): jsonable(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview, get_planning(), list_rules() (+9 more)

### Community 26 - "db.py"
Cohesion: 0.08
Nodes (25): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+17 more)

### Community 27 - "ChatSession"
Cohesion: 0.13
Nodes (24): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+16 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.37
Nodes (13): clear_faults(), inject_fault(), _ai(), _assistant_count(), _db(), _expire(), _job(), test_crash_after_final_commit_not_reexecuted() (+5 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "test_practical_personal.py"
Cohesion: 0.19
Nodes (19): today(), claim_and_process(), drain(), path(), test_create_planning_atomic_and_read_linked_task(), test_unknown_legacy_and_stale_editor(), create(), enqueue_for() (+11 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (30): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+22 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.18
Nodes (10): _db(), test_case_revision_preserves_original(), test_corrupt_pdf_failed_not_fabricated(), test_login_lockout_and_public_config(), test_master_first_unlinked_preserved(), test_missing_outcome_is_unknown_and_no_followup_unknown(), test_numeric_mismatch_blocks_approval(), test_regression_registration() (+2 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.18
Nodes (23): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), _authorization(), Change, _customer() (+15 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (33): Monitor(), act(), pct(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send() (+25 more)

### Community 35 - "test_wp01_scope_history.py"
Cohesion: 0.57
Nodes (5): _ask_devices(), _email(), _staff_id(), test_ai_answer_hidden_after_scope_revoked(), test_ai_answer_still_visible_when_other_scope_changes()

### Community 36 - "Message"
Cohesion: 0.11
Nodes (18): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+10 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (22): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context() (+14 more)

### Community 38 - "get_provider"
Cohesion: 0.17
Nodes (5): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "ModelRequest"
Cohesion: 0.14
Nodes (11): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), default_provider(), generate() (+3 more)

### Community 41 - "Document"
Cohesion: 0.10
Nodes (27): backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage, claim() (+19 more)

### Community 42 - "test_0018_practice.py"
Cohesion: 0.19
Nodes (15): install(), run(), text(), _cid(), _new_activity(), test_activity_draft_from_chat_confirm_by_performer_only(), test_activity_kpi_counts_confirmed_only_and_null_time_not_zero(), test_ai_review_off_by_default_keeps_pending() (+7 more)

### Community 43 - "gemini_native.py"
Cohesion: 0.18
Nodes (8): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), fault(), corrupt_once()

### Community 44 - "Tests Package Init"
Cohesion: 0.07
Nodes (30): CustomerAlias, SalesLine, normalize_name(), display_aliases(), _drain(), force_finalize(), holds(), register_aliases() (+22 more)

### Community 45 - "err"
Cohesion: 0.16
Nodes (17): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+9 more)

### Community 46 - "RoutesMatrixProvider"
Cohesion: 0.20
Nodes (5): RoutesMatrixProvider, locs(), rank(), test_all_candidates_before_sort(), test_route_matrix_indices_and_missing()

### Community 47 - "work_tools.py"
Cohesion: 0.12
Nodes (17): ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, DraftMasterChangeIn, get_activity_kpi(), link_record_material(), LinkMaterialIn, propose_record_registration() (+9 more)

### Community 48 - "schedule_chat.py"
Cohesion: 0.21
Nodes (8): exact_time(), assignees(), invalid_explicit_time(), parse_date(), parse_kind(), parse_time(), _today(), test_noon_midnight()

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.17
Nodes (10): EventRef, period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates(), test_kst_relative_and_week() (+2 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "gemini_grounding.py"
Cohesion: 0.27
Nodes (5): exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 52 - "cbr_tools.py"
Cohesion: 0.17
Nodes (11): case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities(), search_failure_cases(), ServiceReportGetIn (+3 more)

### Community 53 - "get_settings"
Cohesion: 0.12
Nodes (10): get_settings(), Settings, lifespan(), Agent, hash_password(), main(), main(), main() (+2 more)

### Community 54 - "pathlib"
Cohesion: 0.18
Nodes (6): _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping()

### Community 55 - "conftest.py"
Cohesion: 0.19
Nodes (7): detect(), admin(), client_for(), staff_a(), staff_b(), test_detect_target_between_schedule_and_verb(), test_session_delete_hides_everywhere_but_preserves_source()

### Community 56 - "test_direct_agent.py"
Cohesion: 0.09
Nodes (32): run_chat(), _anthropic_sse(), _call(), _gemini_script(), handler(), _last_assistant(), _last_tool(), test_ai_registers_new_device_when_user_asks() (+24 more)

### Community 57 - "ocr.py"
Cohesion: 0.10
Nodes (20): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+12 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.10
Nodes (19): AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec(), _gemini() (+11 more)

### Community 59 - "test_ai.py"
Cohesion: 0.15
Nodes (9): payload_budgets(), api_key(), _Fail, fallback_chain(), fallback_for(), model_for(), Preset, TestAIProvider (+1 more)

### Community 60 - "test_a33_schedule_mutations.py"
Cohesion: 0.44
Nodes (7): apply(), move(), run_for(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

### Community 61 - "Org"
Cohesion: 0.23
Nodes (9): ensure_dictionary(), Org, SymptomCode, SymptomCodeHistory, bindings(), constraints(), main(), snapshot() (+1 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "db.py"
Cohesion: 0.09
Nodes (26): UserCustomerScope, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals(), test_batch_stale_protection_and_atomic_rollback() (+18 more)

### Community 64 - "websearch.py"
Cohesion: 0.22
Nodes (7): build_query(), conflicts_with_internal(), injection_flags(), run_web_search(), sanitize(), tier_of(), WebSearchOutcome

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.17
Nodes (7): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate()

### Community 66 - "User"
Cohesion: 0.09
Nodes (52): add_synonym(), CaseFix, fix_case(), get_request(), get_settings(), knowledge(), propose_settings(), retry_request() (+44 more)

### Community 67 - "hashlib"
Cohesion: 0.47
Nodes (5): backup(), _compose(), _counts(), _sha(), verify()

### Community 68 - "harness/practical.py"
Cohesion: 0.26
Nodes (9): add_link(), create(), link_allowed(), links(), record_revision(), summary(), team_status(), update() (+1 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "parse_uuid"
Cohesion: 0.09
Nodes (26): attach(), attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn (+18 more)

### Community 72 - "available_for"
Cohesion: 0.23
Nodes (8): _ai_models(), enabled(), option(), user_allowed(), provider_for_user(), allowed_users(), available_for(), user_allowed()

### Community 73 - "json"
Cohesion: 0.27
Nodes (11): anthropic_body(), encode(), evidence_json(), _exact_json(), gemini_messages(), history(), PayloadError, _read_json_prefix() (+3 more)

### Community 75 - "agent_for"
Cohesion: 0.28
Nodes (10): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), overview(), patch_settings(), personal_chat(), setting_dict() (+2 more)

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

### Community 81 - "EventPlanning"
Cohesion: 0.26
Nodes (12): existing_candidate(), get_event(), event_dict(), event_visible(), own_member_ids(), own_task(), eligible_swap(), linked_task() (+4 more)

### Community 82 - "GeminiGrounding"
Cohesion: 0.24
Nodes (6): GeminiWebSearchProvider, GeminiGrounding, response(), test_grounding_exact_wire(), handler(), test_grounding_reject()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "app/__init__.py"
Cohesion: 0.20
Nodes (3): aggregate(), scope_filter(), erd()

### Community 85 - "test_release_gate.py"
Cohesion: 0.25
Nodes (3): test_required_retrieval_answer_set_zero_missing(), test_verify_flag_without_value_change(), test_work_record_status_follows_corrected_version()

### Community 86 - "audit"
Cohesion: 0.27
Nodes (12): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+4 more)

### Community 87 - "test_c03_cbr_tool.py"
Cohesion: 0.32
Nodes (8): execute(), test_material_lot_link_reuses_material_and_respects_scope(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication(), test_scope_limited_staff_sees_only_allowed_customers(), test_similar_model_only_as_related_tier_and_expansion_flagged()

### Community 88 - "json"
Cohesion: 0.14
Nodes (14): overview(), AgentMemory, AuditLog, ContextHandoff, ContextUsage, RunEvent, ensure(), isolation() (+6 more)

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "harness/personal.py"
Cohesion: 0.11
Nodes (17): approval_refs(), build(), ensure_setting(), setting(), visible_briefing(), current_refs(), own_events(), own_tasks() (+9 more)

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

### Community 98 - "memory_delivery.py"
Cohesion: 0.43
Nodes (4): _memory(), deliver(), sweep(), Outbox

### Community 99 - "test_master_combined.py"
Cohesion: 0.11
Nodes (12): equipment_site_names(), majority(), norm(), client(), main(), one_chat(), pct(), _book() (+4 more)

### Community 100 - "reviewer.py"
Cohesion: 0.33
Nodes (5): activity_dict(), WorkActivity, enabled(), enqueue_activity(), flagged()

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "UUID"
Cohesion: 0.10
Nodes (27): change_history_visible(), create_candidate(), EventIn, history_visible(), plan_rows(), proposal_message(), ProposalIn, propose() (+19 more)

### Community 104 - "h01.py"
Cohesion: 0.29
Nodes (3): new_task(), put_task(), resume_choice()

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

- **Why does `User` connect `User` to `test_a33_work_tools.py`, `models.py`, `runtime.py`, `app/cbr.py`, `tools.py`, `err`, `versions.py`, `allowed_customer_ids`, `api/master_changes.py`, `parse_uuid`, `schedule_optimize.py`, `schedule_optimize.py`, `api/candidates.py`, `schedule_runtime.py`, `jobs.py`, `User`, `schedule_opt.py`, `db.py`, `ChatSession`, `test_practical_personal.py`, `Import OCR Worker`, `schedule_mutations.py`, `test_wp01_scope_history.py`, `orchestrator.py`, `claims.py`, `Document`, `test_0018_practice.py`, `Tests Package Init`, `err`, `schedule_chat.py`, `get_settings`, `test_direct_agent.py`, `test_a33_schedule_mutations.py`, `Org`, `db.py`, `harness/practical.py`, `parse_uuid`, `available_for`, `agent_for`, `app/__init__.py`, `test_release_gate.py`, `audit`, `test_c03_cbr_tool.py`, `json`, `harness/personal.py`, `memory_delivery.py`, `test_master_combined.py`, `UUID`?**
  _High betweenness centrality (0.092) - this node is a cross-community bridge._
- **Are the 128 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 128 INFERRED edges - model-reasoned connections that need verification._
- **Should `Document` be split into smaller, more focused modules?**
  _Cohesion score 0.08176100628930817 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `test_a33_work_tools.py`, `runtime.py`, `tools.py`, `err`, `versions.py`, `re`, `schedule_optimize.py`, `seed.py`, `jobs.py`, `db.py`, `ChatSession`, `End-to-End Browser Tests`, `test_practical_personal.py`, `Import OCR Worker`, `get_provider`, `ModelRequest`, `Document`, `test_0018_practice.py`, `Tests Package Init`, `test_direct_agent.py`, `ocr.py`, `direct_agent.py`, `test_ai.py`, `test_a33_schedule_mutations.py`, `db.py`, `websearch.py`, `User`, `hashlib`, `_test_ai_setup`, `available_for`, `json`, `agent_for`, `test_f06_wire_payload.py`, `GeminiGrounding`, `json`, `harness/personal.py`, `reviewer.py`, `UUID`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Are the 59 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 59 INFERRED edges - model-reasoned connections that need verification._
- **Should `models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06636500754147813 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `allowed_customer_ids` to `Document`, `models.py`, `app/cbr.py`, `tools.py`, `re`, `RecordCandidate`, `api/master_changes.py`, `parse_uuid`, `schedule_optimize.py`, `schedule_optimize.py`, `api/candidates.py`, `schedule_runtime.py`, `schedule_opt.py`, `db.py`, `ChatSession`, `Import OCR Worker`, `schedule_mutations.py`, `test_wp01_scope_history.py`, `Message`, `Document`, `test_0018_practice.py`, `Tests Package Init`, `err`, `work_tools.py`, `cbr_tools.py`, `get_settings`, `test_direct_agent.py`, `test_a33_schedule_mutations.py`, `Org`, `db.py`, `websearch.py`, `User`, `harness/practical.py`, `test_c03_cbr_tool.py`, `json`, `harness/personal.py`, `test_master_combined.py`, `reviewer.py`, `UUID`, `h01.py`?**
  _High betweenness centrality (0.021) - this node is a cross-community bridge._