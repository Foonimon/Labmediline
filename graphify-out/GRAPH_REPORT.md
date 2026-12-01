# Graph Report - Labmediline  (2026-12-01)

## Corpus Check
- 275 files · ~274,192 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 3019 nodes · 11166 edges · 124 communities (101 shown, 23 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 844 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9dfee299`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- seed.py
- schedule_runtime.py
- schedule_optimize.py
- runtime.py
- work_tools.py
- tools.py
- gateway.py
- versions.py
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
- test_release_gate.py
- chat/page.tsx
- jobs.py
- User
- re
- Shell.tsx
- errMsg
- schedule_opt.py
- harness/practical.py
- context.py
- agent_calendar.py
- dashboard/page.tsx
- record_findings
- sqlalchemy
- ServiceReport
- schedule_mutations.py
- useToast
- app/asset_reconcile.py
- security.py
- orchestrator.py
- ChatSession
- claims.py
- harness/personal.py
- app/integration.py
- UUID
- json
- sales_import.py
- err
- tabular.py
- audit
- test_f09_postgres_gate.py
- test_schedule_contract_isolated.py
- package.json
- AnthropicWebSearchProvider
- cbr_tools.py
- gateway.py
- test_grounding_exact_wire
- test_f06_wire_payload.py
- test_direct_agent.py
- ocr.py
- get_settings
- ops_bootstrap.py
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
- err
- CustomerNote
- TestAIProvider
- models.py
- MasterChange.tsx
- app/direct_records.py
- extract.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- json
- ToolContext
- deploy
- worker.py
- _test_ai_setup
- approve_record
- storage.py
- UUID
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- AgentRun
- api
- web
- db
- a29-browser.cjs
- Customer
- run_for
- ApplyScheduleIn
- aggregate
- worker
- deploy
- test_master_combined.py
- services
- environment
- environment
- tunnel
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 283 edges
2. `get_settings()` - 136 edges
3. `Customer` - 129 edges
4. `err()` - 120 edges
5. `Device` - 118 edges
6. `audit()` - 116 edges
7. `allowed_customer_ids()` - 106 edges
8. `RecordCandidate` - 92 edges
9. `Base` - 88 edges
10. `get()` - 83 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `preview()` --uses--> `User`  [INFERRED]
  backend/app/api/asset_reconcile.py → backend/app/models.py
- `apply()` --uses--> `User`  [INFERRED]
  backend/app/api/asset_reconcile.py → backend/app/models.py
- `register_partners()` --uses--> `User`  [INFERRED]
  backend/app/api/asset_reconcile.py → backend/app/models.py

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
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`

## Communities (124 total, 23 thin omitted)

### Community 0 - "seed.py"
Cohesion: 0.19
Nodes (8): Agent, Org, hash_password(), main(), main(), base(), reset(), main()

### Community 1 - "schedule_runtime.py"
Cohesion: 0.11
Nodes (25): get_members(), normalized_department(), roster(), exact_time(), direct_request(), finish(), handle(), last_assistant() (+17 more)

### Community 2 - "schedule_optimize.py"
Cohesion: 0.17
Nodes (22): interval(), overlaps(), task_for(), validate(), all_owned_events(), applicable(), check_visit(), eligible_swap() (+14 more)

### Community 3 - "runtime.py"
Cohesion: 0.11
Nodes (16): new_task(), put_task(), resume_choice(), _direct_agent(), _direct_failure_reply(), _event(), execute_run(), _finish() (+8 more)

### Community 4 - "work_tools.py"
Cohesion: 0.10
Nodes (25): get_recommendation(), _out(), ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, DraftMasterChangeIn, get_activity_kpi(), _holding_dict() (+17 more)

### Community 5 - "tools.py"
Cohesion: 0.13
Nodes (18): ConsultationsIn, CustomerProfileIn, fuzzy_customers(), get_org_summary(), get_session_attachments(), list_devices(), ListDevicesIn, ManualsIn (+10 more)

### Community 6 - "gateway.py"
Cohesion: 0.15
Nodes (8): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), ManualProvider

### Community 7 - "versions.py"
Cohesion: 0.07
Nodes (43): activate(), create_version(), harness_versions(), HarnessIn, _hv(), regression(), rollback(), activate() (+35 more)

### Community 8 - "err"
Cohesion: 0.12
Nodes (33): get_request(), tools(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role() (+25 more)

### Community 9 - "norm_key"
Cohesion: 0.12
Nodes (22): _has(), keywords(), plan(), _switch_customer(), wants_draft(), _alias_rows(), choseong(), _cust_dict() (+14 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.15
Nodes (29): new_trace(), approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates() (+21 more)

### Community 11 - "Pill"
Cohesion: 0.13
Nodes (32): Activities(), iso(), Kpi(), TYPE, Analytics(), pct(), Changes(), DirectRecords() (+24 more)

### Community 12 - "api/practice.py"
Cohesion: 0.13
Nodes (21): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+13 more)

### Community 13 - "ui.tsx"
Cohesion: 0.17
Nodes (20): ORDER, Monitor(), act(), pct(), ROW_COLS, MC_STATUS, Box, SourceViewer() (+12 more)

### Community 14 - "parse_uuid"
Cohesion: 0.14
Nodes (26): Paging, parse_uuid(), file_rows(), add_note(), cal(), _check_customer(), customer_sales(), customers() (+18 more)

### Community 15 - "schedule_batch.py"
Cohesion: 0.36
Nodes (8): apply(), canonical(), digest(), now(), open_token(), preview(), seal(), signature()

### Community 16 - "api/candidates.py"
Cohesion: 0.13
Nodes (27): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+19 more)

### Community 17 - "seed.py"
Cohesion: 0.12
Nodes (19): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+11 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.10
Nodes (42): AttachmentCard(), Bubble(), ChatPage(), onPaste(), stage(), EV_LABEL, Msg, ScheduleUndo() (+34 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (25): enqueue_due(), execute(), slot(), checkpoint_data(), claim(), claim_and_process(), complete_in_tx(), _dispatch() (+17 more)

### Community 21 - "User"
Cohesion: 0.12
Nodes (32): row(), add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record() (+24 more)

### Community 22 - "re"
Cohesion: 0.11
Nodes (9): register_partners(), build_draft(), _sentences(), detect_models(), model_keys(), majority(), norm(), test_model_token_not_substring() (+1 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (38): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+30 more)

### Community 24 - "errMsg"
Cohesion: 0.07
Nodes (43): correct(), AssetReconcile(), apply(), hold(), load(), refresh(), regPartners(), upload() (+35 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.12
Nodes (25): jsonable(), approve(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview, draft() (+17 more)

### Community 26 - "harness/practical.py"
Cohesion: 0.14
Nodes (25): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+17 more)

### Community 27 - "context.py"
Cohesion: 0.14
Nodes (24): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+16 more)

### Community 28 - "agent_calendar.py"
Cohesion: 0.14
Nodes (24): change_history_visible(), confirm_pending(), create_candidate(), EventIn, existing_candidate(), get_event(), history_visible(), plan_rows() (+16 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "record_findings"
Cohesion: 0.15
Nodes (12): parse_decimal(), record_findings(), cust_findings(), dev_findings(), in_batch_dup(), serial_corruption(), _today(), _dnorm() (+4 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (32): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+24 more)

### Community 32 - "ServiceReport"
Cohesion: 0.13
Nodes (22): _last_checked(), trusted(), CalHistoryIn, _device_checked(), get_cal_history(), get_qc_history(), QcHistoryIn, search_service_history() (+14 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.17
Nodes (24): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), _authorization(), Change, confirm() (+16 more)

### Community 34 - "useToast"
Cohesion: 0.10
Nodes (31): Account(), save(), Brief(), Events(), PersonalAgentPage(), PersonalChat(), send(), ScheduleIssues() (+23 more)

### Community 35 - "app/asset_reconcile.py"
Cohesion: 0.13
Nodes (17): apply(), _dir(), hold_rows(), load_upload(), _model_same(), parse_ledger(), partner_candidates(), partner_clean() (+9 more)

### Community 36 - "security.py"
Cohesion: 0.07
Nodes (22): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+14 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.12
Nodes (23): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context() (+15 more)

### Community 38 - "ChatSession"
Cohesion: 0.10
Nodes (22): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+14 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "harness/personal.py"
Cohesion: 0.20
Nodes (14): overview(), build(), _task(), approval_refs(), build(), ensure_setting(), setting(), visible_briefing() (+6 more)

### Community 41 - "app/integration.py"
Cohesion: 0.13
Nodes (26): field_names(), device_customer_at(), apply_mapping(), col_letter(), create_label_candidate(), create_row_candidate(), _customer_by_code(), _customers_by_name() (+18 more)

### Community 42 - "UUID"
Cohesion: 0.07
Nodes (51): AssetLedgerHolding, call(), install(), run(), text(), tool_status(), _cid(), _new_activity() (+43 more)

### Community 43 - "json"
Cohesion: 0.32
Nodes (11): anthropic_body(), encode(), evidence_json(), _exact_json(), gemini_messages(), history(), PayloadError, _read_json_prefix() (+3 more)

### Community 44 - "sales_import.py"
Cohesion: 0.12
Nodes (15): SalesLine, normalize_name(), category(), _date(), import_file(), name_index(), _num(), relink() (+7 more)

### Community 45 - "err"
Cohesion: 0.16
Nodes (18): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+10 more)

### Community 46 - "tabular.py"
Cohesion: 0.12
Nodes (10): required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping(), _infer_date_columns() (+2 more)

### Community 47 - "audit"
Cohesion: 0.11
Nodes (18): retry_request(), requeue(), load(), _read(), reject_pending(), RejectIn, status(), change_password() (+10 more)

### Community 48 - "test_f09_postgres_gate.py"
Cohesion: 0.38
Nodes (9): activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass(), test_pg_real_replay_savepoint_activation_and_rollback() (+1 more)

### Community 49 - "test_schedule_contract_isolated.py"
Cohesion: 0.19
Nodes (10): EventRef, period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates(), test_kst_relative_and_week() (+2 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 52 - "cbr_tools.py"
Cohesion: 0.10
Nodes (22): case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities(), remember_cases(), search_failure_cases() (+14 more)

### Community 53 - "gateway.py"
Cohesion: 0.18
Nodes (10): _ai_models(), enabled(), option(), user_allowed(), default_provider(), preflight(), provider_for_user(), status() (+2 more)

### Community 54 - "test_grounding_exact_wire"
Cohesion: 0.50
Nodes (4): response(), test_grounding_exact_wire(), handler(), test_grounding_reject()

### Community 55 - "test_f06_wire_payload.py"
Cohesion: 0.21
Nodes (9): receiver(), handler(), request(), test_anthropic_contract_preserves_full_evidence(), test_anthropic_mock_receiver_exact_wire_and_budget(), test_fallback_has_own_budget_and_no_unvalidated_send(), test_gemini_actual_http_body_preserves_full_evidence(), test_payload_tamper_rebuild_then_exact_wire() (+1 more)

### Community 56 - "test_direct_agent.py"
Cohesion: 0.06
Nodes (51): clear_faults(), inject_fault(), admin(), client_for(), run_chat(), staff_a(), staff_b(), _ai() (+43 more)

### Community 57 - "ocr.py"
Cohesion: 0.21
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 58 - "get_settings"
Cohesion: 0.05
Nodes (45): get_settings(), Settings, payload_budgets(), AgentError, Budget, _call_log(), _claude(), _compact() (+37 more)

### Community 59 - "ops_bootstrap.py"
Cohesion: 0.11
Nodes (18): register_file(), upload(), CustomerAlias, EquipmentModel, ImportBatch, display_aliases(), _drain(), equipment_site_names() (+10 more)

### Community 60 - "gemini_native.py"
Cohesion: 0.20
Nodes (8): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), fault(), corrupt_once()

### Community 61 - "err"
Cohesion: 0.10
Nodes (37): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+29 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "models.py"
Cohesion: 0.07
Nodes (48): today(), TeamEvent, TeamMember, UserCustomerScope, apply(), current(), fixture(), preview() (+40 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.17
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.10
Nodes (12): DistanceProvider, Location, LocationProvider, rank_candidates(), RoutesMatrixProvider, straight_line(), StraightLineProvider, locate() (+4 more)

### Community 67 - "app/cbr.py"
Cohesion: 0.05
Nodes (70): add_synonym(), CaseFix, failures(), fix_case(), get_settings(), knowledge(), propose_settings(), SettingIn (+62 more)

### Community 68 - "websearch.py"
Cohesion: 0.12
Nodes (13): build_query(), conflicts_with_internal(), get_provider(), injection_flags(), MockSearchProvider, run_web_search(), sanitize(), tier_of() (+5 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "err"
Cohesion: 0.09
Nodes (32): apply(), ApplyIn, hold(), HoldIn, list_holdings(), PartnerIn, PartnersIn, preview() (+24 more)

### Community 71 - "CustomerNote"
Cohesion: 0.18
Nodes (9): customer_detail(), check(), expected_map(), model_class(), get_customer_profile(), CustomerNote, note_label(), visible_notes_clause() (+1 more)

### Community 73 - "models.py"
Cohesion: 0.07
Nodes (25): _job(), list_jobs(), overview(), Base, _memory(), deliver(), sweep(), AuditLog (+17 more)

### Community 74 - "MasterChange.tsx"
Cohesion: 0.47
Nodes (5): MasterChangeCard(), act(), load(), save(), Picker()

### Community 75 - "app/direct_records.py"
Cohesion: 0.35
Nodes (8): fail(), register(), dt(), number(), register_uploaded_document(), scoped(), source_allowed(), source_digest()

### Community 76 - "extract.py"
Cohesion: 0.24
Nodes (12): _closest(), extract(), Extraction, _label_re(), Line, _normalize_field(), page_lines(), _parse_cal_row() (+4 more)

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
Cohesion: 0.24
Nodes (11): execute(), ToolContext, test_material_lot_link_reuses_material_and_respects_scope(), test_exact_inventory_models_with_complete_scoped_counts(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication() (+3 more)

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "worker.py"
Cohesion: 0.24
Nodes (9): claim(), _fail(), _log(), process(), _renew(), run(), JobLog, Page (+1 more)

### Community 86 - "approve_record"
Cohesion: 0.24
Nodes (9): approve_record(), _attrs(), _fields_dict(), norm_values(), approve_verified(), copy_to_data_import(), log(), main() (+1 more)

### Community 87 - "storage.py"
Cohesion: 0.23
Nodes (8): backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage, test_worker_resume_after_interruption()

### Community 88 - "UUID"
Cohesion: 0.10
Nodes (18): RecordRegistration, create_sheet(), submit(), test_explicit_upload_auto_register_valid_only(), test_invalid_source_and_scope(), test_qc_cal_direct_and_review_queue(), assert_quarantined(), force_compact() (+10 more)

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "AgentRun"
Cohesion: 0.25
Nodes (6): _assistant(), _cancelled(), _next_seq(), RunError, start_run(), AgentRun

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
Cohesion: 0.42
Nodes (6): Customer, DeviceEvent, _draft(), test_same_name_customer_needs_confirmation_and_region(), test_staff_creates_customer_and_device_directly(), test_update_still_requires_admin_and_scope_enforced()

### Community 98 - "run_for"
Cohesion: 0.43
Nodes (7): apply(), move(), run_for(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 108 - "test_master_combined.py"
Cohesion: 0.20
Nodes (9): client(), main(), one_chat(), pct(), _book(), test_force_all_mode_and_bulk_reject(), test_master_combined_workbook(), test_same_file_force_mode_resumes_existing_upload() (+1 more)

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
- **23 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `err` to `seed.py`, `schedule_runtime.py`, `runtime.py`, `tools.py`, `versions.py`, `api/practice.py`, `parse_uuid`, `schedule_batch.py`, `api/candidates.py`, `test_release_gate.py`, `jobs.py`, `User`, `schedule_opt.py`, `harness/practical.py`, `context.py`, `agent_calendar.py`, `ServiceReport`, `schedule_mutations.py`, `security.py`, `orchestrator.py`, `claims.py`, `harness/personal.py`, `UUID`, `sales_import.py`, `err`, `audit`, `test_f09_postgres_gate.py`, `gateway.py`, `test_direct_agent.py`, `ops_bootstrap.py`, `err`, `models.py`, `app/cbr.py`, `err`, `CustomerNote`, `models.py`, `app/direct_records.py`, `ToolContext`, `approve_record`, `UUID`, `AgentRun`, `test_master_combined.py`?**
  _High betweenness centrality (0.082) - this node is a cross-community bridge._
- **Are the 109 inferred relationships involving `User` (e.g. with `apply()` and `hold()`) actually correct?**
  _`User` has 109 INFERRED edges - model-reasoned connections that need verification._
- **Should `schedule_runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1092436974789916 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `seed.py`, `runtime.py`, `tools.py`, `gateway.py`, `versions.py`, `err`, `norm_key`, `schedule_batch.py`, `seed.py`, `jobs.py`, `context.py`, `ServiceReport`, `app/asset_reconcile.py`, `security.py`, `harness/personal.py`, `UUID`, `sales_import.py`, `audit`, `gateway.py`, `test_f06_wire_payload.py`, `test_direct_agent.py`, `ocr.py`, `ops_bootstrap.py`, `models.py`, `gemini_grounding.py`, `app/cbr.py`, `websearch.py`, `err`, `TestAIProvider`, `models.py`, `json`, `worker.py`, `_test_ai_setup`, `approve_record`, `storage.py`, `run_for`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._
- **Are the 64 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 64 INFERRED edges - model-reasoned connections that need verification._
- **Should `runtime.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11330049261083744 - nodes in this community are weakly interconnected._
- **Why does `Device` connect `cbr_tools.py` to `runtime.py`, `work_tools.py`, `tools.py`, `err`, `norm_key`, `RecordCandidate`, `parse_uuid`, `api/candidates.py`, `test_release_gate.py`, `schedule_opt.py`, `harness/practical.py`, `context.py`, `record_findings`, `ServiceReport`, `app/asset_reconcile.py`, `security.py`, `ChatSession`, `claims.py`, `harness/personal.py`, `app/integration.py`, `UUID`, `sales_import.py`, `test_direct_agent.py`, `ops_bootstrap.py`, `err`, `models.py`, `app/cbr.py`, `websearch.py`, `err`, `CustomerNote`, `models.py`, `app/direct_records.py`, `ToolContext`, `approve_record`, `UUID`, `Customer`, `test_master_combined.py`?**
  _High betweenness centrality (0.022) - this node is a cross-community bridge._