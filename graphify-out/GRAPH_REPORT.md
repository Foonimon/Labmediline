# Graph Report - Labmediline  (2026-12-09)

## Corpus Check
- 355 files · ~387,680 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 17 file(s) not represented in the graph (top: (none) 7, .diff 6, .ini 1)

## Summary
- 4268 nodes · 16266 edges · 173 communities (142 shown, 31 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1408 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `87ab4acf`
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
- ChatSession
- re
- RecordCandidate
- qs
- api/practice.py
- ui.tsx
- Customer
- personal-agent/page.tsx
- api/candidates.py
- seed.py
- test_release_gate.py
- chat/page.tsx
- jobs.py
- User
- clean_master.py
- Shell.tsx
- errMsg
- attachments.py
- harness/practical.py
- context.py
- test_sr_dup_repro.py
- dashboard/page.tsx
- app/sr_transcript.py
- sqlalchemy
- harness/personal.py
- schedule_mutations.py
- MyTodoList.tsx
- app/asset_reconcile.py
- db.py
- orchestrator.py
- work_records.py
- claims.py
- hermes_bridge.py
- cbr_tools.py
- test_rv01_audit.py
- payload.py
- test_qa.py
- err
- test_ops_data.py
- audit
- test_report_pdf_email.py
- pytest
- package.json
- test_comparison_import.py
- test_pilot_manual_stage1.py
- get_settings
- TeamEvent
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
- MemoryVersion
- run_chat
- auth.py
- test_a32_direct_records.py
- useMe
- models.py
- extract.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- WorkActivity
- ToolContext
- deploy
- app/integration.py
- _test_ai_setup
- Outbox
- test_continuity.py
- test_ai.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- mcp
- api
- web
- db
- a29-browser.cjs
- test_wp01_scope_history.py
- hermes_changes.py
- test_hermes_changes.py
- client_for
- worker
- deploy
- test_sr_page_split.py
- test_0018_practice.py
- ops_bootstrap.py
- app/sr_reprocess.py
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
- test_rec03_context.py
- UUID
- datetime
- qa_n10_upgrade.py
- err
- gemini_web.py
- Document
- CustomerNote
- WorkJob
- test_direct_register_chat_sr.py
- test_sr_transcript.py
- sales_import.py
- sqlalchemy_dialects
- test_undated_schedule_drop.py
- rec09_pages.cjs
- update_work_record
- search_manuals
- test_c16_agent_workspace.py
- RulesExtractor
- 0015_practical_personal.py
- Budget
- task_status.py
- test_master_changes.py
- 0018_roles_materials_activities.py
- RoutesMatrixProvider
- test_grounding_exact_wire
- 0017_direct_registration.py
- AnthropicWebSearchProvider
- 0004_work_continuity_jobs_context_.py
- 0009_sales_lines_reference.py
- 0010_user_ai_flag_and_password_change.py
- 0011_customer_notes.py
- 0012_team_dashboard.py
- 0013_org_symptom_dictionary.py
- 0020_comparison_studies.py
- AnthropicStructuredExtractor

## God Nodes (most connected - your core abstractions)
1. `User` - 427 edges
2. `get_settings()` - 230 edges
3. `Customer` - 192 edges
4. `audit()` - 169 edges
5. `err()` - 163 edges
6. `Device` - 145 edges
7. `RecordCandidate` - 143 edges
8. `allowed_customer_ids()` - 138 edges
9. `Document` - 129 edges
10. `errMsg()` - 111 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `resolve()` --uses--> `User`  [INFERRED]
  backend/app/activity_participants.py → backend/app/models.py
- `check_target()` --indirect_call--> `models()`  [INFERRED]
  backend/app/activity_participants.py → backend/app/api/integration.py
- `list_studies()` --uses--> `User`  [INFERRED]
  backend/app/api/comparisons.py → backend/app/models.py

## Import Cycles
- 2-file cycle: `backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/cbr.py`
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 3-file cycle: `backend/app/harness/direct_agent.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 3-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 3-file cycle: `backend/app/harness/runtime.py -> backend/app/hermes_verify.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 3-file cycle: `backend/app/candidates.py -> backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/candidates.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 4-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/memory_tools.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/harness/direct_agent.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/direct_agent.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/harness/schedule_mutations.py -> backend/app/harness/schedule_runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/agent_calendar.py`
- 5-file cycle: `backend/app/cbr.py -> backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/cbr_tools.py -> backend/app/cbr.py`
- 5-file cycle: `backend/app/direct_records.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/direct_records.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/memory_tools.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/schedule_mutations.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py`
- 5-file cycle: `backend/app/harness/agent_calendar.py -> backend/app/jobs.py -> backend/app/harness/runtime.py -> backend/app/harness/h01.py -> backend/app/harness/tools.py -> backend/app/harness/agent_calendar.py`

## Communities (173 total, 31 thin omitted)

### Community 0 - "ops_readonly.py"
Cohesion: 0.15
Nodes (10): _auth(), _cmp_status(), _ensure_role(), execute_readonly(), _hermes_health(), list_queries(), query(), _rows() (+2 more)

### Community 1 - "schedule_chat.py"
Cohesion: 0.10
Nodes (22): get_members(), normalized_department(), roster(), handle(), last_assistant(), normalized_label(), own_scope(), previous_refs() (+14 more)

### Community 2 - "schedule_batch.py"
Cohesion: 0.13
Nodes (31): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+23 more)

### Community 3 - "runtime.py"
Cohesion: 0.10
Nodes (27): new_trace(), _customer_ids(), revoked(), new_task(), put_task(), _assistant(), cancel(), _cancelled() (+19 more)

### Community 4 - "work_tools.py"
Cohesion: 0.08
Nodes (32): get_recommendation(), get_practical_tasks(), _out(), ActivityKpiIn, ActivityLinkIn, classify_attachment(), ClassifyAttachmentIn, _code() (+24 more)

### Community 5 - "tools.py"
Cohesion: 0.06
Nodes (49): EventIn, ProposalIn, RecommendIn, RosterIn, lookup(), search_shared_knowledge(), _active_org_devices(), CalHistoryIn (+41 more)

### Community 6 - "test_f06_wire_payload.py"
Cohesion: 0.08
Nodes (19): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+11 more)

### Community 7 - "versions.py"
Cohesion: 0.06
Nodes (58): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+50 more)

### Community 8 - "ChatSession"
Cohesion: 0.07
Nodes (45): history(), memory_context(), approved(), ask_hermes(), AskHermesIn, execute_delegate(), _run_msgs(), save_chat_knowledge() (+37 more)

### Community 9 - "re"
Cohesion: 0.09
Nodes (31): register_partners(), build_draft(), _sentences(), detect_models(), _has(), keywords(), model_keys(), plan() (+23 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.06
Nodes (59): _doc_reasons(), _origin(), _page_key(), approve(), _approve_generic(), _approve_report(), _cand_page(), CandidateError (+51 more)

### Community 11 - "qs"
Cohesion: 0.13
Nodes (22): Comparisons(), Convert(), go(), DocDetail(), act(), refresh(), deletable(), pickDuplicates() (+14 more)

### Community 12 - "api/practice.py"
Cohesion: 0.10
Nodes (25): activity_dict(), activity_kpi(), _activity_visible(), _co(), confirm_activity(), flagged_activities(), get_activity(), grant_role() (+17 more)

### Community 13 - "ui.tsx"
Cohesion: 0.11
Nodes (45): Analytics(), pct(), ORDER, FileDetail(), Monitor(), pct(), Dashboard(), CaseDetail() (+37 more)

### Community 14 - "Customer"
Cohesion: 0.05
Nodes (63): targets(), add_note(), cal(), _can_edit_report(), _check_customer(), customer_detail(), customers(), dashboard() (+55 more)

### Community 15 - "personal-agent/page.tsx"
Cohesion: 0.07
Nodes (41): AgentChat(), scrollEnd(), send(), AgentPage(), Alerts(), Brief(), CalendarCard(), dayLabel() (+33 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.14
Nodes (23): approve(), ApproveIn, candidate_dict(), customer_options(), discard_bulk(), discard_one(), DiscardIn, DiscardOneIn (+15 more)

### Community 17 - "seed.py"
Cohesion: 0.07
Nodes (27): _grid(), _p(), PdfFontMissing, _register_fonts(), render_service_report_pdf(), _styles(), consultations(), customers() (+19 more)

### Community 18 - "test_release_gate.py"
Cohesion: 0.25
Nodes (3): test_required_retrieval_answer_set_zero_missing(), test_verify_flag_without_value_change(), test_work_record_status_follows_corrected_version()

### Community 19 - "chat/page.tsx"
Cohesion: 0.08
Nodes (38): ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send(), stage(), uploadFiles() (+30 more)

### Community 20 - "jobs.py"
Cohesion: 0.09
Nodes (22): execute(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue(), _enqueue_sweep(), _fail() (+14 more)

### Community 21 - "User"
Cohesion: 0.06
Nodes (66): list_holdings(), failures(), get_request(), get_settings(), knowledge(), propose_settings(), retry_request(), symptoms() (+58 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.08
Nodes (34): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+26 more)

### Community 24 - "errMsg"
Cohesion: 0.05
Nodes (63): Account(), save(), correct(), AssetReconcile(), apply(), hold(), load(), refresh() (+55 more)

### Community 25 - "attachments.py"
Cohesion: 0.09
Nodes (24): apply(), ApplyIn, hold(), HoldIn, PartnerIn, PartnersIn, preview(), refresh() (+16 more)

### Community 26 - "harness/practical.py"
Cohesion: 0.19
Nodes (13): create_task(), CreateTask, fail(), get_task(), history(), link_task(), LinkTask, list_tasks() (+5 more)

### Community 27 - "context.py"
Cohesion: 0.14
Nodes (22): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+14 more)

### Community 28 - "test_sr_dup_repro.py"
Cohesion: 0.21
Nodes (23): test_af14_revision_rebuilds_cbr_and_versions_shared_memory(), test_org_isolation(), approve(), extract(), make_doc(), reports(), test_r1_same_page_reextract_reuses_lineage_and_revises_report(), test_r2_same_page_reextract_with_ocr_variance_must_not_create_second_report() (+15 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.10
Nodes (37): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+29 more)

### Community 30 - "app/sr_transcript.py"
Cohesion: 0.17
Nodes (14): original_path(), clean(), extra_fields(), import_transcript(), marker(), parse_pptx(), _pdf_pages(), _region() (+6 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.25
Nodes (10): downgrade(), upgrade(), downgrade(), upgrade(), downgrade(), fk(), stamp(), upgrade() (+2 more)

### Community 32 - "harness/personal.py"
Cohesion: 0.10
Nodes (25): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), overview(), patch_settings(), personal_chat(), setting_dict() (+17 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.12
Nodes (26): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, Change, _customer() (+18 more)

### Community 34 - "MyTodoList.tsx"
Cohesion: 0.12
Nodes (24): bucket(), dayDiff(), dueLabel(), MyTodoList(), check(), commit(), revert(), setOf() (+16 more)

### Community 35 - "app/asset_reconcile.py"
Cohesion: 0.14
Nodes (16): apply(), _dir(), hold_rows(), load_upload(), _model_same(), parse_ledger(), partner_candidates(), partner_clean() (+8 more)

### Community 36 - "db.py"
Cohesion: 0.07
Nodes (27): CaseFix, SettingIn, SynIn, register(), RegisterIn, _load(), _pdf(), _recent_sends() (+19 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.09
Nodes (31): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context() (+23 more)

### Community 38 - "work_records.py"
Cohesion: 0.24
Nodes (10): current(), json_schema(), _messages_since(), _open_record(), staff_edit(), submit(), update_from_conversation(), split_hospital() (+2 more)

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (53): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+45 more)

### Community 40 - "hermes_bridge.py"
Cohesion: 0.11
Nodes (24): kill(), status(), _backup_summary(), Breaker, _call(), _cfg(), decide(), delegate() (+16 more)

### Community 41 - "cbr_tools.py"
Cohesion: 0.10
Nodes (17): _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, _out(), _related_identities(), remember_cases(), search_failure_cases() (+9 more)

### Community 42 - "test_rv01_audit.py"
Cohesion: 0.09
Nodes (43): call(), install(), run(), text(), tool_status(), _cids(), test_configured_cap_ends_with_answer_not_failure(), test_identical_repeats_not_reexecuted_and_answer_forced() (+35 more)

### Community 43 - "payload.py"
Cohesion: 0.14
Nodes (18): tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode(), evidence_json() (+10 more)

### Community 44 - "test_qa.py"
Cohesion: 0.12
Nodes (17): resolve_equipment_model(), _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated(), test_dictionary_versioning() (+9 more)

### Community 45 - "err"
Cohesion: 0.14
Nodes (21): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+13 more)

### Community 46 - "test_ops_data.py"
Cohesion: 0.12
Nodes (10): test_admin_apply_now_direct_edit(), test_admin_user_management_ai_flag_and_password(), test_detect_models_real_style_names(), test_device_source_check_flags_category_mismatch(), test_display_forms_and_tags(), test_normalize_name_rules(), test_ops_init_creates_admin_only_on_empty_db(), test_ops_load_refuses_demo_db() (+2 more)

### Community 47 - "audit"
Cohesion: 0.10
Nodes (28): parse_uuid(), approve_document(), approve_study(), convert(), convertible(), DocLinkIn, document_detail(), get_study() (+20 more)

### Community 48 - "test_report_pdf_email.py"
Cohesion: 0.06
Nodes (16): _addr(), EmailReq, mail_configured(), MailNotConfigured, MailSendError, send_mail(), valid_email(), _audits() (+8 more)

### Community 49 - "pytest"
Cohesion: 0.16
Nodes (12): EventRef, exact_time(), period_range(), resolve_event(), ScheduleRange, test_afternoon(), test_follows_prior_order_not_new_order(), test_invalid_dates() (+4 more)

### Community 50 - "package.json"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 51 - "test_comparison_import.py"
Cohesion: 0.07
Nodes (26): add_result(), check_value(), chunks(), _doc_customer(), enqueue(), execute(), _lines(), match_customer() (+18 more)

### Community 52 - "test_pilot_manual_stage1.py"
Cohesion: 0.12
Nodes (22): recompute_validity(), detect_manual_version(), KnowledgeChunk, KnowledgeDocument, _ctx(), _mk_doc(), _page(), _scan_pdf() (+14 more)

### Community 53 - "get_settings"
Cohesion: 0.07
Nodes (23): get_settings(), Settings, availability(), lifespan(), Org, default_provider(), status(), api_key() (+15 more)

### Community 54 - "TeamEvent"
Cohesion: 0.12
Nodes (33): change_history_visible(), confirm_pending(), create_candidate(), existing_candidate(), get_event(), history_visible(), plan_rows(), proposal_message() (+25 more)

### Community 55 - "backup.py"
Cohesion: 0.14
Nodes (16): _as_postgres(), available(), backup_dir(), due(), dump(), _fingerprint(), last_check(), _libpq_env() (+8 more)

### Community 56 - "test_ai_registers_new_device_when_user_asks"
Cohesion: 0.19
Nodes (15): _call(), _gemini_script(), _last_tool(), test_ai_registers_new_device_when_user_asks(), s1(), s2(), s3(), test_gemini_direct_uses_db_tools_and_general_knowledge() (+7 more)

### Community 57 - "ocr.py"
Cohesion: 0.13
Nodes (19): _deskew_angle(), _deskew_wide(), flatten_binarize(), is_blank_image(), OcrError, _osd_rotation(), _otsu(), page_count() (+11 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.06
Nodes (34): AgentError, _call_log(), _claude(), _compact(), confirmed_context(), ctx_allowed_tools(), _exec(), _gemini() (+26 more)

### Community 59 - "test_sr_s3_link.py"
Cohesion: 0.23
Nodes (16): assert_one_lineage_per_page(), by_page(), _dates(), import_ppt(), ocr_text(), ppt_slide(), register_doc(), reports_of() (+8 more)

### Community 60 - "hermes_tools.py"
Cohesion: 0.13
Nodes (22): recent_changes(), blocked_codes(), ChangesIn, ChatListIn, ChatReadIn, daily_report(), DaysIn, _delegation_open() (+14 more)

### Community 61 - "err"
Cohesion: 0.10
Nodes (35): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+27 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_h01_s014.py"
Cohesion: 0.09
Nodes (40): today(), UserCustomerScope, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals() (+32 more)

### Community 64 - "gemini_grounding.py"
Cohesion: 0.18
Nodes (7): GeminiWebSearchProvider, GeminiGrounding, exchange(), GroundingError, GroundingResult, parse_response(), public_url()

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.13
Nodes (11): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate(), locs() (+3 more)

### Community 66 - "LocalStorage"
Cohesion: 0.12
Nodes (8): backend(), detect_mime(), LocalStorage, save_original(), StorageBackend, SupabaseStorage, main(), _norm()

### Community 67 - "app/cbr.py"
Cohesion: 0.11
Nodes (28): fix_case(), aggregate(), _apply_revisions(), _case_query(), case_rows(), classify_outcome(), error_code_of(), extract_guidelines() (+20 more)

### Community 68 - "websearch.py"
Cohesion: 0.14
Nodes (10): build_query(), conflicts_with_internal(), get_provider(), MockSearchProvider, run_web_search(), sanitize(), tier_of(), UnavailableSearchProvider (+2 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "MemoryVersion"
Cohesion: 0.11
Nodes (18): delete_knowledge(), edit_knowledge(), EditIn, from_message(), FromMessageIn, list_knowledge(), _manager(), edit_report() (+10 more)

### Community 71 - "run_chat"
Cohesion: 0.18
Nodes (21): _msg_for(), _call(), _chat(), handler(), gemini_on(), _last(), _search(), test_checkbox_off_hides_tool_and_says_off() (+13 more)

### Community 72 - "auth.py"
Cohesion: 0.12
Nodes (17): _ai_models(), auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict() (+9 more)

### Community 73 - "test_a32_direct_records.py"
Cohesion: 0.17
Nodes (12): CalEvent, CandidateQcRow, QcResult, client(), main(), norm(), traverse(), create_sheet() (+4 more)

### Community 74 - "useMe"
Cohesion: 0.13
Nodes (23): Activities(), iso(), Kpi(), TYPE, Changes(), ActivityCard(), CoPerformers(), hm() (+15 more)

### Community 75 - "models.py"
Cohesion: 0.07
Nodes (28): Base, add_link(), base(), create(), event_dict(), link_allowed(), links(), own_task() (+20 more)

### Community 76 - "extract.py"
Cohesion: 0.10
Nodes (25): _closest(), extract(), Extraction, Line, norm_text(), _normalize_field(), page_lines(), _parse_cal_row() (+17 more)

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

### Community 81 - "WorkActivity"
Cohesion: 0.13
Nodes (14): check_target(), co_ids(), co_list(), department_clause(), participant_clause(), participants(), resolve(), record_activity() (+6 more)

### Community 82 - "ToolContext"
Cohesion: 0.36
Nodes (7): execute(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication(), test_scope_limited_staff_sees_only_allowed_customers(), test_similar_model_only_as_related_tier_and_expansion_flagged()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "app/integration.py"
Cohesion: 0.07
Nodes (36): field_names(), required_fields(), _label_re(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel() (+28 more)

### Community 86 - "Outbox"
Cohesion: 0.53
Nodes (4): _memory(), deliver(), sweep(), Outbox

### Community 87 - "test_continuity.py"
Cohesion: 0.29
Nodes (15): claim_and_process(), clear_faults(), drain(), inject_fault(), _ai(), _assistant_count(), _db(), _expire() (+7 more)

### Community 88 - "test_ai.py"
Cohesion: 0.14
Nodes (9): payload_budgets(), allowed_users(), _Fail, fallback_chain(), fallback_for(), model_for(), Preset, TestAIProvider (+1 more)

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.20
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "mcp"
Cohesion: 0.18
Nodes (11): _agent(), ChatMsg, decide(), DecideIn, instruct(), InstructIn, KillIn, mcp() (+3 more)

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

### Community 97 - "test_wp01_scope_history.py"
Cohesion: 0.57
Nodes (5): _ask_devices(), _email(), _staff_id(), test_ai_answer_hidden_after_scope_revoked(), test_ai_answer_still_visible_when_other_scope_changes()

### Community 98 - "hermes_changes.py"
Cohesion: 0.18
Nodes (11): _backup_summary(), summary(), add_customer_alias(), AliasIn, describe(), GateClosed, _record(), retry_failed_document() (+3 more)

### Community 99 - "test_hermes_changes.py"
Cohesion: 0.25
Nodes (11): call(), gate(), _agent(), change(), test_alias_change_audited_and_rolled_back(), test_disabled_by_default_gate_reports_reasons(), test_document_retry_and_rollback_in_one_transaction(), test_gate_requires_recent_backup_and_restore() (+3 more)

### Community 100 - "client_for"
Cohesion: 0.22
Nodes (19): WorkActivityRevision, admin(), client_for(), staff_a(), staff_b(), _confirm(), _ctx(), _day() (+11 more)

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "test_sr_page_split.py"
Cohesion: 0.23
Nodes (18): _counts(), _doc(), test_missing_customer_needs_input_reason_listed(), test_missing_fields_and_status_filter(), test_two_page_pdf_two_candidates_page_split(), test_whole_and_page_overlap_and_new_lineage_after_reject(), cands(), make_multi() (+10 more)

### Community 104 - "test_0018_practice.py"
Cohesion: 0.23
Nodes (10): _cid(), _new_activity(), test_activity_draft_from_chat_confirm_by_performer_only(), test_activity_kpi_counts_confirmed_only_and_null_time_not_zero(), test_ai_review_off_by_default_keeps_pending(), test_ai_review_read_only_flags_unsupported_values(), test_dot_overview_sections_and_no_auto_changes(), test_note_proposal_team_lead_approval_and_visibility() (+2 more)

### Community 105 - "ops_bootstrap.py"
Cohesion: 0.09
Nodes (26): case_dict(), add_review(), case_detail(), _issue_filter(), issue_types(), ReviewIn, summary(), _day() (+18 more)

### Community 106 - "app/sr_reprocess.py"
Cohesion: 0.16
Nodes (13): candidates(), derived_dir(), _apply_page(), _beat(), beat(), execute(), _latest_live(), _ocr_pages() (+5 more)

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
Cohesion: 0.18
Nodes (8): for_viewer(), is_grounded(), scrub(), scrub_for_hermes(), strip_blocks(), _web(), test_hermes_tool_output_never_carries_web_results(), test_hermes_mcp_exit_passes_web_results_but_drops_chips()

### Community 112 - "test_a33_work_tools.py"
Cohesion: 0.52
Nodes (10): block(), _done(), _drafts(), _email(), install(), run(), test_forbidden_device_and_invalid_field_create_nothing(), test_registration_proposal_does_not_register() (+2 more)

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
Cohesion: 0.11
Nodes (20): main(), backup(), _compose(), _counts(), _sha(), verify(), main(), start() (+12 more)

### Community 118 - "hermes/railway.json"
Cohesion: 0.25
Nodes (7): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyType, $schema

### Community 120 - "test_hermes_bridge.py"
Cohesion: 0.11
Nodes (20): call(), AuditLog, ToolCall, test_hermes_mcp_exit_passes_web_but_strips_chips_for_any_tool(), cfg(), rpc(), test_disabled_by_default_and_staff_blocked(), test_failed_jobs_tool_redacts_errors() (+12 more)

### Community 121 - "run_chat"
Cohesion: 0.11
Nodes (17): run_chat(), _anthropic_sse(), handler(), _last_assistant(), test_all_staff_ai_and_no_rule_engine(), test_attachment_in_history_and_ocr_text_readable(), handler(), test_call_timeout_moves_to_next_model() (+9 more)

### Community 131 - "test_rec03_context.py"
Cohesion: 0.24
Nodes (7): test_customer_switching_keeps_recent_first_and_cap(), test_new_session_gets_personal_memory_and_recent_work(), test_recent_work_index_own_sessions_only_and_scope_filtered(), _user(), _events(), test_ai_proposal_not_applied_until_user_confirms_then_revalidated(), test_expired_proposal_cannot_be_applied()

### Community 135 - "UUID"
Cohesion: 0.17
Nodes (15): test_direct_sr_editable_by_admin_and_team_lead_not_staff(), test_direct_sr_pdf_available(), test_sync_existing_direct_reports_is_idempotent(), _direct_report(), test_af06_direct_report_is_confirmed_company_db_owner_20261208(), _ids(), _make(), _session() (+7 more)

### Community 136 - "datetime"
Cohesion: 0.11
Nodes (10): resume_choice(), _recipients(), path(), test_create_other_assignee_planning_is_rolled_back(), test_create_planning_atomic_and_read_linked_task(), test_unknown_legacy_and_stale_editor(), _cid(), _ctx() (+2 more)

### Community 137 - "qa_n10_upgrade.py"
Cohesion: 0.19
Nodes (15): add_synonym(), classify_symptom(), dictionary_version(), ensure_dictionary(), excluded_counts(), symptom_dict(), analyze(), cbr_expand_symptom() (+7 more)

### Community 138 - "err"
Cohesion: 0.09
Nodes (30): err(), jsonable(), backup_run(), BackupRunIn, load(), _read(), reject_pending(), RejectIn (+22 more)

### Community 139 - "gemini_web.py"
Cohesion: 0.15
Nodes (8): _domain(), _parse(), _sanitize(), standalone_search(), WebSearchTool, injection_flags(), WebSearchRequest, WebSource

### Community 141 - "Document"
Cohesion: 0.07
Nodes (40): batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches(), original() (+32 more)

### Community 142 - "CustomerNote"
Cohesion: 0.17
Nodes (15): AnswerEvidenceIn, get_answer_evidence(), _call(), _enabled(), enqueue(), enqueue_finding(), execute(), _is_web() (+7 more)

### Community 143 - "WorkJob"
Cohesion: 0.29
Nodes (13): enqueue_due(), slot(), PersonalBriefing, WorkJob, schedule(), _jobs(), _key(), test_global_switch_off_stops_enqueue_and_execution() (+5 more)

### Community 144 - "test_direct_register_chat_sr.py"
Cohesion: 0.24
Nodes (9): _ai_record(), _base(), _flow(), _register(), test_chat_sr_direct_register_variants(), test_legacy_candidate_with_dotted_date_registers(), test_manual_edit_own_confirms_but_others_unverified_blocked(), test_real_serial_mismatch_still_blocked_with_specific_reason() (+1 more)

### Community 145 - "test_sr_transcript.py"
Cohesion: 0.26
Nodes (10): equipment_site_names(), clean_date(), _line(), make_pptx(), slide(), _sp(), test_import_rejects_page_mismatch_and_non_admin(), test_import_review_and_approve_by_designated_reviewer() (+2 more)

### Community 146 - "sales_import.py"
Cohesion: 0.27
Nodes (8): SalesLine, normalize_name(), category(), _date(), import_file(), name_index(), _num(), relink()

### Community 147 - "sqlalchemy_dialects"
Cohesion: 0.15
Nodes (4): upgrade(), upgrade(), upgrade(), upgrade()

### Community 148 - "test_undated_schedule_drop.py"
Cohesion: 0.53
Nodes (9): drop(), listed(), row(), test_drop_conflict_keeps_item_undated(), test_drop_denied_outside_customer_scope_and_other_org(), test_drop_sets_date_with_audit_notice_and_undo(), test_drop_stale_fingerprint_already_scheduled_and_past(), tomorrow() (+1 more)

### Community 149 - "rec09_pages.cjs"
Cohesion: 0.18
Nodes (6): ADMIN_PAGES, { chromium }, fs, path, results, STAFF_PAGES

### Community 150 - "update_work_record"
Cohesion: 0.20
Nodes (5): FieldValue, _is_question(), _sentences(), WorkRecordData, update_work_record()

### Community 151 - "search_manuals"
Cohesion: 0.25
Nodes (6): _excerpt(), _like_escape(), ManualsIn, search_manuals(), _search_terms(), test_search_terms_josa_wildcard_dedupe()

### Community 152 - "test_c16_agent_workspace.py"
Cohesion: 0.39
Nodes (4): _ids(), _seed(), test_my_activities_tool_self_only(), test_workspace_calendar_directives_todo()

### Community 153 - "RulesExtractor"
Cohesion: 0.29
Nodes (4): extractor(), has_report(), RulesExtractor, test_rules_12_issue_then_action()

### Community 154 - "0015_practical_personal.py"
Cohesion: 0.53
Nodes (5): downgrade(), fk(), ident(), stamp(), upgrade()

### Community 156 - "task_status.py"
Cohesion: 0.47
Nodes (4): _asks_back(), classify(), _total(), test_t15_task_status_never_completed_without_search()

### Community 158 - "0018_roles_materials_activities.py"
Cohesion: 0.60
Nodes (4): downgrade(), fk(), ts(), upgrade()

### Community 160 - "test_grounding_exact_wire"
Cohesion: 0.50
Nodes (4): response(), test_grounding_exact_wire(), handler(), test_grounding_reject()

### Community 161 - "0017_direct_registration.py"
Cohesion: 0.67
Nodes (3): downgrade(), fk(), upgrade()

## Knowledge Gaps
- **5 isolated node(s):** `API_SERVER_ENABLED`, `API_SERVER_HOST`, `API_SERVER_PORT`, `HERMES_HOME`, `USER`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 1225 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **31 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `schedule_chat.py`, `schedule_batch.py`, `runtime.py`, `test_rec03_context.py`, `tools.py`, `work_tools.py`, `versions.py`, `ChatSession`, `qa_n10_upgrade.py`, `err`, `gemini_web.py`, `api/practice.py`, `Document`, `Customer`, `WorkJob`, `api/candidates.py`, `datetime`, `RecordCandidate`, `test_direct_register_chat_sr.py`, `jobs.py`, `test_release_gate.py`, `test_sr_transcript.py`, `test_undated_schedule_drop.py`, `test_c16_agent_workspace.py`, `attachments.py`, `harness/practical.py`, `context.py`, `test_sr_dup_repro.py`, `app/sr_transcript.py`, `harness/personal.py`, `schedule_mutations.py`, `db.py`, `orchestrator.py`, `claims.py`, `hermes_bridge.py`, `UUID`, `test_rv01_audit.py`, `test_qa.py`, `err`, `test_ops_data.py`, `audit`, `test_comparison_import.py`, `test_pilot_manual_stage1.py`, `get_settings`, `TeamEvent`, `test_sr_s3_link.py`, `hermes_tools.py`, `err`, `test_h01_s014.py`, `app/cbr.py`, `MemoryVersion`, `run_chat`, `auth.py`, `test_a32_direct_records.py`, `models.py`, `WorkActivity`, `ToolContext`, `Outbox`, `mcp`, `test_wp01_scope_history.py`, `hermes_changes.py`, `test_hermes_changes.py`, `client_for`, `test_0018_practice.py`, `ops_bootstrap.py`, `app/sr_reprocess.py`, `test_master_combined.py`, `test_a33_work_tools.py`, `test_asset_reconcile.py`, `test_hermes_bridge.py`, `run_chat`?**
  _High betweenness centrality (0.117) - this node is a cross-community bridge._
- **Are the 208 inferred relationships involving `User` (e.g. with `resolve()` and `apply()`) actually correct?**
  _`User` has 208 INFERRED edges - model-reasoned connections that need verification._
- **What connects `API_SERVER_ENABLED`, `API_SERVER_HOST`, `API_SERVER_PORT` to the rest of the system?**
  _5 weakly-connected nodes found - possible missing edges._
- **Should `schedule_chat.py` be split into smaller, more focused modules?**
  _Cohesion score 0.10084033613445378 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `ops_readonly.py`, `schedule_batch.py`, `runtime.py`, `test_rec03_context.py`, `tools.py`, `test_f06_wire_payload.py`, `versions.py`, `ChatSession`, `UUID`, `gemini_web.py`, `Document`, `CustomerNote`, `WorkJob`, `Customer`, `seed.py`, `jobs.py`, `User`, `test_c16_agent_workspace.py`, `context.py`, `harness/personal.py`, `app/asset_reconcile.py`, `db.py`, `hermes_bridge.py`, `test_rv01_audit.py`, `payload.py`, `test_qa.py`, `test_ops_data.py`, `audit`, `test_report_pdf_email.py`, `test_comparison_import.py`, `TeamEvent`, `backup.py`, `ocr.py`, `direct_agent.py`, `hermes_tools.py`, `test_h01_s014.py`, `gemini_grounding.py`, `LocalStorage`, `websearch.py`, `run_chat`, `auth.py`, `models.py`, `app/integration.py`, `_test_ai_setup`, `test_continuity.py`, `test_ai.py`, `mcp`, `hermes_changes.py`, `test_hermes_changes.py`, `test_0018_practice.py`, `ops_bootstrap.py`, `app/sr_reprocess.py`, `json`, `test_hermes_bridge.py`, `run_chat`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **Are the 96 inferred relationships involving `Customer` (e.g. with `link_document()` and `link_study()`) actually correct?**
  _`Customer` has 96 INFERRED edges - model-reasoned connections that need verification._
- **Should `schedule_batch.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12685560053981107 - nodes in this community are weakly interconnected._