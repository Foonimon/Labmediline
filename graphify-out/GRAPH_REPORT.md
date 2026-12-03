# Graph Report - Labmediline  (2026-12-03)

## Corpus Check
- 309 files · ~327,187 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 17 file(s) not represented in the graph (top: (none) 7, .diff 6, .ini 1)

## Summary
- 3550 nodes · 12943 edges · 146 communities (123 shown, 23 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 723 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `1b292672`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- ops_readonly.py
- schedule_chat.py
- schedule_batch.py
- runtime.py
- work_tools.py
- tools.py
- test_f06_wire_payload.py
- versions.py
- row
- identify.py
- RecordCandidate
- qs
- api/practice.py
- ui.tsx
- audit
- personal-agent/page.tsx
- api/candidates.py
- seed.py
- test_release_gate.py
- chat/page.tsx
- jobs.py
- User
- re
- Shell.tsx
- errMsg
- err
- harness/practical.py
- context.py
- test_sr_dup_repro.py
- dashboard/page.tsx
- app/sr_transcript.py
- sqlalchemy
- today
- schedule_mutations.py
- MyTodoList.tsx
- app/asset_reconcile.py
- db.py
- orchestrator.py
- ChatSession
- claims.py
- hermes_bridge.py
- cbr_tools.py
- test_rv01_audit.py
- payload.py
- test_qa.py
- err
- test_ops_data.py
- hash_password
- test_f09_postgres_gate.py
- pytest
- package.json
- get
- register_partners
- get_settings
- fingerprint
- backup.py
- test_ai_registers_new_device_when_user_asks
- ocr.py
- direct_agent.py
- test_sr_s3_link.py
- hermes_tools.py
- err
- compilerOptions
- test_h01_s014.py
- gemini_grounding.py
- test_grounding_distance.py
- LocalStorage
- app/cbr.py
- websearch.py
- run_e2e.cjs
- api/master_changes.py
- run_chat
- agent_calendar.py
- Device
- ChatBubble.tsx
- models.py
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
- hermes_bridge.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- mcp
- api
- web
- db
- a29-browser.cjs
- UUID
- hermes_changes.py
- test_hermes_changes.py
- patch_settings
- worker
- deploy
- test_grounding_guard.py
- test_0018_practice.py
- ops_load.py
- run_for
- entrypoint.sh
- test_master_combined.py
- services
- environment
- grounding_guard.py
- test_a33_work_tools.py
- test_asset_reconcile.py
- environment
- tunnel
- json
- hermes/railway.json
- test_hermes_bridge.py
- run_chat
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh
- test_review_discard.py
- check_visit
- register
- load
- ApplyScheduleIn
- Document
- register
- _agg
- JobDeadlineExceeded
- referenced_customer_ids

## God Nodes (most connected - your core abstractions)
1. `User` - 324 edges
2. `get_settings()` - 179 edges
3. `err()` - 135 edges
4. `audit()` - 133 edges
5. `Customer` - 118 edges
6. `allowed_customer_ids()` - 110 edges
7. `Device` - 105 edges
8. `RecordCandidate` - 101 edges
9. `errMsg()` - 94 edges
10. `get()` - 90 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `corrupt_once()` --calls--> `original()`  [INFERRED]
  backend/tests/test_f06_wire_payload.py → backend/app/api/imports.py
- `_backup_summary()` --calls--> `summary()`  [EXTRACTED]
  backend/app/api/ops_readonly.py → backend/app/backup.py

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
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`

## Communities (146 total, 23 thin omitted)

### Community 0 - "ops_readonly.py"
Cohesion: 0.13
Nodes (11): _auth(), _backup_summary(), _ensure_role(), execute_readonly(), _hermes_health(), list_queries(), query(), _rows() (+3 more)

### Community 1 - "schedule_chat.py"
Cohesion: 0.11
Nodes (18): exact_time(), handle(), last_assistant(), own_scope(), previous_refs(), proposal_result(), query(), ScheduleQueryIn (+10 more)

### Community 2 - "schedule_batch.py"
Cohesion: 0.21
Nodes (17): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+9 more)

### Community 3 - "runtime.py"
Cohesion: 0.11
Nodes (19): remember_cases(), new_task(), put_task(), _assistant(), cancel(), _cancelled(), _direct_agent(), _direct_failure_reply() (+11 more)

### Community 4 - "work_tools.py"
Cohesion: 0.08
Nodes (28): ActivityKpiIn, classify_attachment(), ClassifyAttachmentIn, _code(), draft_master_change(), DraftMasterChangeIn, get_activity_kpi(), get_my_activities() (+20 more)

### Community 5 - "tools.py"
Cohesion: 0.11
Nodes (36): get_recommendation(), _active_org_devices(), CalHistoryIn, ConsultationsIn, CustomerProfileIn, _device_checked(), fuzzy_customers(), get_cal_history() (+28 more)

### Community 6 - "test_f06_wire_payload.py"
Cohesion: 0.07
Nodes (21): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+13 more)

### Community 7 - "versions.py"
Cohesion: 0.07
Nodes (44): activate(), create_version(), harness_versions(), HarnessIn, _hv(), regression(), rollback(), activate() (+36 more)

### Community 8 - "row"
Cohesion: 0.17
Nodes (17): jsonable(), row(), batch_detail(), _doc_dict(), document_detail(), _get_doc(), _get_doc_any_role(), list_batches() (+9 more)

### Community 9 - "identify.py"
Cohesion: 0.14
Nodes (18): _resolver(), resolve(), _has(), keywords(), plan(), _switch_customer(), wants_draft(), _alias_rows() (+10 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.09
Nodes (43): new_trace(), approve(), _approve_generic(), _approve_report(), _cand_page(), CandidateError, create_from_chat(), create_from_extraction() (+35 more)

### Community 11 - "qs"
Cohesion: 0.14
Nodes (19): Activities(), iso(), Kpi(), TYPE, Reports(), deletable(), pickDuplicates(), ActivityCard() (+11 more)

### Community 12 - "api/practice.py"
Cohesion: 0.10
Nodes (22): activity_dict(), activity_kpi(), _activity_visible(), confirm_activity(), flagged_activities(), get_activity(), grant_role(), list_activities() (+14 more)

### Community 13 - "ui.tsx"
Cohesion: 0.14
Nodes (40): Analytics(), pct(), ORDER, DirectRecords(), FileDetail(), Monitor(), pct(), Dashboard() (+32 more)

### Community 14 - "audit"
Cohesion: 0.11
Nodes (24): get_request(), retry_request(), parse_uuid(), add_note(), _check_customer(), customer_detail(), customers(), dashboard() (+16 more)

### Community 15 - "personal-agent/page.tsx"
Cohesion: 0.09
Nodes (29): AgentChat(), scrollEnd(), send(), AgentPage(), Alerts(), Brief(), CalendarCard(), dayLabel() (+21 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.11
Nodes (29): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), discard_bulk(), discard_one(), DiscardIn (+21 more)

### Community 17 - "seed.py"
Cohesion: 0.09
Nodes (28): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+20 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.07
Nodes (47): ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage(), uploadFiles() (+39 more)

### Community 20 - "jobs.py"
Cohesion: 0.08
Nodes (26): enqueue_due(), ensure_setting(), execute(), setting(), slot(), on_job_failure(), checkpoint_data(), claim() (+18 more)

### Community 21 - "User"
Cohesion: 0.11
Nodes (34): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), delete_session(), edit_work_record(), get_run() (+26 more)

### Community 22 - "re"
Cohesion: 0.11
Nodes (11): build_draft(), _sentences(), model_keys(), serial_corruption(), CandidateQcRow, majority(), norm(), client() (+3 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.07
Nodes (43): correct(), AssetReconcile(), apply(), hold(), load(), refresh(), regPartners(), upload() (+35 more)

### Community 25 - "err"
Cohesion: 0.07
Nodes (39): apply(), preview(), attach(), attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype() (+31 more)

### Community 26 - "harness/practical.py"
Cohesion: 0.15
Nodes (17): create_task(), CreateTask, fail(), link_task(), LinkTask, patch_task(), PatchTask, _todo_item() (+9 more)

### Community 27 - "context.py"
Cohesion: 0.12
Nodes (28): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+20 more)

### Community 28 - "test_sr_dup_repro.py"
Cohesion: 0.17
Nodes (31): approve(), extract(), make_doc(), reports(), test_r1_same_page_reextract_reuses_lineage_and_revises_report(), test_r2_same_page_reextract_with_ocr_variance_must_not_create_second_report(), test_r2b_superseded_old_version_cannot_be_approved_and_old_candidate_does_not_revert(), test_r2c_rejected_lineage_is_not_continued() (+23 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "app/sr_transcript.py"
Cohesion: 0.12
Nodes (21): clean(), clean_date(), extra_fields(), marker(), parse_pptx(), _pdf_pages(), _region(), _shapes() (+13 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (32): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+24 more)

### Community 32 - "today"
Cohesion: 0.11
Nodes (24): overview(), setting_dict(), list_tasks(), team_preview(), issues(), build(), _task(), _who() (+16 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.15
Nodes (19): acknowledge(), _actor_agent(), _agents_for_members(), Change, _customer(), _guard_destination(), _labels(), _new_assignee() (+11 more)

### Community 34 - "MyTodoList.tsx"
Cohesion: 0.09
Nodes (29): bucket(), dayDiff(), dueLabel(), MyTodoList(), add(), check(), commit(), revert() (+21 more)

### Community 35 - "app/asset_reconcile.py"
Cohesion: 0.11
Nodes (18): hold(), HoldIn, refresh(), apply(), _dir(), hold_rows(), load_upload(), _model_same() (+10 more)

### Community 36 - "db.py"
Cohesion: 0.07
Nodes (16): _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent(), session() (+8 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.08
Nodes (31): overview(), AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state() (+23 more)

### Community 38 - "ChatSession"
Cohesion: 0.09
Nodes (22): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+14 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "hermes_bridge.py"
Cohesion: 0.19
Nodes (6): Breaker, _cfg(), gate(), health(), HermesUnavailable, instruct()

### Community 41 - "cbr_tools.py"
Cohesion: 0.10
Nodes (19): parts_of(), _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities() (+11 more)

### Community 42 - "test_rv01_audit.py"
Cohesion: 0.13
Nodes (21): install(), run(), text(), test_direct_agent_persists_case_order_for_followups(), test_daily_report_uses_own_data_in_internal_session(), test_direct_agent_calls_prepare_visit(), test_session_isolation_and_restore(), _attach_and_read() (+13 more)

### Community 43 - "payload.py"
Cohesion: 0.13
Nodes (19): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode() (+11 more)

### Community 44 - "test_qa.py"
Cohesion: 0.12
Nodes (20): aggregate(), resolve_equipment_model(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_cbr_statistics_exact(), test_combined_action_not_attributed() (+12 more)

### Community 45 - "err"
Cohesion: 0.14
Nodes (16): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+8 more)

### Community 46 - "test_ops_data.py"
Cohesion: 0.09
Nodes (19): detect_models(), SalesLine, normalize_name(), category(), _date(), import_file(), name_index(), _num() (+11 more)

### Community 47 - "hash_password"
Cohesion: 0.22
Nodes (10): change_password(), create_user(), _dict(), list_users(), PasswordIn, patch_user(), reset_password(), _temp_password() (+2 more)

### Community 48 - "test_f09_postgres_gate.py"
Cohesion: 0.44
Nodes (9): activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass(), test_pg_real_replay_savepoint_activation_and_rollback() (+1 more)

### Community 49 - "pytest"
Cohesion: 0.19
Nodes (10): EventRef, period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates(), test_kst_relative_and_week() (+2 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "get"
Cohesion: 0.12
Nodes (25): list_holdings(), list_candidates(), tools(), Paging, records(), tasks(), list_documents(), file_rows() (+17 more)

### Community 52 - "register_partners"
Cohesion: 0.25
Nodes (5): ApplyIn, PartnerIn, PartnersIn, register_partners(), register_partners()

### Community 53 - "get_settings"
Cohesion: 0.07
Nodes (26): _ai_models(), auth_config(), _test_ai(), get_settings(), Settings, availability(), job_id_for(), recover_interrupted() (+18 more)

### Community 54 - "fingerprint"
Cohesion: 0.16
Nodes (26): planning_allowed(), confirm_pending(), create_candidate(), existing_candidate(), get_event(), propose(), shared_event(), event_visible() (+18 more)

### Community 55 - "backup.py"
Cohesion: 0.14
Nodes (16): _as_postgres(), available(), backup_dir(), due(), dump(), _fingerprint(), last_check(), _libpq_env() (+8 more)

### Community 56 - "test_ai_registers_new_device_when_user_asks"
Cohesion: 0.19
Nodes (14): _call(), _gemini_script(), _last_tool(), test_ai_registers_new_device_when_user_asks(), s1(), s2(), s3(), s1() (+6 more)

### Community 57 - "ocr.py"
Cohesion: 0.14
Nodes (18): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+10 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.09
Nodes (23): AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec(), _gemini() (+15 more)

### Community 59 - "test_sr_s3_link.py"
Cohesion: 0.18
Nodes (18): processing_origin(), _keep_transcript_text(), assert_one_lineage_per_page(), by_page(), _dates(), import_ppt(), ocr_text(), ppt_slide() (+10 more)

### Community 60 - "hermes_tools.py"
Cohesion: 0.15
Nodes (17): recent_changes(), blocked_codes(), call(), ChatListIn, ChatReadIn, daily_report(), DaysIn, direct_registrations() (+9 more)

### Community 61 - "err"
Cohesion: 0.14
Nodes (18): make(), submit_master_change(), apply(), _clean(), _cur_value(), detect(), duplicate_suspects(), grant_creator_scope() (+10 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_h01_s014.py"
Cohesion: 0.08
Nodes (44): AuditLog, CustomerAlias, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals() (+36 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.14
Nodes (11): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url(), response() (+3 more)

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.11
Nodes (12): DistanceProvider, Location, LocationProvider, rank_candidates(), RoutesMatrixProvider, straight_line(), StraightLineProvider, locate() (+4 more)

### Community 67 - "app/cbr.py"
Cohesion: 0.07
Nodes (47): add_synonym(), CaseFix, failures(), fix_case(), get_settings(), knowledge(), propose_settings(), SettingIn (+39 more)

### Community 68 - "websearch.py"
Cohesion: 0.08
Nodes (19): _domain(), _parse(), _sanitize(), WebSearchTool, AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider() (+11 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "api/master_changes.py"
Cohesion: 0.23
Nodes (16): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+8 more)

### Community 71 - "run_chat"
Cohesion: 0.28
Nodes (15): _call(), _chat(), handler(), _last(), _search(), test_checkbox_off_hides_tool_and_says_off(), test_checkbox_on_exposes_web_search_and_strips_pii(), test_injection_snippet_hidden_not_replaced() (+7 more)

### Community 72 - "agent_calendar.py"
Cohesion: 0.17
Nodes (14): change_history_visible(), EventIn, get_members(), history_visible(), normalized_department(), plan_rows(), proposal_message(), ProposalIn (+6 more)

### Community 73 - "Device"
Cohesion: 0.14
Nodes (21): _qc_query(), _last_checked(), trusted(), build(), prepare(), _terminal(), overview(), CalEvent (+13 more)

### Community 74 - "ChatBubble.tsx"
Cohesion: 0.25
Nodes (11): Account(), save(), Changes(), MasterChangeCard(), act(), load(), save(), MC_STATUS (+3 more)

### Community 75 - "models.py"
Cohesion: 0.05
Nodes (45): BatchApply, BatchMove, BatchPreview, PlanningIn, RuleIn, Base, dashboard_changes(), occupied_parts() (+37 more)

### Community 76 - "extract.py"
Cohesion: 0.16
Nodes (16): flag(), _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row() (+8 more)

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
Cohesion: 0.23
Nodes (9): execute(), EquipmentModel, test_exact_inventory_models_with_complete_scoped_counts(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication(), test_scope_limited_staff_sees_only_allowed_customers() (+1 more)

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "app/integration.py"
Cohesion: 0.08
Nodes (34): field_names(), required_fields(), _label_re(), norm_key(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page() (+26 more)

### Community 86 - "approve_record"
Cohesion: 0.14
Nodes (15): approve_record(), _attrs(), _fields_dict(), _memory(), norm_values(), record_findings(), cust_findings(), dev_findings() (+7 more)

### Community 87 - "test_continuity.py"
Cohesion: 0.29
Nodes (15): claim_and_process(), clear_faults(), drain(), inject_fault(), _ai(), _assistant_count(), _db(), _expire() (+7 more)

### Community 88 - "hermes_bridge.py"
Cohesion: 0.24
Nodes (13): summary(), _backup_summary(), failed_documents(), failed_jobs(), killed(), mcp_call(), _mcp_call(), propose() (+5 more)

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
Nodes (13): ChatMsg, decide(), DecideIn, instruct(), InstructIn, kill(), KillIn, mcp() (+5 more)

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
Cohesion: 0.12
Nodes (17): resume_choice(), DeviceEvent, _draft(), test_same_name_customer_needs_confirmation_and_region(), test_staff_creates_customer_and_device_directly(), test_update_still_requires_admin_and_scope_enforced(), assert_quarantined(), force_compact() (+9 more)

### Community 98 - "hermes_changes.py"
Cohesion: 0.24
Nodes (9): add_customer_alias(), AliasIn, describe(), GateClosed, _record(), retry_failed_document(), RetryDocIn, rollback_change() (+1 more)

### Community 99 - "test_hermes_changes.py"
Cohesion: 0.26
Nodes (10): _agent(), change(), opened(), test_alias_change_audited_and_rolled_back(), test_disabled_by_default_gate_reports_reasons(), test_document_retry_and_rollback_in_one_transaction(), test_gate_requires_recent_backup_and_restore(), test_kill_switch_blocks_even_rollback() (+2 more)

### Community 100 - "patch_settings"
Cohesion: 0.29
Nodes (7): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), patch_settings(), personal_chat(), SettingsPatch

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "test_grounding_guard.py"
Cohesion: 0.39
Nodes (5): _msg_for(), gemini_on(), _assistant(), test_grounded_answer_masked_for_admin_but_visible_to_asker(), test_non_grounded_answers_and_staff_messages_unchanged_for_reviewers()

### Community 104 - "test_0018_practice.py"
Cohesion: 0.21
Nodes (11): _cid(), _new_activity(), test_activity_draft_from_chat_confirm_by_performer_only(), test_activity_kpi_counts_confirmed_only_and_null_time_not_zero(), test_ai_review_off_by_default_keeps_pending(), test_ai_review_read_only_flags_unsupported_values(), test_dot_overview_sections_and_no_auto_changes(), test_material_lot_link_reuses_material_and_respects_scope() (+3 more)

### Community 105 - "ops_load.py"
Cohesion: 0.18
Nodes (11): Agent, Org, UserCustomerScope, hash_password(), main(), main(), init(), log() (+3 more)

### Community 106 - "run_for"
Cohesion: 0.60
Nodes (6): apply(), move(), run_for(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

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

### Community 111 - "grounding_guard.py"
Cohesion: 0.25
Nodes (6): for_viewer(), is_grounded(), scrub(), strip_blocks(), _web(), test_hermes_tool_output_never_carries_web_results()

### Community 112 - "test_a33_work_tools.py"
Cohesion: 0.35
Nodes (13): call(), tool_status(), block(), _done(), _drafts(), _email(), install(), run() (+5 more)

### Community 114 - "test_asset_reconcile.py"
Cohesion: 0.26
Nodes (7): _cust(), _ledger(), test_date_converted_serial_is_not_registered(), test_partner_registration_hold_and_ai_register(), step(), test_reconcile_preview_and_selected_apply(), test_stale_preview_is_not_applied()

### Community 115 - "environment"
Cohesion: 0.40
Nodes (5): environment, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ

### Community 116 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

### Community 117 - "json"
Cohesion: 0.13
Nodes (14): main(), start(), main(), main(), psql(), sh(), test_audit_read_only_counts_only(), is_server_ready() (+6 more)

### Community 118 - "hermes/railway.json"
Cohesion: 0.25
Nodes (7): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyType, $schema

### Community 120 - "test_hermes_bridge.py"
Cohesion: 0.11
Nodes (22): SessionWorkRecord, admin(), client_for(), staff_a(), staff_b(), test_hermes_mcp_exit_scrubs_any_tool_result(), cfg(), rpc() (+14 more)

### Community 121 - "run_chat"
Cohesion: 0.10
Nodes (19): run_chat(), _anthropic_sse(), handler(), _last_assistant(), test_all_staff_ai_and_no_rule_engine(), test_attachment_in_history_and_ocr_text_readable(), handler(), test_call_timeout_moves_to_next_model() (+11 more)

### Community 135 - "test_review_discard.py"
Cohesion: 0.50
Nodes (7): _ids(), _make(), _session(), test_admin_discards_pending_and_audit(), test_approved_cannot_be_discarded(), test_duplicates_and_bulk_discard(), test_staff_cannot_discard()

### Community 136 - "check_visit"
Cohesion: 0.39
Nodes (8): applicable(), check_visit(), forbidden(), recommendation(), blockers(), candidate(), visit_ok(), unresolved()

### Community 137 - "register"
Cohesion: 0.52
Nodes (7): rows_of(), fail(), register(), dt(), number(), scoped(), source_digest()

### Community 138 - "load"
Cohesion: 0.18
Nodes (9): backup_run(), BackupRunIn, load(), _read(), reject_pending(), RejectIn, start_background(), prog() (+1 more)

### Community 141 - "Document"
Cohesion: 0.07
Nodes (39): finish_batch(), register_file(), upload(), approve_verified(), customer_master(), file_detail(), _folder(), folder_import() (+31 more)

### Community 143 - "_agg"
Cohesion: 0.67
Nodes (4): _agg(), _allowed(), cbr_similar_cases(), cbr_validate_sources()

## Knowledge Gaps
- **5 isolated node(s):** `API_SERVER_ENABLED`, `API_SERVER_HOST`, `API_SERVER_PORT`, `HERMES_HOME`, `USER`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 996 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **23 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `schedule_chat.py`, `schedule_batch.py`, `runtime.py`, `tools.py`, `versions.py`, `row`, `test_review_discard.py`, `load`, `RecordCandidate`, `api/practice.py`, `Document`, `audit`, `api/candidates.py`, `seed.py`, `test_release_gate.py`, `jobs.py`, `err`, `harness/practical.py`, `context.py`, `test_sr_dup_repro.py`, `app/sr_transcript.py`, `today`, `app/asset_reconcile.py`, `db.py`, `orchestrator.py`, `claims.py`, `hermes_bridge.py`, `test_rv01_audit.py`, `test_qa.py`, `err`, `test_ops_data.py`, `hash_password`, `test_f09_postgres_gate.py`, `get`, `register_partners`, `get_settings`, `test_sr_s3_link.py`, `hermes_tools.py`, `err`, `test_h01_s014.py`, `test_grounding_distance.py`, `app/cbr.py`, `websearch.py`, `api/master_changes.py`, `agent_calendar.py`, `Device`, `models.py`, `ToolContext`, `approve_record`, `hermes_bridge.py`, `mcp`, `UUID`, `hermes_changes.py`, `test_hermes_changes.py`, `patch_settings`, `test_grounding_guard.py`, `test_0018_practice.py`, `ops_load.py`, `test_master_combined.py`, `test_a33_work_tools.py`, `test_asset_reconcile.py`, `test_hermes_bridge.py`, `run_chat`?**
  _High betweenness centrality (0.096) - this node is a cross-community bridge._
- **Are the 89 inferred relationships involving `User` (e.g. with `apply()` and `hold()`) actually correct?**
  _`User` has 89 INFERRED edges - model-reasoned connections that need verification._
- **What connects `API_SERVER_ENABLED`, `API_SERVER_HOST`, `API_SERVER_PORT` to the rest of the system?**
  _5 weakly-connected nodes found - possible missing edges._
- **Should `ops_readonly.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13157894736842105 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `ops_readonly.py`, `schedule_batch.py`, `tools.py`, `test_f06_wire_payload.py`, `versions.py`, `Document`, `seed.py`, `jobs.py`, `err`, `context.py`, `today`, `app/asset_reconcile.py`, `db.py`, `hermes_bridge.py`, `test_rv01_audit.py`, `payload.py`, `test_qa.py`, `test_ops_data.py`, `hash_password`, `backup.py`, `ocr.py`, `direct_agent.py`, `hermes_tools.py`, `test_h01_s014.py`, `gemini_grounding.py`, `test_grounding_distance.py`, `websearch.py`, `run_chat`, `models.py`, `json`, `_test_ai_setup`, `test_continuity.py`, `hermes_bridge.py`, `mcp`, `hermes_changes.py`, `test_hermes_changes.py`, `test_grounding_guard.py`, `test_0018_practice.py`, `ops_load.py`, `test_a33_work_tools.py`, `json`, `test_hermes_bridge.py`, `run_chat`?**
  _High betweenness centrality (0.065) - this node is a cross-community bridge._
- **Should `schedule_chat.py` be split into smaller, more focused modules?**
  _Cohesion score 0.10846560846560846 - nodes in this community are weakly interconnected._
- **Why does `audit()` connect `audit` to `schedule_batch.py`, `runtime.py`, `work_tools.py`, `versions.py`, `row`, `register`, `load`, `RecordCandidate`, `api/practice.py`, `Document`, `api/candidates.py`, `jobs.py`, `User`, `err`, `harness/practical.py`, `app/sr_transcript.py`, `app/asset_reconcile.py`, `db.py`, `hermes_bridge.py`, `err`, `hash_password`, `get`, `get_settings`, `fingerprint`, `backup.py`, `ocr.py`, `hermes_tools.py`, `err`, `test_h01_s014.py`, `app/cbr.py`, `api/master_changes.py`, `agent_calendar.py`, `Device`, `models.py`, `app/integration.py`, `hermes_bridge.py`, `mcp`, `hermes_changes.py`, `patch_settings`, `ops_load.py`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._