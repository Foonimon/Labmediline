# Graph Report - Labmediline  (2026-11-30)

## Corpus Check
- 261 files · ~257,579 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2824 nodes · 10455 edges · 117 communities (97 shown, 20 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 886 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `b6248f81`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_a33_work_tools.py
- Document
- db.py
- runtime.py
- app/cbr.py
- tools.py
- Record Candidate Approval
- versions.py
- allowed_customer_ids
- re
- RecordCandidate
- api/master_changes.py
- User
- test_wp01_scope_history.py
- audit
- schedule_optimize.py
- api/candidates.py
- seed.py
- allowed_customer_ids
- Frontend Package Dependencies
- jobs.py
- User
- extract.py
- Shell.tsx
- errMsg
- err
- models.py
- ChatSession
- End-to-End Browser Tests
- dashboard/page.tsx
- test_practical_personal.py
- sqlalchemy
- Import OCR Worker
- schedule_mutations.py
- useToast
- config.py
- Message
- orchestrator.py
- get_provider
- claims.py
- ModelRequest
- handler
- analyze
- test_c12_direct_master.py
- Tests Package Init
- err
- test_grounding_distance.py
- ChatSession
- ApplyScheduleIn
- test_schedule_contract_isolated.py
- package.json
- gemini_grounding.py
- cbr_tools.py
- MasterChangeCard
- RoutesMatrixProvider
- Finding
- test_scope_is_enforced_on_tool_calls
- ocr.py
- direct_agent.py
- test_ai.py
- test_a33_schedule_mutations.py
- Org
- compilerOptions
- websearch.py
- test_grounding_distance.py
- imports.py
- hashlib
- harness/practical.py
- run_e2e.cjs
- attachments.py
- _test_ai_setup
- json
- storage.py
- agent_for
- test_f06_wire_payload.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- test_f06_context_guard.py
- qa_gemini_planner_live.py
- deploy
- test_release_gate.py
- api/practical.py
- audit_service_reports.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- api
- web
- db
- a29-browser.cjs
- reports/page.tsx
- conftest.py
- worker
- deploy
- clean_master.py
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
1. `User` - 259 edges
2. `get_settings()` - 132 edges
3. `Customer` - 121 edges
4. `Device` - 108 edges
5. `err()` - 106 edges
6. `audit()` - 101 edges
7. `allowed_customer_ids()` - 98 edges
8. `RecordCandidate` - 91 edges
9. `Base` - 81 edges
10. `get()` - 76 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked()` --indirect_call--> `session()`  [INFERRED]
  backend/tests/test_a33_schedule_mutations.py → backend/app/api/auth.py
- `test_protected_preview_confirms_once_and_only_current_snapshot()` --indirect_call--> `session()`  [INFERRED]
  backend/tests/test_a33_schedule_mutations.py → backend/app/api/auth.py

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
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`

## Communities (117 total, 20 thin omitted)

### Community 0 - "test_a33_work_tools.py"
Cohesion: 0.22
Nodes (19): call(), install(), run(), text(), tool_status(), block(), _done(), _drafts() (+11 more)

### Community 1 - "Document"
Cohesion: 0.06
Nodes (48): field_names(), required_fields(), Base, _label_re(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page() (+40 more)

### Community 2 - "db.py"
Cohesion: 0.19
Nodes (7): _client_ip(), login(), LoginIn, logout(), me_dict(), _recent(), _test_ai()

### Community 3 - "runtime.py"
Cohesion: 0.10
Nodes (23): new_trace(), new_task(), put_task(), resume_choice(), _assistant(), cancel(), _cancelled(), _direct_agent() (+15 more)

### Community 4 - "app/cbr.py"
Cohesion: 0.13
Nodes (19): _apply_revisions(), case_rows(), classify_outcome(), error_code_of(), excluded_counts(), extract_guidelines(), is_routine(), parts_of() (+11 more)

### Community 5 - "tools.py"
Cohesion: 0.06
Nodes (54): EventIn, get_recommendation(), ProposalIn, RecommendIn, RosterIn, _target_identities(), lookup(), _active_org_devices() (+46 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.17
Nodes (34): Analytics(), pct(), Changes(), FileDetail(), Monitor(), pct(), Dashboard(), CaseDetail() (+26 more)

### Community 7 - "versions.py"
Cohesion: 0.05
Nodes (59): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+51 more)

### Community 8 - "allowed_customer_ids"
Cohesion: 0.07
Nodes (50): Paging, records(), add_note(), cal(), _check_customer(), customer_detail(), customer_sales(), customers() (+42 more)

### Community 9 - "re"
Cohesion: 0.07
Nodes (34): build_draft(), _sentences(), detect_models(), _has(), keywords(), model_keys(), plan(), _switch_customer() (+26 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.12
Nodes (37): register(), RegisterIn, approve_verified(), approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat() (+29 more)

### Community 11 - "api/master_changes.py"
Cohesion: 0.12
Nodes (32): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+24 more)

### Community 12 - "User"
Cohesion: 0.17
Nodes (21): me(), get_request(), get_settings(), knowledge(), symptoms(), tools(), customer_master(), file_detail() (+13 more)

### Community 13 - "test_wp01_scope_history.py"
Cohesion: 0.57
Nodes (5): _ask_devices(), _email(), _staff_id(), test_ai_answer_hidden_after_scope_revoked(), test_ai_answer_still_visible_when_other_scope_changes()

### Community 14 - "audit"
Cohesion: 0.18
Nodes (15): add_synonym(), propose_settings(), retry_request(), change_password(), create_user(), _dict(), list_users(), PasswordIn (+7 more)

### Community 15 - "schedule_optimize.py"
Cohesion: 0.12
Nodes (33): planning_view(), apply(), canonical(), digest(), interval(), now(), open_token(), overlaps() (+25 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.14
Nodes (26): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+18 more)

### Community 17 - "seed.py"
Cohesion: 0.09
Nodes (27): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+19 more)

### Community 18 - "allowed_customer_ids"
Cohesion: 0.08
Nodes (48): planning_allowed(), change_history_visible(), confirm_pending(), create_candidate(), existing_candidate(), get_event(), get_members(), history_visible() (+40 more)

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.13
Nodes (27): AttachmentCard(), Bubble(), ChatPage(), deleteSession(), onPaste(), patchSettings(), stage(), EV_LABEL (+19 more)

### Community 20 - "jobs.py"
Cohesion: 0.08
Nodes (24): execute(), checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue(), _enqueue_sweep() (+16 more)

### Community 21 - "User"
Cohesion: 0.13
Nodes (30): row(), add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record() (+22 more)

### Community 22 - "extract.py"
Cohesion: 0.15
Nodes (16): flag(), _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row() (+8 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (40): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+32 more)

### Community 24 - "errMsg"
Cohesion: 0.08
Nodes (35): Account(), save(), correct(), follow(), send(), uploadFiles(), upload(), act() (+27 more)

### Community 25 - "err"
Cohesion: 0.18
Nodes (14): err(), load(), _read(), reject_pending(), RejectIn, approve(), batch_apply(), batch_preview() (+6 more)

### Community 26 - "models.py"
Cohesion: 0.07
Nodes (25): session(), CaseFix, SettingIn, SynIn, BatchApply, BatchMove, BatchPreview, planning() (+17 more)

### Community 27 - "ChatSession"
Cohesion: 0.12
Nodes (25): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+17 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.29
Nodes (16): claim_and_process(), clear_faults(), drain(), inject_fault(), run_chat(), _ai(), _assistant_count(), _db() (+8 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "test_practical_personal.py"
Cohesion: 0.08
Nodes (52): enqueue_due(), ensure_setting(), setting(), slot(), today(), Agent, AuditLog, PersonalAgentSetting (+44 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.06
Nodes (26): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+18 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.13
Nodes (16): resolve_equipment_model(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated(), test_login_lockout_and_public_config() (+8 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.15
Nodes (25): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), _authorization(), Change, confirm() (+17 more)

### Community 34 - "useToast"
Cohesion: 0.11
Nodes (26): Brief(), Events(), PersonalAgentPage(), PersonalChat(), send(), ScheduleIssues(), ScheduleNotice, ScheduleNotifications() (+18 more)

### Community 35 - "config.py"
Cohesion: 0.13
Nodes (5): Settings, client(), main(), one_chat(), pct()

### Community 36 - "Message"
Cohesion: 0.10
Nodes (18): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+10 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (22): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context() (+14 more)

### Community 38 - "get_provider"
Cohesion: 0.16
Nodes (6): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider, test_live_disabled_even_with_settings()

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "ModelRequest"
Cohesion: 0.12
Nodes (10): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+2 more)

### Community 41 - "handler"
Cohesion: 0.18
Nodes (7): handler(), test_call_timeout_moves_to_next_model(), test_quota_429_waits_and_retries_once(), test_streaming_tool_calls_and_live_text(), handler(), sse(), test_unbacked_registration_claim_is_sent_back_to_model()

### Community 42 - "analyze"
Cohesion: 0.27
Nodes (10): failures(), aggregate(), _case_query(), dictionary_version(), guidelines_for(), rank_actions(), validate_sources(), analyze() (+2 more)

### Community 43 - "test_c12_direct_master.py"
Cohesion: 0.39
Nodes (5): DeviceEvent, _draft(), test_same_name_customer_needs_confirmation_and_region(), test_staff_creates_customer_and_device_directly(), test_update_still_requires_admin_and_scope_enforced()

### Community 44 - "Tests Package Init"
Cohesion: 0.05
Nodes (49): register_file(), _folder(), folder_import(), FolderImportIn, MappingIn, _revalidate(), revalidate_file(), detect_mime() (+41 more)

### Community 45 - "err"
Cohesion: 0.10
Nodes (24): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+16 more)

### Community 46 - "test_grounding_distance.py"
Cohesion: 0.31
Nodes (6): locs(), response(), test_grounding_exact_wire(), handler(), test_grounding_reject(), test_route_matrix_indices_and_missing()

### Community 47 - "ChatSession"
Cohesion: 0.13
Nodes (16): eligible(), owned_document(), register_uploaded_document(), source_allowed(), session_settings(), classify_attachment(), ClassifyAttachmentIn, DraftMasterChangeIn (+8 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.18
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "gemini_grounding.py"
Cohesion: 0.18
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 52 - "cbr_tools.py"
Cohesion: 0.14
Nodes (12): _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, _out(), _related_identities(), remember_cases(), search_failure_cases() (+4 more)

### Community 53 - "MasterChangeCard"
Cohesion: 0.47
Nodes (5): MasterChangeCard(), act(), load(), save(), Picker()

### Community 55 - "Finding"
Cohesion: 0.40
Nodes (4): cust_findings(), dev_findings(), in_batch_dup(), Finding

### Community 56 - "test_scope_is_enforced_on_tool_calls"
Cohesion: 0.12
Nodes (22): _anthropic_sse(), _call(), _gemini_script(), _last_assistant(), _last_tool(), test_ai_registers_new_device_when_user_asks(), s1(), s2() (+14 more)

### Community 57 - "ocr.py"
Cohesion: 0.13
Nodes (20): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+12 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.09
Nodes (21): gen(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+13 more)

### Community 59 - "test_ai.py"
Cohesion: 0.12
Nodes (21): _ai_models(), auth_config(), get_settings(), payload_budgets(), status(), enabled(), option(), user_allowed() (+13 more)

### Community 60 - "test_a33_schedule_mutations.py"
Cohesion: 0.38
Nodes (7): apply(), move(), run_for(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

### Community 61 - "Org"
Cohesion: 0.18
Nodes (13): fix_case(), classify_symptom(), ensure_dictionary(), symptom_dict(), Org, SymptomCode, SymptomCodeHistory, bindings() (+5 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 64 - "websearch.py"
Cohesion: 0.17
Nodes (9): build_query(), conflicts_with_internal(), injection_flags(), run_web_search(), sanitize(), tier_of(), WebSearchOutcome, WebSearchRequest (+1 more)

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.16
Nodes (9): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate(), rank() (+1 more)

### Community 66 - "imports.py"
Cohesion: 0.21
Nodes (14): batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches(), list_documents() (+6 more)

### Community 67 - "hashlib"
Cohesion: 0.47
Nodes (5): backup(), _compose(), _counts(), _sha(), verify()

### Community 68 - "harness/practical.py"
Cohesion: 0.16
Nodes (23): jsonable(), overview(), setting_dict(), approval_refs(), build(), visible_briefing(), current_refs(), add_link() (+15 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "attachments.py"
Cohesion: 0.16
Nodes (13): attach(), attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn (+5 more)

### Community 73 - "json"
Cohesion: 0.14
Nodes (18): tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode(), evidence_json() (+10 more)

### Community 74 - "storage.py"
Cohesion: 0.12
Nodes (10): backend(), derived_dir(), LocalStorage, original_path(), originals_key(), save_original(), sha256_bytes(), StorageBackend (+2 more)

### Community 75 - "agent_for"
Cohesion: 0.29
Nodes (7): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), patch_settings(), personal_chat(), SettingsPatch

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

### Community 82 - "qa_gemini_planner_live.py"
Cohesion: 0.38
Nodes (7): ContextHandoff, ensure(), isolation(), load_proof(), main(), authorize(), domain_snapshot()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 85 - "test_release_gate.py"
Cohesion: 0.25
Nodes (3): test_required_retrieval_answer_set_zero_missing(), test_verify_flag_without_value_change(), test_work_record_status_follows_corrected_version()

### Community 86 - "api/practical.py"
Cohesion: 0.22
Nodes (12): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+4 more)

### Community 88 - "audit_service_reports.py"
Cohesion: 0.10
Nodes (9): audit_org(), main(), _n(), main(), start(), main(), test_audit_read_only_counts_only(), is_server_ready() (+1 more)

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

### Community 97 - "reports/page.tsx"
Cohesion: 0.32
Nodes (10): Reports(), Combo(), onKey(), pick(), CustomerPicker(), CustomerSel, DevicePicker(), DeviceSel (+2 more)

### Community 99 - "conftest.py"
Cohesion: 0.15
Nodes (8): admin(), client_for(), staff_a(), staff_b(), test_attachment_in_history_and_ocr_text_readable(), handler(), _last_block(), test_symptom_report_is_not_a_master_change()

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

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
Cohesion: 0.16
Nodes (19): ReviewDetail(), action(), go(), revise(), ROW_COLS, SEV(), cut(), EvidencePanel() (+11 more)

## Knowledge Gaps
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `test_a33_work_tools.py`, `Document`, `db.py`, `runtime.py`, `tools.py`, `versions.py`, `allowed_customer_ids`, `re`, `RecordCandidate`, `api/master_changes.py`, `test_wp01_scope_history.py`, `audit`, `schedule_optimize.py`, `api/candidates.py`, `seed.py`, `allowed_customer_ids`, `jobs.py`, `User`, `err`, `models.py`, `ChatSession`, `test_practical_personal.py`, `Import OCR Worker`, `schedule_mutations.py`, `orchestrator.py`, `claims.py`, `analyze`, `Tests Package Init`, `err`, `test_grounding_distance.py`, `ChatSession`, `test_scope_is_enforced_on_tool_calls`, `test_ai.py`, `test_a33_schedule_mutations.py`, `Org`, `imports.py`, `harness/practical.py`, `attachments.py`, `agent_for`, `test_f06_context_guard.py`, `qa_gemini_planner_live.py`, `test_release_gate.py`, `api/practical.py`?**
  _High betweenness centrality (0.086) - this node is a cross-community bridge._
- **Are the 131 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 131 INFERRED edges - model-reasoned connections that need verification._
- **Should `Document` be split into smaller, more focused modules?**
  _Cohesion score 0.06342342342342343 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `test_ai.py` to `test_a33_work_tools.py`, `db.py`, `runtime.py`, `tools.py`, `versions.py`, `audit`, `schedule_optimize.py`, `seed.py`, `jobs.py`, `models.py`, `ChatSession`, `End-to-End Browser Tests`, `test_practical_personal.py`, `Import OCR Worker`, `config.py`, `get_provider`, `ModelRequest`, `Tests Package Init`, `err`, `test_grounding_distance.py`, `gemini_grounding.py`, `test_scope_is_enforced_on_tool_calls`, `ocr.py`, `direct_agent.py`, `test_a33_schedule_mutations.py`, `websearch.py`, `hashlib`, `harness/practical.py`, `_test_ai_setup`, `json`, `storage.py`, `test_f06_wire_payload.py`, `qa_gemini_planner_live.py`, `audit_service_reports.py`?**
  _High betweenness centrality (0.070) - this node is a cross-community bridge._
- **Are the 60 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 60 INFERRED edges - model-reasoned connections that need verification._
- **Should `runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0975609756097561 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `allowed_customer_ids` to `Document`, `runtime.py`, `app/cbr.py`, `tools.py`, `re`, `RecordCandidate`, `api/master_changes.py`, `User`, `test_wp01_scope_history.py`, `schedule_optimize.py`, `api/candidates.py`, `seed.py`, `allowed_customer_ids`, `models.py`, `ChatSession`, `test_practical_personal.py`, `Import OCR Worker`, `schedule_mutations.py`, `Message`, `test_c12_direct_master.py`, `Tests Package Init`, `err`, `ChatSession`, `cbr_tools.py`, `test_scope_is_enforced_on_tool_calls`, `test_a33_schedule_mutations.py`, `Org`, `websearch.py`, `harness/practical.py`, `qa_gemini_planner_live.py`, `conftest.py`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._