# Graph Report - Labmediline  (2026-12-03)

## Corpus Check
- 296 files · ~310,298 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 17 file(s) not represented in the graph (top: (none) 7, .diff 6, .ini 1)

## Summary
- 3339 nodes · 12141 edges · 150 communities (122 shown, 28 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 703 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `e9e4ebd7`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_settings
- schedule_runtime.py
- schedule_optimize.py
- runtime.py
- work_tools.py
- tools.py
- gateway.py
- test_f09_regression_gate.py
- finish_batch
- Device
- RecordCandidate
- qs
- api/practice.py
- ui.tsx
- parse_uuid
- personal-agent/page.tsx
- api/candidates.py
- seed.py
- release_gate.py
- chat/page.tsx
- jobs.py
- User
- clean_master.py
- Shell.tsx
- errMsg
- schedule_opt.py
- harness/practical.py
- context.py
- test_sr_dup_repro.py
- dashboard/page.tsx
- app/sr_transcript.py
- sqlalchemy_dialects
- api/personal.py
- schedule_mutations.py
- MyTodoList.tsx
- app/asset_reconcile.py
- main.py
- orchestrator.py
- ChatSession
- claims.py
- hermes_bridge.py
- tabular.py
- test_rv01_audit.py
- json
- sqlalchemy
- err
- test_ops_data.py
- hash_password
- test_f09_postgres_gate.py
- pytest
- package.json
- monitor.py
- Session
- test_ai.py
- RoutesMatrixProvider
- test_f06_wire_payload.py
- test_ai_registers_new_device_when_user_asks
- ocr.py
- direct_agent.py
- ops_bootstrap.py
- gemini_native.py
- err
- compilerOptions
- test_practical_personal.py
- gemini_grounding.py
- test_grounding_distance.py
- LocalStorage
- app/cbr.py
- get_provider
- run_e2e.cjs
- api/master_changes.py
- run_chat
- versions.py
- models.py
- ChatBubble.tsx
- Customer
- extract.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- ToolContext
- deploy
- app/integration.py
- _test_ai_setup
- approve_record
- test_continuity.py
- test_f06_context_guard.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- mcp
- api
- web
- db
- a29-browser.cjs
- UUID
- gemini_web.py
- attachments.py
- config.py
- worker
- deploy
- test_a27_batch.py
- test_0018_practice.py
- seed.py
- run_for
- entrypoint.sh
- test_master_combined.py
- services
- environment
- test_master_changes.py
- test_a33_work_tools.py
- test_asset_reconcile.py
- environment
- tunnel
- httpx
- hermes/railway.json
- test_hermes_bridge.py
- handler
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh
- import_
- draft_master_change
- 0016_visit_constraints.py
- audit
- 0018_roles_materials_activities.py
- test_wp01_scope_history.py
- update_mapping
- test_grounding_exact_wire
- referenced_customer_ids
- 0009_sales_lines_reference.py
- 0010_user_ai_flag_and_password_change.py
- 0013_org_symptom_dictionary.py
- AnthropicStructuredExtractor

## God Nodes (most connected - your core abstractions)
1. `User` - 309 edges
2. `get_settings()` - 164 edges
3. `err()` - 133 edges
4. `audit()` - 125 edges
5. `Customer` - 116 edges
6. `allowed_customer_ids()` - 108 edges
7. `Device` - 105 edges
8. `RecordCandidate` - 94 edges
9. `errMsg()` - 94 edges
10. `get()` - 89 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `corrupt_once()` --calls--> `original()`  [INFERRED]
  backend/tests/test_f06_wire_payload.py → backend/app/api/imports.py
- `register()` --uses--> `CandidateError`  [INFERRED]
  backend/app/api/direct_records.py → backend/app/candidates.py

## Import Cycles
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 3-file cycle: `backend/app/candidates.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 3-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 3-file cycle: `backend/app/harness/direct_agent.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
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

## Communities (150 total, 28 thin omitted)

### Community 0 - "get_settings"
Cohesion: 0.11
Nodes (18): _ai_models(), auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict() (+10 more)

### Community 1 - "schedule_runtime.py"
Cohesion: 0.08
Nodes (46): change_history_visible(), confirm_pending(), create_candidate(), existing_candidate(), get_event(), get_members(), history_visible(), normalized_department() (+38 more)

### Community 2 - "schedule_optimize.py"
Cohesion: 0.12
Nodes (33): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+25 more)

### Community 3 - "runtime.py"
Cohesion: 0.10
Nodes (23): new_trace(), remember_cases(), new_task(), put_task(), _assistant(), cancel(), _cancelled(), _direct_agent() (+15 more)

### Community 4 - "work_tools.py"
Cohesion: 0.08
Nodes (27): ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, get_activity_kpi(), get_my_activities(), _holding_dict(), link_record_material(), LinkMaterialIn (+19 more)

### Community 5 - "tools.py"
Cohesion: 0.06
Nodes (56): jsonable(), trusted(), EventIn, get_recommendation(), ProposalIn, RecommendIn, RosterIn, case_state() (+48 more)

### Community 6 - "gateway.py"
Cohesion: 0.14
Nodes (11): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), default_provider(), generate() (+3 more)

### Community 7 - "test_f09_regression_gate.py"
Cohesion: 0.10
Nodes (23): _case_findings(), _replay(), ReplayUnavailable, run_gate(), test_activation_accepts_matching_gate_and_rejects_stale_dataset(), test_agent_security_code_is_not_replayed_from_record(), test_blocked_historical_response_without_exact_raw_is_not_reproducible(), test_both_exceptions_are_not_pass() (+15 more)

### Community 8 - "finish_batch"
Cohesion: 0.21
Nodes (10): batch_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches(), original(), page_image(), reconcile() (+2 more)

### Community 9 - "Device"
Cohesion: 0.08
Nodes (29): register_partners(), build_draft(), _sentences(), _sanitize(), detect_models(), _has(), keywords(), model_keys() (+21 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.10
Nodes (39): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), discard(), _document_lineage() (+31 more)

### Community 11 - "qs"
Cohesion: 0.14
Nodes (19): Activities(), iso(), Kpi(), TYPE, Reports(), deletable(), pickDuplicates(), ActivityCard() (+11 more)

### Community 12 - "api/practice.py"
Cohesion: 0.10
Nodes (22): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+14 more)

### Community 13 - "ui.tsx"
Cohesion: 0.13
Nodes (43): Analytics(), pct(), ORDER, DirectRecords(), FileDetail(), act(), saveMap(), Monitor() (+35 more)

### Community 14 - "parse_uuid"
Cohesion: 0.08
Nodes (51): list_candidates(), Paging, parse_uuid(), row(), records(), _doc_dict(), document_detail(), list_documents() (+43 more)

### Community 15 - "personal-agent/page.tsx"
Cohesion: 0.09
Nodes (29): AgentChat(), scrollEnd(), send(), AgentPage(), Alerts(), Brief(), CalendarCard(), dayLabel() (+21 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.13
Nodes (21): approve(), ApproveIn, candidate_dict(), customer_options(), discard_bulk(), discard_one(), DiscardIn, DiscardOneIn (+13 more)

### Community 17 - "seed.py"
Cohesion: 0.12
Nodes (19): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+11 more)

### Community 18 - "release_gate.py"
Cohesion: 0.15
Nodes (8): _store_rows(), SourceRow, client(), main(), norm(), traverse(), test_required_retrieval_answer_set_zero_missing(), test_verify_flag_without_value_change()

### Community 19 - "chat/page.tsx"
Cohesion: 0.08
Nodes (37): ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage(), uploadFiles() (+29 more)

### Community 20 - "jobs.py"
Cohesion: 0.08
Nodes (27): enqueue_due(), execute(), slot(), checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch() (+19 more)

### Community 21 - "User"
Cohesion: 0.12
Nodes (33): meta(), add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record() (+25 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.08
Nodes (40): correct(), AssetReconcile(), apply(), hold(), load(), refresh(), regPartners(), upload() (+32 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.12
Nodes (24): err(), register(), RegisterIn, require_owner(), approve(), batch_apply(), batch_preview(), BatchApply (+16 more)

### Community 26 - "harness/practical.py"
Cohesion: 0.12
Nodes (28): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+20 more)

### Community 27 - "context.py"
Cohesion: 0.12
Nodes (27): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+19 more)

### Community 28 - "test_sr_dup_repro.py"
Cohesion: 0.25
Nodes (19): approve(), extract(), make_doc(), reports(), test_r1_same_page_reextract_reuses_lineage_and_revises_report(), test_r2_same_page_reextract_with_ocr_variance_must_not_create_second_report(), test_r2b_superseded_old_version_cannot_be_approved_and_old_candidate_does_not_revert(), test_r2c_rejected_lineage_is_not_continued() (+11 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "app/sr_transcript.py"
Cohesion: 0.08
Nodes (32): register_file(), backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage (+24 more)

### Community 31 - "sqlalchemy_dialects"
Cohesion: 0.09
Nodes (7): upgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade()

### Community 32 - "api/personal.py"
Cohesion: 0.07
Nodes (32): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), overview(), patch_settings(), personal_chat(), setting_dict() (+24 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.12
Nodes (27): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, _authorization(), Change (+19 more)

### Community 34 - "MyTodoList.tsx"
Cohesion: 0.09
Nodes (29): bucket(), dayDiff(), dueLabel(), MyTodoList(), add(), check(), commit(), revert() (+21 more)

### Community 35 - "app/asset_reconcile.py"
Cohesion: 0.12
Nodes (19): apply(), _dir(), hold_rows(), load_upload(), _model_same(), parse_ledger(), partner_candidates(), partner_clean() (+11 more)

### Community 36 - "main.py"
Cohesion: 0.09
Nodes (16): case_dict(), _auth(), _ensure_role(), execute_readonly(), list_queries(), query(), run_query(), status() (+8 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (21): AggregateIn, execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context(), PublishIn (+13 more)

### Community 38 - "ChatSession"
Cohesion: 0.13
Nodes (14): extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since(), _open_record(), RulesExtractor (+6 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "hermes_bridge.py"
Cohesion: 0.17
Nodes (14): Breaker, _cfg(), failed_documents(), failed_jobs(), gate(), health(), HermesUnavailable, instruct() (+6 more)

### Community 41 - "tabular.py"
Cohesion: 0.14
Nodes (9): required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping(), _infer_date_columns() (+1 more)

### Community 42 - "test_rv01_audit.py"
Cohesion: 0.13
Nodes (26): call(), install(), run(), text(), test_activity_draft_from_chat_confirm_by_performer_only(), test_partner_registration_hold_and_ai_register(), step(), test_direct_agent_persists_case_order_for_followups() (+18 more)

### Community 43 - "json"
Cohesion: 0.19
Nodes (13): anthropic_body(), encode(), evidence_json(), _exact_json(), gemini_messages(), history(), PayloadError, _read_json_prefix() (+5 more)

### Community 44 - "sqlalchemy"
Cohesion: 0.19
Nodes (14): downgrade(), upgrade(), downgrade(), upgrade(), downgrade(), fk(), ident(), stamp() (+6 more)

### Community 45 - "err"
Cohesion: 0.16
Nodes (18): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+10 more)

### Community 46 - "test_ops_data.py"
Cohesion: 0.10
Nodes (17): SalesLine, display_forms(), normalize_name(), category(), _date(), import_file(), name_index(), _num() (+9 more)

### Community 47 - "hash_password"
Cohesion: 0.22
Nodes (10): change_password(), create_user(), _dict(), list_users(), PasswordIn, patch_user(), reset_password(), _temp_password() (+2 more)

### Community 48 - "test_f09_postgres_gate.py"
Cohesion: 0.14
Nodes (12): activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass(), test_pg_real_replay_savepoint_activation_and_rollback() (+4 more)

### Community 49 - "pytest"
Cohesion: 0.17
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "monitor.py"
Cohesion: 0.20
Nodes (14): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+6 more)

### Community 52 - "Session"
Cohesion: 0.12
Nodes (14): apply(), ApplyIn, hold(), HoldIn, list_holdings(), PartnerIn, PartnersIn, preview() (+6 more)

### Community 53 - "test_ai.py"
Cohesion: 0.12
Nodes (13): payload_budgets(), provider_for_user(), allowed_users(), api_key(), available_for(), _Fail, fallback_chain(), fallback_for() (+5 more)

### Community 54 - "RoutesMatrixProvider"
Cohesion: 0.20
Nodes (5): RoutesMatrixProvider, locs(), rank(), test_all_candidates_before_sort(), test_route_matrix_indices_and_missing()

### Community 55 - "test_f06_wire_payload.py"
Cohesion: 0.21
Nodes (9): receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send(), test_gemini_actual_http_body_preserves_full_evidence(), test_payload_tamper_rebuild_then_exact_wire() (+1 more)

### Community 56 - "test_ai_registers_new_device_when_user_asks"
Cohesion: 0.12
Nodes (22): _anthropic_sse(), _call(), _gemini_script(), _last_assistant(), _last_tool(), test_ai_registers_new_device_when_user_asks(), s1(), s2() (+14 more)

### Community 57 - "ocr.py"
Cohesion: 0.20
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.09
Nodes (20): gen(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+12 more)

### Community 59 - "ops_bootstrap.py"
Cohesion: 0.27
Nodes (6): FailureItem, display_aliases(), equipment_site_names(), holds(), register_aliases(), run()

### Community 60 - "gemini_native.py"
Cohesion: 0.18
Nodes (9): tool_specs(), compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), fault() (+1 more)

### Community 61 - "err"
Cohesion: 0.15
Nodes (16): make(), submit_master_change(), apply(), _clean(), _cur_value(), detect(), duplicate_suspects(), grant_creator_scope() (+8 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_practical_personal.py"
Cohesion: 0.20
Nodes (19): today(), test_region_and_route_mock(), path(), test_create_planning_atomic_and_read_linked_task(), test_unknown_legacy_and_stale_editor(), create(), enqueue_for(), event() (+11 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.18
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.16
Nodes (7): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate()

### Community 67 - "app/cbr.py"
Cohesion: 0.06
Nodes (57): failures(), aggregate(), _apply_revisions(), _case_query(), case_rows(), classify_outcome(), classify_symptom(), dictionary_version() (+49 more)

### Community 68 - "get_provider"
Cohesion: 0.16
Nodes (6): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider, test_live_disabled_even_with_settings()

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "api/master_changes.py"
Cohesion: 0.27
Nodes (15): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+7 more)

### Community 71 - "run_chat"
Cohesion: 0.27
Nodes (15): run_chat(), _call(), _chat(), handler(), _last(), _search(), test_checkbox_off_hides_tool_and_says_off(), test_checkbox_on_exposes_web_search_and_strips_pii() (+7 more)

### Community 72 - "versions.py"
Cohesion: 0.21
Nodes (14): activate(), active_config(), _case_signature(), ensure_baseline(), _evaluate_controls(), _evaluate_replay(), HarnessError, _registered_cases() (+6 more)

### Community 73 - "models.py"
Cohesion: 0.07
Nodes (45): eligible(), _last_checked(), Base, fail(), register(), dt(), number(), scoped() (+37 more)

### Community 74 - "ChatBubble.tsx"
Cohesion: 0.17
Nodes (20): Account(), save(), Changes(), AttachmentCard(), Bubble(), ScheduleUndo(), urlSid(), WebStatePill() (+12 more)

### Community 75 - "Customer"
Cohesion: 0.09
Nodes (21): Customer, EquipmentModel, approve(), draft(), event(), rec(), site(), test_deadline_prevents_swap_and_forbidden_scope() (+13 more)

### Community 76 - "extract.py"
Cohesion: 0.10
Nodes (25): _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row(), parse_date() (+17 more)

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

### Community 82 - "ToolContext"
Cohesion: 0.32
Nodes (8): execute(), test_material_lot_link_reuses_material_and_respects_scope(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication(), test_scope_limited_staff_sees_only_allowed_customers(), test_similar_model_only_as_related_tier_and_expansion_flagged()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "app/integration.py"
Cohesion: 0.08
Nodes (39): field_names(), register_uploaded_document(), _label_re(), claim(), _fail(), _log(), process(), _renew() (+31 more)

### Community 86 - "approve_record"
Cohesion: 0.33
Nodes (5): _memory(), deliver(), sweep(), Outbox, SessionInbox

### Community 87 - "test_continuity.py"
Cohesion: 0.29
Nodes (15): claim_and_process(), clear_faults(), drain(), inject_fault(), _ai(), _assistant_count(), _db(), _expire() (+7 more)

### Community 88 - "test_f06_context_guard.py"
Cohesion: 0.25
Nodes (3): ContextHandoff, assert_quarantined(), force_compact()

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "mcp"
Cohesion: 0.15
Nodes (14): _agent(), ChatMsg, decide(), DecideIn, instruct(), InstructIn, kill(), KillIn (+6 more)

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

### Community 97 - "UUID"
Cohesion: 0.22
Nodes (14): resume_choice(), _draft(), test_same_name_customer_needs_confirmation_and_region(), test_staff_creates_customer_and_device_directly(), test_update_still_requires_admin_and_scope_enforced(), _ids(), _make(), _session() (+6 more)

### Community 98 - "gemini_web.py"
Cohesion: 0.16
Nodes (6): availability(), _domain(), _parse(), WebSearchTool, injection_flags(), tier_of()

### Community 99 - "attachments.py"
Cohesion: 0.21
Nodes (10): auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn, session_attachments_evidence(), _status(), type_from_text() (+2 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "test_a27_batch.py"
Cohesion: 0.22
Nodes (15): AuditLog, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals(), test_batch_stale_protection_and_atomic_rollback() (+7 more)

### Community 104 - "test_0018_practice.py"
Cohesion: 0.24
Nodes (9): _cid(), _new_activity(), test_activity_kpi_counts_confirmed_only_and_null_time_not_zero(), test_ai_review_off_by_default_keeps_pending(), test_ai_review_read_only_flags_unsupported_values(), test_dot_overview_sections_and_no_auto_changes(), test_note_proposal_team_lead_approval_and_visibility(), test_team_lead_sees_member_task_status_only_within_scope() (+1 more)

### Community 105 - "seed.py"
Cohesion: 0.09
Nodes (23): Agent, Org, UserCustomerScope, hash_password(), main(), main(), main(), init() (+15 more)

### Community 106 - "run_for"
Cohesion: 0.43
Nodes (7): apply(), move(), run_for(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

### Community 107 - "entrypoint.sh"
Cohesion: 0.29
Nodes (7): API_SERVER_ENABLED, API_SERVER_HOST, API_SERVER_PORT, asH(), HERMES_HOME, entrypoint.sh script, USER

### Community 108 - "test_master_combined.py"
Cohesion: 0.20
Nodes (9): client(), main(), one_chat(), pct(), _book(), test_force_all_mode_and_bulk_reject(), test_master_combined_workbook(), test_same_file_force_mode_resumes_existing_upload() (+1 more)

### Community 109 - "services"
Cohesion: 0.33
Nodes (5): name, services, volumes, originals, pgdata

### Community 110 - "environment"
Cohesion: 0.40
Nodes (6): environment, DATA_IMPORT_DIR, DATABASE_URL, FIXTURES_DIR, STORAGE_DIR, environment

### Community 112 - "test_a33_work_tools.py"
Cohesion: 0.46
Nodes (11): tool_status(), block(), _done(), _drafts(), _email(), install(), run(), test_forbidden_device_and_invalid_field_create_nothing() (+3 more)

### Community 114 - "test_asset_reconcile.py"
Cohesion: 0.36
Nodes (5): _cust(), _ledger(), test_date_converted_serial_is_not_registered(), test_reconcile_preview_and_selected_apply(), test_stale_preview_is_not_applied()

### Community 115 - "environment"
Cohesion: 0.40
Nodes (5): environment, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ

### Community 116 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

### Community 118 - "hermes/railway.json"
Cohesion: 0.25
Nodes (7): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyType, $schema

### Community 120 - "test_hermes_bridge.py"
Cohesion: 0.18
Nodes (12): admin(), client_for(), staff_a(), staff_b(), rpc(), test_disabled_by_default_and_staff_blocked(), test_failed_jobs_tool_redacts_errors(), test_instruct_redacts_and_kill_switch_and_breaker() (+4 more)

### Community 121 - "handler"
Cohesion: 0.14
Nodes (9): handler(), test_attachment_in_history_and_ocr_text_readable(), handler(), test_call_timeout_moves_to_next_model(), test_quota_429_waits_and_retries_once(), test_streaming_tool_calls_and_live_text(), handler(), sse() (+1 more)

### Community 135 - "import_"
Cohesion: 0.29
Nodes (3): import_(), my_queue(), reviewers()

### Community 136 - "draft_master_change"
Cohesion: 0.33
Nodes (5): _code(), draft_master_change(), DraftMasterChangeIn, _summary(), _label()

### Community 137 - "0016_visit_constraints.py"
Cohesion: 0.60
Nodes (4): downgrade(), fk(), stamp(), upgrade()

### Community 138 - "audit"
Cohesion: 0.11
Nodes (19): add_synonym(), CaseFix, fix_case(), get_request(), get_settings(), knowledge(), propose_settings(), retry_request() (+11 more)

### Community 139 - "0018_roles_materials_activities.py"
Cohesion: 0.60
Nodes (4): downgrade(), fk(), ts(), upgrade()

### Community 140 - "test_wp01_scope_history.py"
Cohesion: 0.57
Nodes (5): _ask_devices(), _email(), _staff_id(), test_ai_answer_hidden_after_scope_revoked(), test_ai_answer_still_visible_when_other_scope_changes()

### Community 141 - "update_mapping"
Cohesion: 0.15
Nodes (12): approve_verified(), _folder(), folder_import(), FolderImportIn, folders(), MappingIn, models(), overview() (+4 more)

### Community 142 - "test_grounding_exact_wire"
Cohesion: 0.50
Nodes (4): response(), test_grounding_exact_wire(), handler(), test_grounding_reject()

## Knowledge Gaps
- **5 isolated node(s):** `HERMES_HOME`, `USER`, `API_SERVER_ENABLED`, `API_SERVER_HOST`, `API_SERVER_PORT`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 948 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **28 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `get_settings`, `schedule_runtime.py`, `schedule_optimize.py`, `runtime.py`, `work_tools.py`, `tools.py`, `import_`, `finish_batch`, `audit`, `api/practice.py`, `update_mapping`, `parse_uuid`, `test_wp01_scope_history.py`, `api/candidates.py`, `release_gate.py`, `jobs.py`, `schedule_opt.py`, `harness/practical.py`, `context.py`, `test_sr_dup_repro.py`, `app/sr_transcript.py`, `api/personal.py`, `schedule_mutations.py`, `main.py`, `orchestrator.py`, `claims.py`, `hermes_bridge.py`, `test_rv01_audit.py`, `err`, `test_ops_data.py`, `hash_password`, `test_f09_postgres_gate.py`, `monitor.py`, `Session`, `test_ai_registers_new_device_when_user_asks`, `ops_bootstrap.py`, `err`, `test_practical_personal.py`, `app/cbr.py`, `api/master_changes.py`, `models.py`, `Customer`, `ToolContext`, `approve_record`, `test_f06_context_guard.py`, `mcp`, `UUID`, `gemini_web.py`, `attachments.py`, `test_0018_practice.py`, `seed.py`, `test_master_combined.py`, `test_a33_work_tools.py`, `test_asset_reconcile.py`, `test_hermes_bridge.py`?**
  _High betweenness centrality (0.110) - this node is a cross-community bridge._
- **Are the 92 inferred relationships involving `User` (e.g. with `apply()` and `hold()`) actually correct?**
  _`User` has 92 INFERRED edges - model-reasoned connections that need verification._
- **What connects `HERMES_HOME`, `USER`, `API_SERVER_ENABLED` to the rest of the system?**
  _5 weakly-connected nodes found - possible missing edges._
- **Should `get_settings` be split into smaller, more focused modules?**
  _Cohesion score 0.11092436974789915 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `schedule_runtime.py`, `schedule_optimize.py`, `runtime.py`, `tools.py`, `gateway.py`, `Device`, `api/practice.py`, `update_mapping`, `parse_uuid`, `seed.py`, `jobs.py`, `schedule_opt.py`, `context.py`, `app/sr_transcript.py`, `api/personal.py`, `app/asset_reconcile.py`, `main.py`, `hermes_bridge.py`, `test_rv01_audit.py`, `test_ops_data.py`, `hash_password`, `test_f09_postgres_gate.py`, `test_ai.py`, `test_f06_wire_payload.py`, `test_ai_registers_new_device_when_user_asks`, `ocr.py`, `direct_agent.py`, `test_practical_personal.py`, `gemini_grounding.py`, `app/cbr.py`, `get_provider`, `run_chat`, `versions.py`, `Customer`, `extract.py`, `json`, `app/integration.py`, `_test_ai_setup`, `test_continuity.py`, `mcp`, `gemini_web.py`, `config.py`, `test_a27_batch.py`, `test_0018_practice.py`, `seed.py`, `run_for`, `test_hermes_bridge.py`?**
  _High betweenness centrality (0.065) - this node is a cross-community bridge._
- **Should `schedule_runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08294930875576037 - nodes in this community are weakly interconnected._
- **Why does `audit()` connect `audit` to `get_settings`, `schedule_runtime.py`, `schedule_optimize.py`, `runtime.py`, `work_tools.py`, `finish_batch`, `draft_master_change`, `RecordCandidate`, `api/practice.py`, `update_mapping`, `parse_uuid`, `jobs.py`, `User`, `schedule_opt.py`, `harness/practical.py`, `app/sr_transcript.py`, `api/personal.py`, `app/asset_reconcile.py`, `main.py`, `hermes_bridge.py`, `err`, `hash_password`, `monitor.py`, `Session`, `ops_bootstrap.py`, `err`, `api/master_changes.py`, `versions.py`, `models.py`, `app/integration.py`, `mcp`, `attachments.py`, `test_a27_batch.py`, `seed.py`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._