# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 276 files · ~284,216 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 3044 nodes · 11284 edges · 147 communities (125 shown, 22 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 837 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `47d57850`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_qa.py
- schedule_runtime.py
- schedule_optimize.py
- runtime.py
- work_tools.py
- tools.py
- gateway.py
- test_f09_regression_gate.py
- audit
- norm_key
- RecordCandidate
- Pill
- api/practice.py
- ui.tsx
- parse_uuid
- schedule_batch.py
- api/candidates.py
- seed.py
- test_release_gate.py
- chat/page.tsx
- jobs.py
- User
- clean_master.py
- Shell.tsx
- errMsg
- schedule_opt.py
- harness/practical.py
- context.py
- agent_calendar.py
- dashboard/page.tsx
- app/direct_records.py
- sqlalchemy
- Device
- schedule_mutations.py
- useToast
- app/asset_reconcile.py
- security.py
- orchestrator.py
- ChatSession
- claims.py
- current_refs
- app/integration.py
- test_rv01_audit.py
- json
- sales_import.py
- err
- test_ops_data.py
- hash_password
- test_f09_postgres_gate.py
- test_sr_dup_repro.py
- package.json
- monitor.py
- cbr_tools.py
- get_settings
- test_grounding_distance.py
- test_f06_wire_payload.py
- test_ai_registers_new_device_when_user_asks
- ocr.py
- direct_agent.py
- ops_bootstrap.py
- compact_schema
- err
- compilerOptions
- test_practical_personal.py
- gemini_grounding.py
- test_grounding_distance.py
- LocalStorage
- app/cbr.py
- websearch.py
- run_e2e.cjs
- err
- device_check.py
- versions.py
- models.py
- MasterChange.tsx
- db.py
- re
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- ToolContext
- deploy
- Document
- _test_ai_setup
- approve_record
- test_continuity.py
- UUID
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- quality.py
- api
- web
- db
- a29-browser.cjs
- Customer
- verify
- ApplyScheduleIn
- test_direct_agent.py
- worker
- deploy
- test_a27_batch.py
- test_0018_practice.py
- json
- verifier.py
- harness/practical.py
- test_master_combined.py
- services
- environment
- run_chat
- test_a33_work_tools.py
- test_asset_reconcile.py
- environment
- tunnel
- httpx
- test_a27_optimize.py
- conftest.py
- handler
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh
- test_f05_remaining.py
- record_findings
- test_f05_provenance.py
- load
- ops_load.py
- test_wp01_scope_history.py
- approve_verified
- test_c16_visit_prep.py
- detect_models
- start_background
- referenced_customer_ids
- resolve_device_ref

## God Nodes (most connected - your core abstractions)
1. `User` - 285 edges
2. `get_settings()` - 136 edges
3. `Customer` - 127 edges
4. `err()` - 120 edges
5. `Device` - 118 edges
6. `audit()` - 116 edges
7. `allowed_customer_ids()` - 106 edges
8. `RecordCandidate` - 93 edges
9. `Base` - 88 edges
10. `get()` - 83 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `enqueue_due()` --uses--> `Agent`  [INFERRED]
  backend/app/harness/personal.py → backend/app/models.py
- `execute()` --uses--> `Agent`  [INFERRED]
  backend/app/harness/personal.py → backend/app/models.py
- `_switch()` --uses--> `Agent`  [INFERRED]
  backend/app/harness/versions.py → backend/app/models.py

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
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`

## Communities (147 total, 22 thin omitted)

### Community 0 - "test_qa.py"
Cohesion: 0.11
Nodes (22): aggregate(), guidelines_for(), rank_actions(), resolve_equipment_model(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions() (+14 more)

### Community 1 - "schedule_runtime.py"
Cohesion: 0.13
Nodes (24): confirm_pending(), create_candidate(), propose(), calendar_lock(), confirm(), destination_conflict(), direct_request(), event_snapshot() (+16 more)

### Community 2 - "schedule_optimize.py"
Cohesion: 0.22
Nodes (19): all_owned_events(), applicable(), check_visit(), eligible_swap(), forbidden(), issues(), linked_task(), move_guard() (+11 more)

### Community 3 - "runtime.py"
Cohesion: 0.11
Nodes (24): new_trace(), remember_cases(), new_task(), put_task(), _assistant(), cancel(), _cancelled(), _direct_agent() (+16 more)

### Community 4 - "work_tools.py"
Cohesion: 0.09
Nodes (28): get_recommendation(), _out(), ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, _code(), draft_master_change(), DraftMasterChangeIn (+20 more)

### Community 5 - "tools.py"
Cohesion: 0.09
Nodes (36): jsonable(), _active_org_devices(), CalHistoryIn, ConsultationsIn, CustomerProfileIn, _device_checked(), find_inventory_models(), fuzzy_customers() (+28 more)

### Community 6 - "gateway.py"
Cohesion: 0.10
Nodes (12): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), default_provider(), generate() (+4 more)

### Community 7 - "test_f09_regression_gate.py"
Cohesion: 0.11
Nodes (22): _replay(), ReplayUnavailable, run_gate(), test_activation_accepts_matching_gate_and_rejects_stale_dataset(), test_agent_security_code_is_not_replayed_from_record(), test_blocked_historical_response_without_exact_raw_is_not_reproducible(), test_both_exceptions_are_not_pass(), test_both_miss_expected_is_not_pass() (+14 more)

### Community 8 - "audit"
Cohesion: 0.12
Nodes (24): attach(), guess_type(), RetypeIn, type_from_text(), batch_detail(), _doc_dict(), document_detail(), finish_batch() (+16 more)

### Community 9 - "norm_key"
Cohesion: 0.13
Nodes (20): _resolver(), resolve(), _has(), keywords(), plan(), _switch_customer(), wants_draft(), _alias_rows() (+12 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.16
Nodes (27): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+19 more)

### Community 11 - "Pill"
Cohesion: 0.13
Nodes (32): Activities(), iso(), Kpi(), TYPE, Analytics(), pct(), Changes(), DirectRecords() (+24 more)

### Community 12 - "api/practice.py"
Cohesion: 0.09
Nodes (26): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+18 more)

### Community 13 - "ui.tsx"
Cohesion: 0.17
Nodes (20): ORDER, Monitor(), act(), pct(), ROW_COLS, MC_STATUS, Box, SourceViewer() (+12 more)

### Community 14 - "parse_uuid"
Cohesion: 0.09
Nodes (46): list_candidates(), get_request(), retry_request(), tools(), Paging, parse_uuid(), row(), eligible() (+38 more)

### Community 15 - "schedule_batch.py"
Cohesion: 0.23
Nodes (14): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+6 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.22
Nodes (15): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), reject() (+7 more)

### Community 17 - "seed.py"
Cohesion: 0.09
Nodes (27): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+19 more)

### Community 18 - "test_release_gate.py"
Cohesion: 0.25
Nodes (3): test_required_retrieval_answer_set_zero_missing(), test_verify_flag_without_value_change(), test_work_record_status_follows_corrected_version()

### Community 19 - "chat/page.tsx"
Cohesion: 0.10
Nodes (42): AttachmentCard(), Bubble(), ChatPage(), onPaste(), stage(), EV_LABEL, Msg, ScheduleUndo() (+34 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (22): execute(), checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue(), _enqueue_sweep() (+14 more)

### Community 21 - "User"
Cohesion: 0.12
Nodes (33): meta(), add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record() (+25 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (38): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+30 more)

### Community 24 - "errMsg"
Cohesion: 0.07
Nodes (43): correct(), AssetReconcile(), apply(), hold(), load(), refresh(), regPartners(), upload() (+35 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.16
Nodes (18): approve(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview, draft(), get_planning() (+10 more)

### Community 26 - "harness/practical.py"
Cohesion: 0.22
Nodes (14): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+6 more)

### Community 27 - "context.py"
Cohesion: 0.13
Nodes (27): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+19 more)

### Community 28 - "agent_calendar.py"
Cohesion: 0.14
Nodes (20): change_history_visible(), EventIn, existing_candidate(), get_event(), get_members(), history_visible(), normalized_department(), plan_rows() (+12 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "app/direct_records.py"
Cohesion: 0.14
Nodes (14): fail(), register(), dt(), number(), scoped(), source_allowed(), source_digest(), flag() (+6 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (32): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+24 more)

### Community 32 - "Device"
Cohesion: 0.11
Nodes (32): overview(), _qc_query(), _last_checked(), trusted(), build(), _task(), approval_refs(), build() (+24 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.11
Nodes (34): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), _authorization(), Change, confirm() (+26 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (31): Account(), save(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send(), ScheduleIssues() (+23 more)

### Community 35 - "app/asset_reconcile.py"
Cohesion: 0.13
Nodes (16): preview(), refresh(), apply(), _dir(), hold_rows(), load_upload(), _model_same(), parse_ledger() (+8 more)

### Community 36 - "security.py"
Cohesion: 0.06
Nodes (33): ApplyIn, HoldIn, list_holdings(), PartnerIn, PartnersIn, register_partners(), auth_config(), _client_ip() (+25 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.13
Nodes (23): AggregateIn, analyze(), _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state() (+15 more)

### Community 38 - "ChatSession"
Cohesion: 0.11
Nodes (19): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+11 more)

### Community 39 - "claims.py"
Cohesion: 0.17
Nodes (20): approved_device_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, render_device_claim(), render_service_report_claim(), render_stats_claim() (+12 more)

### Community 41 - "app/integration.py"
Cohesion: 0.11
Nodes (22): field_names(), required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping() (+14 more)

### Community 42 - "test_rv01_audit.py"
Cohesion: 0.15
Nodes (22): call(), install(), run(), text(), test_direct_agent_persists_case_order_for_followups(), test_direct_agent_calls_prepare_visit(), test_customer_scope_denied(), test_session_isolation_and_restore() (+14 more)

### Community 43 - "json"
Cohesion: 0.15
Nodes (18): tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode(), evidence_json() (+10 more)

### Community 44 - "sales_import.py"
Cohesion: 0.24
Nodes (8): SalesLine, category(), _date(), import_file(), name_index(), _num(), relink(), test_sales_import_links_exact_normalized_and_is_idempotent()

### Community 45 - "err"
Cohesion: 0.16
Nodes (18): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+10 more)

### Community 46 - "test_ops_data.py"
Cohesion: 0.14
Nodes (7): normalize_name(), test_admin_apply_now_direct_edit(), test_admin_user_management_ai_flag_and_password(), test_display_forms_and_tags(), test_normalize_name_rules(), test_qc_image_date_column_inferred_from_values(), test_rules_12_issue_then_action()

### Community 47 - "hash_password"
Cohesion: 0.16
Nodes (12): change_password(), create_user(), _dict(), list_users(), PasswordIn, patch_user(), reset_password(), _temp_password() (+4 more)

### Community 48 - "test_f09_postgres_gate.py"
Cohesion: 0.21
Nodes (14): Agent, Org, main(), main(), activate(), draft(), register(), register_case() (+6 more)

### Community 49 - "test_sr_dup_repro.py"
Cohesion: 0.11
Nodes (29): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+21 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "monitor.py"
Cohesion: 0.16
Nodes (16): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+8 more)

### Community 52 - "cbr_tools.py"
Cohesion: 0.17
Nodes (11): case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities(), search_failure_cases(), ServiceReportGetIn (+3 more)

### Community 53 - "get_settings"
Cohesion: 0.15
Nodes (10): _ai_models(), get_settings(), Settings, enabled(), user_allowed(), allowed_users(), api_key(), Preset (+2 more)

### Community 54 - "test_grounding_distance.py"
Cohesion: 0.29
Nodes (8): locs(), rank(), response(), test_all_candidates_before_sort(), test_grounding_exact_wire(), handler(), test_grounding_reject(), test_route_matrix_indices_and_missing()

### Community 55 - "test_f06_wire_payload.py"
Cohesion: 0.13
Nodes (11): _Fail, TestAIProvider, receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send() (+3 more)

### Community 56 - "test_ai_registers_new_device_when_user_asks"
Cohesion: 0.19
Nodes (15): _call(), _gemini_script(), _last_tool(), test_ai_registers_new_device_when_user_asks(), s1(), s2(), s3(), test_gemini_direct_uses_db_tools_and_general_knowledge() (+7 more)

### Community 57 - "ocr.py"
Cohesion: 0.17
Nodes (15): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+7 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.10
Nodes (21): gen(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+13 more)

### Community 59 - "ops_bootstrap.py"
Cohesion: 0.19
Nodes (9): CustomerAlias, EquipmentModel, display_aliases(), equipment_site_names(), holds(), register_aliases(), run(), cust() (+1 more)

### Community 61 - "err"
Cohesion: 0.14
Nodes (22): submit(), register_partners(), make(), submit_master_change(), _summary(), apply(), _clean(), _cur_value() (+14 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_practical_personal.py"
Cohesion: 0.21
Nodes (19): today(), PersonalBriefing, path(), test_create_other_assignee_planning_is_rolled_back(), test_create_planning_atomic_and_read_linked_task(), test_unknown_legacy_and_stale_editor(), create(), enqueue_for() (+11 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.18
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.12
Nodes (9): DistanceProvider, Location, LocationProvider, rank_candidates(), RoutesMatrixProvider, straight_line(), StraightLineProvider, test_region_and_route_mock() (+1 more)

### Community 66 - "LocalStorage"
Cohesion: 0.14
Nodes (6): backend(), derived_dir(), LocalStorage, StorageBackend, SupabaseStorage, status()

### Community 67 - "app/cbr.py"
Cohesion: 0.08
Nodes (41): add_synonym(), CaseFix, failures(), fix_case(), get_settings(), propose_settings(), SettingIn, symptoms() (+33 more)

### Community 68 - "websearch.py"
Cohesion: 0.10
Nodes (14): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider(), injection_flags(), MockSearchProvider, run_web_search(), sanitize() (+6 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "err"
Cohesion: 0.10
Nodes (31): apply(), hold(), attachment_preview(), attachment_status(), auto_retype_from_message(), retype(), _retype(), session_attachments_evidence() (+23 more)

### Community 71 - "device_check.py"
Cohesion: 0.38
Nodes (4): check(), expected_map(), model_class(), test_device_source_check_flags_category_mismatch()

### Community 72 - "versions.py"
Cohesion: 0.21
Nodes (14): activate(), active_config(), _case_signature(), ensure_baseline(), _evaluate_controls(), _evaluate_replay(), HarnessError, _registered_cases() (+6 more)

### Community 73 - "models.py"
Cohesion: 0.08
Nodes (19): knowledge(), recompute_validity(), Base, ActionGuideline, created(), fk(), ImportEvent, KnowledgeDocument (+11 more)

### Community 74 - "MasterChange.tsx"
Cohesion: 0.47
Nodes (5): MasterChangeCard(), act(), load(), save(), Picker()

### Community 75 - "db.py"
Cohesion: 0.20
Nodes (5): block(), scenario(), dev(), send(), lookup()

### Community 76 - "re"
Cohesion: 0.12
Nodes (25): build_draft(), _sentences(), model_keys(), _tokens(), _closest(), extract(), Extraction, _label_re() (+17 more)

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

### Community 84 - "Document"
Cohesion: 0.12
Nodes (19): register_uploaded_document(), originals_key(), save_original(), claim(), _fail(), _log(), process(), _renew() (+11 more)

### Community 86 - "approve_record"
Cohesion: 0.21
Nodes (9): approve_record(), _attrs(), _fields_dict(), _memory(), norm_values(), deliver(), sweep(), KnowledgeChunk (+1 more)

### Community 87 - "test_continuity.py"
Cohesion: 0.29
Nodes (15): claim_and_process(), clear_faults(), drain(), inject_fault(), _ai(), _assistant_count(), _db(), _expire() (+7 more)

### Community 88 - "UUID"
Cohesion: 0.16
Nodes (14): resume_choice(), client(), main(), one_chat(), pct(), create_sheet(), submit(), test_explicit_upload_auto_register_valid_only() (+6 more)

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "quality.py"
Cohesion: 0.29
Nodes (12): case_dict(), add_review(), case_detail(), _issue_filter(), issue_types(), list_cases(), ReviewIn, summary() (+4 more)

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

### Community 97 - "Customer"
Cohesion: 0.23
Nodes (7): lookup(), category_matches(), Customer, _draft(), test_same_name_customer_needs_confirmation_and_region(), test_staff_creates_customer_and_device_directly(), test_update_still_requires_admin_and_scope_enforced()

### Community 98 - "verify"
Cohesion: 0.21
Nodes (12): approved_rows(), QcClaim, render_qc_claim(), verified_qc_lines(), verify_qc_claim(), verify(), test_model_number_is_neither_a_quantity_nor_a_partial_match(), evidence() (+4 more)

### Community 100 - "test_direct_agent.py"
Cohesion: 0.17
Nodes (8): _anthropic_sse(), _last_assistant(), test_all_staff_ai_and_no_rule_engine(), test_call_timeout_moves_to_next_model(), test_claude_direct_tool_loop_and_web_search(), handler(), test_model_failure_is_reported_without_rule_engine_answer(), test_timeout_budget_stops_before_external_call()

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "test_a27_batch.py"
Cohesion: 0.30
Nodes (13): AuditLog, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals(), test_batch_stale_protection_and_atomic_rollback() (+5 more)

### Community 104 - "test_0018_practice.py"
Cohesion: 0.23
Nodes (10): _cid(), _new_activity(), test_activity_draft_from_chat_confirm_by_performer_only(), test_activity_kpi_counts_confirmed_only_and_null_time_not_zero(), test_ai_review_off_by_default_keeps_pending(), test_ai_review_read_only_flags_unsupported_values(), test_dot_overview_sections_and_no_auto_changes(), test_note_proposal_team_lead_approval_and_visibility() (+2 more)

### Community 105 - "json"
Cohesion: 0.25
Nodes (5): audit_org(), main(), _n(), main(), test_audit_read_only_counts_only()

### Community 106 - "verifier.py"
Cohesion: 0.15
Nodes (7): company_targets(), entity_tokens(), _evidence_tokens(), _evidence_without_model_names(), mask_model_designations(), provenance(), _segments()

### Community 107 - "harness/practical.py"
Cohesion: 0.28
Nodes (11): add_link(), base(), create(), event_dict(), link_allowed(), links(), own_task(), record_revision() (+3 more)

### Community 108 - "test_master_combined.py"
Cohesion: 0.36
Nodes (5): _book(), test_force_all_mode_and_bulk_reject(), test_master_combined_workbook(), test_same_file_force_mode_resumes_existing_upload(), _wait()

### Community 109 - "services"
Cohesion: 0.33
Nodes (5): name, services, volumes, originals, pgdata

### Community 110 - "environment"
Cohesion: 0.40
Nodes (6): environment, DATA_IMPORT_DIR, DATABASE_URL, FIXTURES_DIR, STORAGE_DIR, environment

### Community 111 - "run_chat"
Cohesion: 0.21
Nodes (6): detect(), run_chat(), _last_block(), test_symptom_report_is_not_a_master_change(), test_detect_target_between_schedule_and_verb(), test_session_delete_hides_everywhere_but_preserves_source()

### Community 112 - "test_a33_work_tools.py"
Cohesion: 0.46
Nodes (11): tool_status(), block(), _done(), _drafts(), _email(), install(), run(), test_forbidden_device_and_invalid_field_create_nothing() (+3 more)

### Community 114 - "test_asset_reconcile.py"
Cohesion: 0.26
Nodes (7): _cust(), _ledger(), test_date_converted_serial_is_not_registered(), test_partner_registration_hold_and_ai_register(), step(), test_reconcile_preview_and_selected_apply(), test_stale_preview_is_not_applied()

### Community 115 - "environment"
Cohesion: 0.40
Nodes (5): environment, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ

### Community 116 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

### Community 117 - "httpx"
Cohesion: 0.15
Nodes (4): main(), start(), is_server_ready(), main()

### Community 118 - "test_a27_optimize.py"
Cohesion: 0.35
Nodes (7): UserCustomerScope, approve(), draft(), rec(), site(), test_deadline_prevents_swap_and_forbidden_scope(), test_rule_change_issues_and_briefing()

### Community 120 - "conftest.py"
Cohesion: 0.24
Nodes (6): admin(), client_for(), staff_a(), staff_b(), test_attachment_in_history_and_ocr_text_readable(), handler()

### Community 121 - "handler"
Cohesion: 0.22
Nodes (6): handler(), test_quota_429_waits_and_retries_once(), test_streaming_tool_calls_and_live_text(), handler(), sse(), test_unbacked_registration_claim_is_sent_back_to_model()

### Community 135 - "test_f05_remaining.py"
Cohesion: 0.33
Nodes (7): approved_cal_rows(), render_cal_claim(), verified_cal_lines(), verify_cal_claim(), cal_evidence(), test_cal_and_stats_rendered_text(), test_cal_claim_binding()

### Community 136 - "record_findings"
Cohesion: 0.31
Nodes (7): record_findings(), cust_findings(), dev_findings(), in_batch_dup(), serial_corruption(), _today(), Finding

### Community 137 - "test_f05_provenance.py"
Cohesion: 0.36
Nodes (7): device_evidence(), test_company_natural_language_is_not_automatically_verified(), test_device_typed_claim_is_rendered_and_wrong_binding_blocked(), test_external_quote_binding_does_not_verify_truth_or_mock(), test_general_and_inference_are_not_company_facts_or_overblocked(), test_malformed_and_unsupported_typed_claim_cannot_bypass(), typed()

### Community 138 - "load"
Cohesion: 0.29
Nodes (4): load(), _read(), reject_pending(), RejectIn

### Community 139 - "ops_load.py"
Cohesion: 0.43
Nodes (4): init(), log(), main(), test_ops_load_refuses_demo_db()

### Community 140 - "test_wp01_scope_history.py"
Cohesion: 0.57
Nodes (5): _ask_devices(), _email(), _staff_id(), test_ai_answer_hidden_after_scope_revoked(), test_ai_answer_still_visible_when_other_scope_changes()

### Community 141 - "approve_verified"
Cohesion: 0.40
Nodes (4): approve_verified(), _revalidate(), revalidate_file(), revalidate_unlinked()

### Community 142 - "test_c16_visit_prep.py"
Cohesion: 0.53
Nodes (4): _cid(), _ctx(), test_briefing_visit_has_checklist_and_similar_cases(), test_prepare_visit_tool_reads_real_sections_and_scope()

### Community 143 - "detect_models"
Cohesion: 0.50
Nodes (3): detect_models(), test_model_token_not_substring(), test_detect_models_real_style_names()

### Community 144 - "start_background"
Cohesion: 1.00
Nodes (3): start_background(), prog(), work()

## Knowledge Gaps
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `test_qa.py`, `schedule_runtime.py`, `runtime.py`, `tools.py`, `test_f05_remaining.py`, `audit`, `load`, `ops_load.py`, `api/practice.py`, `approve_verified`, `parse_uuid`, `schedule_batch.py`, `api/candidates.py`, `seed.py`, `test_c16_visit_prep.py`, `test_release_gate.py`, `jobs.py`, `test_wp01_scope_history.py`, `schedule_opt.py`, `harness/practical.py`, `context.py`, `agent_calendar.py`, `app/direct_records.py`, `Device`, `schedule_mutations.py`, `app/asset_reconcile.py`, `security.py`, `orchestrator.py`, `test_rv01_audit.py`, `err`, `test_ops_data.py`, `hash_password`, `test_f09_postgres_gate.py`, `test_sr_dup_repro.py`, `monitor.py`, `get_settings`, `test_grounding_distance.py`, `ops_bootstrap.py`, `err`, `test_practical_personal.py`, `test_grounding_distance.py`, `LocalStorage`, `app/cbr.py`, `err`, `models.py`, `db.py`, `ToolContext`, `approve_record`, `UUID`, `quality.py`, `verify`, `test_direct_agent.py`, `test_0018_practice.py`, `harness/practical.py`, `test_master_combined.py`, `test_a33_work_tools.py`, `test_asset_reconcile.py`, `test_a27_optimize.py`?**
  _High betweenness centrality (0.093) - this node is a cross-community bridge._
- **Are the 109 inferred relationships involving `User` (e.g. with `apply()` and `hold()`) actually correct?**
  _`User` has 109 INFERRED edges - model-reasoned connections that need verification._
- **Should `test_qa.py` be split into smaller, more focused modules?**
  _Cohesion score 0.10967741935483871 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `test_qa.py`, `runtime.py`, `tools.py`, `gateway.py`, `audit`, `ops_load.py`, `api/practice.py`, `schedule_batch.py`, `seed.py`, `jobs.py`, `context.py`, `Device`, `schedule_mutations.py`, `app/asset_reconcile.py`, `security.py`, `test_rv01_audit.py`, `test_ops_data.py`, `hash_password`, `test_f09_postgres_gate.py`, `test_grounding_distance.py`, `test_f06_wire_payload.py`, `ocr.py`, `direct_agent.py`, `test_practical_personal.py`, `gemini_grounding.py`, `LocalStorage`, `websearch.py`, `versions.py`, `models.py`, `db.py`, `json`, `Document`, `_test_ai_setup`, `test_continuity.py`, `test_direct_agent.py`, `test_a27_batch.py`, `test_0018_practice.py`, `json`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Are the 60 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 60 INFERRED edges - model-reasoned connections that need verification._
- **Should `schedule_runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13257575757575757 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `Customer` to `test_qa.py`, `schedule_runtime.py`, `schedule_optimize.py`, `work_tools.py`, `tools.py`, `norm_key`, `RecordCandidate`, `ops_load.py`, `api/practice.py`, `test_wp01_scope_history.py`, `parse_uuid`, `schedule_batch.py`, `api/candidates.py`, `seed.py`, `test_c16_visit_prep.py`, `schedule_opt.py`, `context.py`, `agent_calendar.py`, `app/direct_records.py`, `Device`, `schedule_mutations.py`, `app/asset_reconcile.py`, `security.py`, `ChatSession`, `app/integration.py`, `test_rv01_audit.py`, `sales_import.py`, `err`, `test_f09_postgres_gate.py`, `test_sr_dup_repro.py`, `cbr_tools.py`, `ops_bootstrap.py`, `err`, `app/cbr.py`, `websearch.py`, `err`, `models.py`, `db.py`, `re`, `ToolContext`, `approve_record`, `UUID`, `test_direct_agent.py`, `test_0018_practice.py`, `harness/practical.py`, `test_master_combined.py`, `run_chat`, `test_asset_reconcile.py`, `test_a27_optimize.py`?**
  _High betweenness centrality (0.020) - this node is a cross-community bridge._