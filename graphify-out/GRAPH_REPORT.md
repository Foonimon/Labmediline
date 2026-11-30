# Graph Report - Labmediline  (2026-11-30)

## Corpus Check
- 267 files · ~261,746 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .diff 6, .ini 1)

## Summary
- 2885 nodes · 10783 edges · 126 communities (106 shown, 20 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 988 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `cb0660de`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_a33_work_tools.py
- Document
- models.py
- runtime.py
- app/cbr.py
- tools.py
- Record Candidate Approval
- versions.py
- allowed_customer_ids
- re
- RecordCandidate
- api/master_changes.py
- parse_uuid
- ui.tsx
- harness/personal.py
- schedule_optimize.py
- api/candidates.py
- seed.py
- allowed_customer_ids
- chat/page.tsx
- jobs.py
- User
- extract.py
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
- UUID
- Message
- orchestrator.py
- get_provider
- claims.py
- ModelRequest
- get_settings
- Device
- app/direct_records.py
- Tests Package Init
- err
- test_grounding_distance.py
- work_tools.py
- schedule_chat.py
- test_schedule_contract_isolated.py
- package.json
- gemini_grounding.py
- cbr_tools.py
- Agent
- RoutesMatrixProvider
- approve_record
- test_direct_agent.py
- ocr.py
- direct_agent.py
- test_ai.py
- test_a33_schedule_mutations.py
- Org
- compilerOptions
- test_a27_optimize.py
- websearch.py
- test_grounding_distance.py
- err
- hashlib
- harness/practical.py
- run_e2e.cjs
- attachments.py
- _test_ai_setup
- test_a27_batch.py
- json
- LocalStorage
- agent_for
- test_f06_wire_payload.py
- a25-browser-initial.cjs
- a25-browser-resume.cjs
- a28-browser.cjs
- ref_playwright
- test_h01_s014.py
- Document
- deploy
- test_f09_postgres_gate.py
- test_release_gate.py
- audit
- test_c03_cbr_tool.py
- audit_service_reports.py
- a31-browser-first.cjs
- a31-browser-retry.cjs
- demo_walkthrough.cjs
- visit_prep.py
- api
- web
- db
- a29-browser.cjs
- useMe
- memory_delivery.py
- test_master_combined.py
- release_gate.py
- worker
- deploy
- test_c16_visit_prep.py
- QcResult
- clean_master.py
- services
- environment
- environment
- tunnel
- review/[id]/page.tsx
- start.sh
- pre-compact.sh
- session-start.sh
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 278 edges
2. `Customer` - 134 edges
3. `get_settings()` - 132 edges
4. `Device` - 120 edges
5. `err()` - 113 edges
6. `audit()` - 108 edges
7. `allowed_customer_ids()` - 100 edges
8. `RecordCandidate` - 95 edges
9. `Base` - 87 edges
10. `get()` - 80 edges

## Surprising Connections (you probably didn't know these)
- `generate()` --uses--> `ModelResponse`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/providers/base.py
- `generate()` --calls--> `original()`  [INFERRED]
  docs/qa/a31-browser-provider.py → backend/app/api/imports.py
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `_role_dict()` --uses--> `User`  [INFERRED]
  backend/app/api/practice.py → backend/app/models.py
- `list_roles()` --uses--> `User`  [INFERRED]
  backend/app/api/practice.py → backend/app/models.py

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

## Communities (126 total, 20 thin omitted)

### Community 0 - "test_a33_work_tools.py"
Cohesion: 0.18
Nodes (23): call(), install(), run(), text(), tool_status(), _cid(), test_activity_draft_from_chat_confirm_by_performer_only(), test_note_proposal_team_lead_approval_and_visibility() (+15 more)

### Community 1 - "Document"
Cohesion: 0.08
Nodes (35): update_mapping(), field_names(), required_fields(), _label_re(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page() (+27 more)

### Community 2 - "models.py"
Cohesion: 0.11
Nodes (22): case_dict(), add_review(), case_detail(), _issue_filter(), issue_types(), list_cases(), ReviewIn, summary() (+14 more)

### Community 3 - "runtime.py"
Cohesion: 0.11
Nodes (22): new_trace(), new_task(), put_task(), resume_choice(), _assistant(), cancel(), _cancelled(), _direct_agent() (+14 more)

### Community 4 - "app/cbr.py"
Cohesion: 0.10
Nodes (32): failures(), fix_case(), get_settings(), propose_settings(), aggregate(), _apply_revisions(), _case_query(), case_rows() (+24 more)

### Community 5 - "tools.py"
Cohesion: 0.09
Nodes (28): session_attachments_evidence(), jsonable(), EventIn, ProposalIn, RecommendIn, RosterIn, ConsultationsIn, CustomerProfileIn (+20 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.12
Nodes (38): Analytics(), correct(), pct(), Bubble(), DirectRecords(), FileDetail(), act(), saveMap() (+30 more)

### Community 7 - "versions.py"
Cohesion: 0.06
Nodes (49): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+41 more)

### Community 8 - "allowed_customer_ids"
Cohesion: 0.08
Nodes (40): auth_config(), tools(), Paging, records(), list_documents(), file_rows(), meta(), status() (+32 more)

### Community 9 - "re"
Cohesion: 0.11
Nodes (24): build_draft(), _sentences(), detect_models(), _has(), keywords(), model_keys(), plan(), _switch_customer() (+16 more)

### Community 10 - "RecordCandidate"
Cohesion: 0.16
Nodes (28): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+20 more)

### Community 11 - "api/master_changes.py"
Cohesion: 0.10
Nodes (37): _apply_input(), apply_now(), approve(), cancel(), ChangeIn, create(), edit(), _get() (+29 more)

### Community 12 - "parse_uuid"
Cohesion: 0.13
Nodes (21): parse_uuid(), activity_dict(), _activity_visible(), confirm_activity(), get_activity(), grant_role(), list_activities(), list_roles() (+13 more)

### Community 13 - "ui.tsx"
Cohesion: 0.25
Nodes (12): Account(), LABEL, PILL, ToastCtx, ToastT, useToast(), FS, api (+4 more)

### Community 14 - "harness/personal.py"
Cohesion: 0.14
Nodes (16): _last_checked(), trusted(), approval_refs(), build(), visible_briefing(), current_refs(), CalHistoryIn, get_cal_history() (+8 more)

### Community 15 - "schedule_optimize.py"
Cohesion: 0.20
Nodes (17): apply(), canonical(), digest(), interval(), now(), open_token(), overlaps(), preview() (+9 more)

### Community 16 - "api/candidates.py"
Cohesion: 0.25
Nodes (14): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), list_candidates() (+6 more)

### Community 17 - "seed.py"
Cohesion: 0.08
Nodes (29): EquipmentModel, consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals() (+21 more)

### Community 18 - "allowed_customer_ids"
Cohesion: 0.12
Nodes (37): change_history_visible(), confirm_pending(), create_candidate(), existing_candidate(), get_event(), get_members(), history_visible(), normalized_department() (+29 more)

### Community 19 - "chat/page.tsx"
Cohesion: 0.15
Nodes (22): EV_LABEL, Msg, ScheduleUndo(), TABS, TERMINAL, CbrPanel(), pct(), SrcTag() (+14 more)

### Community 20 - "jobs.py"
Cohesion: 0.10
Nodes (24): enqueue_due(), execute(), slot(), checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch() (+16 more)

### Community 21 - "User"
Cohesion: 0.14
Nodes (33): get_request(), knowledge(), row(), add_memory(), cancel_run(), create_run(), create_session(), del_memory() (+25 more)

### Community 22 - "extract.py"
Cohesion: 0.17
Nodes (15): _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row(), parse_date() (+7 more)

### Community 23 - "Shell.tsx"
Cohesion: 0.07
Nodes (39): metadata, RootLayout(), viewport, LoginPage(), submit(), apply(), COLLAPSE, COLLAPSIBLE (+31 more)

### Community 24 - "errMsg"
Cohesion: 0.08
Nodes (37): save(), AttachmentCard(), ChatPage(), deleteSession(), follow(), onPaste(), patchSettings(), send() (+29 more)

### Community 25 - "schedule_opt.py"
Cohesion: 0.10
Nodes (38): approve(), batch_apply(), batch_preview(), BatchApply, BatchMove, BatchPreview, draft(), get_planning() (+30 more)

### Community 26 - "db.py"
Cohesion: 0.07
Nodes (26): _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent(), session() (+18 more)

### Community 27 - "ChatSession"
Cohesion: 0.13
Nodes (25): build_state(), digest(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+17 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.29
Nodes (15): claim_and_process(), clear_faults(), drain(), inject_fault(), _ai(), _assistant_count(), _db(), _expire() (+7 more)

### Community 29 - "dashboard/page.tsx"
Cohesion: 0.11
Nodes (33): addDays(), blankPlanning(), cho(), Dashboard(), addRoster(), Chip(), color(), create() (+25 more)

### Community 30 - "test_practical_personal.py"
Cohesion: 0.23
Nodes (17): today(), path(), test_create_planning_atomic_and_read_linked_task(), test_unknown_legacy_and_stale_editor(), create(), enqueue_for(), event(), link() (+9 more)

### Community 31 - "sqlalchemy"
Cohesion: 0.05
Nodes (30): upgrade(), upgrade(), downgrade(), upgrade(), upgrade(), upgrade(), upgrade(), upgrade() (+22 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.13
Nodes (16): _db(), _staff_ctx(), test_case_revision_preserves_original(), test_cbr_scope_respects_permissions(), test_combined_action_not_attributed(), test_corrupt_pdf_failed_not_fabricated(), test_dictionary_versioning(), test_login_lockout_and_public_config() (+8 more)

### Community 33 - "schedule_mutations.py"
Cohesion: 0.13
Nodes (25): acknowledge(), _actor_agent(), _affected_people(), _agents_for_members(), apply_tool(), ApplyScheduleIn, _authorization(), Change (+17 more)

### Community 34 - "useToast"
Cohesion: 0.14
Nodes (21): Brief(), Events(), PersonalAgentPage(), PersonalChat(), send(), ScheduleIssues(), ScheduleNotice, ScheduleNotifications() (+13 more)

### Community 35 - "UUID"
Cohesion: 0.19
Nodes (13): client(), main(), one_chat(), pct(), _draft(), test_same_name_customer_needs_confirmation_and_region(), test_staff_creates_customer_and_device_directly(), test_update_still_requires_admin_and_scope_enforced() (+5 more)

### Community 36 - "Message"
Cohesion: 0.10
Nodes (21): AnthropicStructuredExtractor, current(), extractor(), FieldValue, has_report(), _is_question(), json_schema(), _messages_since() (+13 more)

### Community 37 - "orchestrator.py"
Cohesion: 0.14
Nodes (20): retry_request(), AggregateIn, execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), _orch_state(), publish_session_context() (+12 more)

### Community 38 - "get_provider"
Cohesion: 0.16
Nodes (6): AnthropicWebSearchProvider, get_provider(), MockSearchProvider, UnavailableSearchProvider, WebSearchProvider, test_live_disabled_even_with_settings()

### Community 39 - "claims.py"
Cohesion: 0.06
Nodes (54): approved_cal_rows(), approved_device_rows(), approved_rows(), approved_service_rows(), CalClaim, DeviceClaim, ExternalQuote, QcClaim (+46 more)

### Community 40 - "ModelRequest"
Cohesion: 0.15
Nodes (9): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, project_evidence(), generate(), preflight() (+1 more)

### Community 41 - "get_settings"
Cohesion: 0.18
Nodes (13): get_settings(), Settings, claim(), _fail(), _log(), process(), _renew(), run() (+5 more)

### Community 42 - "Device"
Cohesion: 0.18
Nodes (14): lookup(), _active_org_devices(), category_matches(), find_inventory_models(), model_index(), numeric_model_name(), search_devices_org(), search_service_history() (+6 more)

### Community 43 - "app/direct_records.py"
Cohesion: 0.20
Nodes (13): eligible(), register(), RegisterIn, fail(), owned_document(), register(), dt(), number() (+5 more)

### Community 44 - "Tests Package Init"
Cohesion: 0.07
Nodes (31): CustomerAlias, SalesLine, normalize_name(), display_aliases(), _drain(), equipment_site_names(), force_finalize(), holds() (+23 more)

### Community 45 - "err"
Cohesion: 0.16
Nodes (17): add_members(), _apply(), create_event(), delete_event(), _e(), EventIn, events(), _get() (+9 more)

### Community 46 - "test_grounding_distance.py"
Cohesion: 0.29
Nodes (8): locs(), rank(), response(), test_all_candidates_before_sort(), test_grounding_exact_wire(), handler(), test_grounding_reject(), test_route_matrix_indices_and_missing()

### Community 47 - "work_tools.py"
Cohesion: 0.13
Nodes (16): ClassifyAttachmentIn, DraftMasterChangeIn, link_record_material(), LinkMaterialIn, ProposeRegistrationIn, record_activity(), RecordActivityIn, _run_and_session() (+8 more)

### Community 48 - "schedule_chat.py"
Cohesion: 0.17
Nodes (11): handle(), last_assistant(), previous_refs(), proposal_result(), ScheduleQueryIn, assignees(), invalid_explicit_time(), parse_date() (+3 more)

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
Nodes (14): parts_of(), _case_record(), case_state(), _cases_for(), FailureCaseSearchIn, get_service_report(), _out(), _related_identities() (+6 more)

### Community 53 - "Agent"
Cohesion: 0.23
Nodes (10): Agent, Org, UserCustomerScope, hash_password(), main(), main(), scenario(), cust() (+2 more)

### Community 55 - "approve_record"
Cohesion: 0.13
Nodes (15): recompute_validity(), _case_findings(), approve_record(), _attrs(), _fields_dict(), norm_values(), record_findings(), cust_findings() (+7 more)

### Community 56 - "test_direct_agent.py"
Cohesion: 0.05
Nodes (42): detect(), admin(), client_for(), run_chat(), staff_a(), staff_b(), _anthropic_sse(), _call() (+34 more)

### Community 57 - "ocr.py"
Cohesion: 0.19
Nodes (14): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+6 more)

### Community 58 - "direct_agent.py"
Cohesion: 0.09
Nodes (20): gen(), AgentError, Budget, _call_log(), _claude(), _compact(), ctx_allowed_tools(), _exec() (+12 more)

### Community 59 - "test_ai.py"
Cohesion: 0.11
Nodes (16): _ai_models(), list_users(), payload_budgets(), enabled(), option(), user_allowed(), allowed_users(), api_key() (+8 more)

### Community 60 - "test_a33_schedule_mutations.py"
Cohesion: 0.38
Nodes (7): apply(), move(), run_for(), test_direct_mode_multi_person_request_applies_without_batch_preview(), test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(), test_other_assignee_move_notice_ack_undo_and_idempotency(), test_protected_preview_confirms_once_and_only_current_snapshot()

### Community 61 - "Org"
Cohesion: 0.14
Nodes (15): add_synonym(), CaseFix, SettingIn, symptoms(), SynIn, dictionary_version(), ensure_dictionary(), symptom_dict() (+7 more)

### Community 62 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 63 - "test_a27_optimize.py"
Cohesion: 0.27
Nodes (10): approve(), draft(), event(), metadata(), rec(), site(), test_deadline_prevents_swap_and_forbidden_scope(), test_rule_change_issues_and_briefing() (+2 more)

### Community 64 - "websearch.py"
Cohesion: 0.22
Nodes (7): build_query(), conflicts_with_internal(), injection_flags(), run_web_search(), sanitize(), tier_of(), WebSearchOutcome

### Community 65 - "test_grounding_distance.py"
Cohesion: 0.16
Nodes (7): DistanceProvider, Location, LocationProvider, rank_candidates(), straight_line(), StraightLineProvider, locate()

### Community 66 - "err"
Cohesion: 0.07
Nodes (40): attach(), err(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role() (+32 more)

### Community 67 - "hashlib"
Cohesion: 0.47
Nodes (5): backup(), _compose(), _counts(), _sha(), verify()

### Community 68 - "harness/practical.py"
Cohesion: 0.30
Nodes (13): add_link(), base(), create(), event_dict(), link_allowed(), links(), own_task(), record_revision() (+5 more)

### Community 69 - "run_e2e.cjs"
Cohesion: 0.13
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 70 - "attachments.py"
Cohesion: 0.15
Nodes (10): attachment_preview(), attachment_status(), auto_retype_from_message(), guess_type(), retype(), _retype(), RetypeIn, _status() (+2 more)

### Community 72 - "test_a27_batch.py"
Cohesion: 0.35
Nodes (10): AuditLog, apply(), current(), fixture(), preview(), test_batch_preview_confirm_swap_id_and_audit(), test_batch_protected_and_overlapping_intervals(), test_batch_stale_protection_and_atomic_rollback() (+2 more)

### Community 73 - "json"
Cohesion: 0.14
Nodes (19): compact_schema(), tool_schemas(), calls(), declarations(), NativeError, validate_turns(), anthropic_body(), encode() (+11 more)

### Community 75 - "agent_for"
Cohesion: 0.24
Nodes (13): acknowledge_schedule_notification(), agent_for(), briefings(), mark_read(), overview(), patch_settings(), personal_chat(), setting_dict() (+5 more)

### Community 76 - "test_f06_wire_payload.py"
Cohesion: 0.14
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

### Community 81 - "test_h01_s014.py"
Cohesion: 0.18
Nodes (7): assert_quarantined(), force_compact(), block(), send(), lookup(), _names(), test_planner_customer_switch_resets_entities_only()

### Community 82 - "Document"
Cohesion: 0.32
Nodes (7): Document, RecordRegistration, create_sheet(), submit(), test_explicit_upload_auto_register_valid_only(), test_invalid_source_and_scope(), test_qc_cal_direct_and_review_queue()

### Community 83 - "deploy"
Cohesion: 0.17
Nodes (11): build, builder, dockerfilePath, deploy, healthcheckPath, healthcheckTimeout, numReplicas, restartPolicyMaxRetries (+3 more)

### Community 84 - "test_f09_postgres_gate.py"
Cohesion: 0.44
Nodes (9): activate(), draft(), register(), register_case(), regression(), synthetic_api(), test_pg_empty_and_both_miss_are_not_pass(), test_pg_real_replay_savepoint_activation_and_rollback() (+1 more)

### Community 86 - "audit"
Cohesion: 0.12
Nodes (21): load(), _read(), reject_pending(), RejectIn, create_task(), CreateTask, fail(), get_task() (+13 more)

### Community 87 - "test_c03_cbr_tool.py"
Cohesion: 0.36
Nodes (7): execute(), _dev(), _run(), test_leak_same_customer_first_then_other_customers_with_real_reports(), test_no_model_needs_input_and_unknown_model_empty_without_fabrication(), test_scope_limited_staff_sees_only_allowed_customers(), test_similar_model_only_as_related_tier_and_expansion_flagged()

### Community 88 - "audit_service_reports.py"
Cohesion: 0.11
Nodes (13): ContextUsage, RunEvent, ensure(), isolation(), load_proof(), main(), authorize(), domain_snapshot() (+5 more)

### Community 89 - "a31-browser-first.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 90 - "a31-browser-retry.cjs"
Cohesion: 0.20
Nodes (7): assert, bad, {chromium}, errors, fs, req(), results

### Community 91 - "demo_walkthrough.cjs"
Cohesion: 0.18
Nodes (7): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps

### Community 92 - "visit_prep.py"
Cohesion: 0.29
Nodes (4): prepare(), prepare_visit_tool(), PrepareVisitIn, _terminal()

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
Cohesion: 0.12
Nodes (23): Activities(), Changes(), Reports(), ActivityCard(), hm(), TYPE, MasterChangeCard(), act() (+15 more)

### Community 98 - "memory_delivery.py"
Cohesion: 0.33
Nodes (5): _memory(), deliver(), sweep(), Outbox, SessionInbox

### Community 99 - "test_master_combined.py"
Cohesion: 0.39
Nodes (5): _book(), test_force_all_mode_and_bulk_reject(), test_master_combined_workbook(), test_same_file_force_mode_resumes_existing_upload(), _wait()

### Community 100 - "release_gate.py"
Cohesion: 0.48
Nodes (4): client(), main(), norm(), traverse()

### Community 101 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 102 - "deploy"
Cohesion: 0.22
Nodes (8): build, builder, dockerfilePath, deploy, numReplicas, restartPolicyMaxRetries, restartPolicyType, $schema

### Community 103 - "test_c16_visit_prep.py"
Cohesion: 0.53
Nodes (4): _cid(), _ctx(), test_briefing_visit_has_checklist_and_similar_cases(), test_prepare_visit_tool_reads_real_sections_and_scope()

### Community 104 - "QcResult"
Cohesion: 0.60
Nodes (5): _device_checked(), get_qc_history(), QcHistoryIn, QcResult, test_f05_real_qc_sql_source_binding()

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

### Community 117 - "review/[id]/page.tsx"
Cohesion: 0.31
Nodes (8): ReviewDetail(), action(), go(), revise(), ROW_COLS, SEV(), Box, SourceViewer()

## Knowledge Gaps
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `test_a33_work_tools.py`, `Document`, `models.py`, `runtime.py`, `app/cbr.py`, `tools.py`, `versions.py`, `allowed_customer_ids`, `api/master_changes.py`, `parse_uuid`, `harness/personal.py`, `schedule_optimize.py`, `api/candidates.py`, `seed.py`, `allowed_customer_ids`, `jobs.py`, `schedule_opt.py`, `db.py`, `ChatSession`, `test_practical_personal.py`, `Import OCR Worker`, `schedule_mutations.py`, `UUID`, `orchestrator.py`, `claims.py`, `get_settings`, `Device`, `app/direct_records.py`, `Tests Package Init`, `err`, `test_grounding_distance.py`, `schedule_chat.py`, `Agent`, `test_direct_agent.py`, `test_ai.py`, `test_a33_schedule_mutations.py`, `Org`, `test_a27_optimize.py`, `err`, `attachments.py`, `agent_for`, `test_h01_s014.py`, `Document`, `test_f09_postgres_gate.py`, `test_release_gate.py`, `audit`, `test_c03_cbr_tool.py`, `audit_service_reports.py`, `memory_delivery.py`, `test_master_combined.py`, `test_c16_visit_prep.py`?**
  _High betweenness centrality (0.100) - this node is a cross-community bridge._
- **Are the 148 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 148 INFERRED edges - model-reasoned connections that need verification._
- **Should `Document` be split into smaller, more focused modules?**
  _Cohesion score 0.0750151240169389 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `test_a33_work_tools.py`, `models.py`, `runtime.py`, `tools.py`, `versions.py`, `allowed_customer_ids`, `harness/personal.py`, `schedule_optimize.py`, `seed.py`, `allowed_customer_ids`, `jobs.py`, `db.py`, `ChatSession`, `End-to-End Browser Tests`, `test_practical_personal.py`, `Import OCR Worker`, `get_provider`, `ModelRequest`, `Tests Package Init`, `test_grounding_distance.py`, `gemini_grounding.py`, `Agent`, `test_direct_agent.py`, `ocr.py`, `direct_agent.py`, `test_ai.py`, `test_a33_schedule_mutations.py`, `websearch.py`, `err`, `hashlib`, `_test_ai_setup`, `test_a27_batch.py`, `agent_for`, `test_f06_wire_payload.py`, `test_h01_s014.py`, `audit_service_reports.py`, `QcResult`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._
- **Are the 71 inferred relationships involving `Customer` (e.g. with `candidate_dict()` and `customer_options()`) actually correct?**
  _`Customer` has 71 INFERRED edges - model-reasoned connections that need verification._
- **Should `models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11153846153846154 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `allowed_customer_ids` to `test_a33_work_tools.py`, `Document`, `models.py`, `runtime.py`, `app/cbr.py`, `tools.py`, `re`, `RecordCandidate`, `api/master_changes.py`, `parse_uuid`, `harness/personal.py`, `schedule_optimize.py`, `api/candidates.py`, `seed.py`, `allowed_customer_ids`, `schedule_opt.py`, `db.py`, `ChatSession`, `Import OCR Worker`, `schedule_mutations.py`, `UUID`, `Message`, `Device`, `app/direct_records.py`, `Tests Package Init`, `err`, `work_tools.py`, `cbr_tools.py`, `Agent`, `approve_record`, `test_direct_agent.py`, `test_a33_schedule_mutations.py`, `Org`, `test_a27_optimize.py`, `websearch.py`, `err`, `harness/practical.py`, `test_h01_s014.py`, `Document`, `audit`, `test_c03_cbr_tool.py`, `audit_service_reports.py`, `visit_prep.py`, `test_master_combined.py`, `test_c16_visit_prep.py`?**
  _High betweenness centrality (0.026) - this node is a cross-community bridge._