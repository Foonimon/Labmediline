# Graph Report - labmediline  (2026-11-28)

## Corpus Check
- 115 files · ~113,127 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: (none) 6, .example 1, .ini 1)

## Summary
- 1273 nodes · 4651 edges · 61 communities (49 shown, 12 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 473 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `3ee84e5c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Frontend App Pages
- orchestrator.py
- api
- auth.py
- sessions.py
- sqlalchemy
- Record Candidate Approval
- record_findings
- test_qa.py
- row
- tabular.py
- worker
- audit
- web
- ocr.py
- Model Provider Interface
- api/candidates.py
- tools.py
- db
- Frontend Package Dependencies
- seed.py
- jobs.py
- quality.py
- app/integration.py
- api/integration.py
- services
- TypeScript Config
- healthcheck
- End-to-End Browser Tests
- time
- models.py
- tunnel
- Import OCR Worker
- environment
- re
- api/cbr.py
- context.py
- monitor.py
- config.py
- execute_run
- test_continuity.py
- app/cbr.py
- memory_delivery.py
- sqlalchemy
- storage.py
- Base
- LocalStorage
- pre-compact.sh
- session-start.sh
- json
- conftest.py
- add_synonym
- drafts.py
- test_login_lockout_and_public_config
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 119 edges
2. `Base` - 68 edges
3. `RecordCandidate` - 63 edges
4. `get_settings()` - 63 edges
5. `audit()` - 54 edges
6. `err()` - 53 edges
7. `Document` - 52 edges
8. `row()` - 52 edges
9. `execute_run()` - 48 edges
10. `Customer` - 40 edges

## Surprising Connections (you probably didn't know these)
- `get_work_record()` --calls--> `json_schema()`  [EXTRACTED]
  backend/app/api/sessions.py → backend/app/harness/work_records.py
- `test_customer_scope_denied()` --calls--> `run_chat()`  [EXTRACTED]
  backend/tests/test_qa.py → backend/tests/conftest.py
- `test_auto_retrieval_and_empty_vs_ambiguous()` --calls--> `run_chat()`  [EXTRACTED]
  backend/tests/test_qa.py → backend/tests/conftest.py
- `test_rag_topk_vs_sql_total()` --calls--> `run_chat()`  [EXTRACTED]
  backend/tests/test_qa.py → backend/tests/conftest.py
- `test_cbr_no_evidence_questions()` --calls--> `run_chat()`  [EXTRACTED]
  backend/tests/test_qa.py → backend/tests/conftest.py

## Import Cycles
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`

## Communities (61 total, 12 thin omitted)

### Community 0 - "Frontend App Pages"
Cohesion: 0.10
Nodes (75): Analytics(), pct(), Bubble(), ChatPage(), EV_LABEL, Msg, TABS, FileDetail() (+67 more)

### Community 1 - "orchestrator.py"
Cohesion: 0.13
Nodes (18): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), publish_session_context(), PublishIn (+10 more)

### Community 2 - "api"
Cohesion: 0.22
Nodes (9): build, command, depends_on, env_file, ports, volumes, condition, db (+1 more)

### Community 3 - "auth.py"
Cohesion: 0.18
Nodes (11): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+3 more)

### Community 4 - "sessions.py"
Cohesion: 0.16
Nodes (29): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), edit_work_record(), get_run(), get_work_record() (+21 more)

### Community 5 - "sqlalchemy"
Cohesion: 0.11
Nodes (14): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider(), injection_flags(), MockSearchProvider, run_web_search(), sanitize() (+6 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.16
Nodes (28): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+20 more)

### Community 7 - "record_findings"
Cohesion: 0.38
Nodes (7): _fields_dict(), norm_values(), record_findings(), cust_findings(), dev_findings(), in_batch_dup(), _today()

### Community 8 - "test_qa.py"
Cohesion: 0.12
Nodes (21): _db(), _staff_ctx(), test_auto_retrieval_and_empty_vs_ambiguous(), test_case_revision_preserves_original(), test_cbr_no_evidence_questions(), test_cbr_scope_respects_permissions(), test_cbr_statistics_exact(), test_combined_action_not_attributed() (+13 more)

### Community 9 - "row"
Cohesion: 0.20
Nodes (23): get_request(), Paging, parse_uuid(), row(), file_rows(), cal(), _check_customer(), customer_detail() (+15 more)

### Community 10 - "tabular.py"
Cohesion: 0.23
Nodes (5): required_fields(), _cell_str(), _match_field(), read_excel(), suggest_mapping()

### Community 11 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 12 - "audit"
Cohesion: 0.12
Nodes (32): retry_request(), err(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role() (+24 more)

### Community 13 - "web"
Cohesion: 0.22
Nodes (9): API_INTERNAL_URL, args, context, API_INTERNAL_URL, web, build, depends_on, environment (+1 more)

### Community 14 - "ocr.py"
Cohesion: 0.20
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 15 - "Model Provider Interface"
Cohesion: 0.18
Nodes (8): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, generate(), provider_names(), ManualProvider

### Community 16 - "api/candidates.py"
Cohesion: 0.24
Nodes (15): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), list_candidates() (+7 more)

### Community 17 - "tools.py"
Cohesion: 0.05
Nodes (53): jsonable(), gen(), detect_models(), _has(), keywords(), memory_command(), plan(), wants_draft() (+45 more)

### Community 18 - "db"
Cohesion: 0.22
Nodes (9): environment, image, ports, volumes, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ (+1 more)

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.11
Nodes (22): dependencies, next@15.1.6, react@19.0.0, react-dom@19.0.0, devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3 (+14 more)

### Community 20 - "seed.py"
Cohesion: 0.07
Nodes (27): EquipmentModel, Org, hash_password(), main(), consultations(), customers(), equipment(), lx_history() (+19 more)

### Community 21 - "jobs.py"
Cohesion: 0.10
Nodes (19): checkpoint(), checkpoint_data(), claim(), claim_and_process(), complete_in_tx(), _dispatch(), drain(), enqueue() (+11 more)

### Community 22 - "quality.py"
Cohesion: 0.33
Nodes (9): case_dict(), add_review(), case_detail(), list_cases(), ReviewIn, summary(), AdminReview, FailureItem (+1 more)

### Community 23 - "app/integration.py"
Cohesion: 0.13
Nodes (29): field_names(), _label_re(), norm_key(), detect_header(), pdf_rows_from_page(), apply_mapping(), approve_record(), col_letter() (+21 more)

### Community 24 - "api/integration.py"
Cohesion: 0.09
Nodes (14): customer_master(), _folder(), FolderImportIn, folders(), MappingIn, meta(), models(), get_db() (+6 more)

### Community 25 - "services"
Cohesion: 0.33
Nodes (5): name, services, volumes, originals, pgdata

### Community 26 - "TypeScript Config"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 27 - "healthcheck"
Cohesion: 0.40
Nodes (5): healthcheck, interval, retries, test, timeout

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.11
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 29 - "time"
Cohesion: 0.22
Nodes (6): main(), start(), client(), main(), norm(), traverse()

### Community 30 - "models.py"
Cohesion: 0.09
Nodes (18): corr(), Base, AuditLog, CalEvent, Consultation, Correction, created(), CustomerNameHistory (+10 more)

### Community 31 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

### Community 32 - "Import OCR Worker"
Cohesion: 0.26
Nodes (11): get_settings(), claim(), _fail(), _log(), process(), _renew(), run(), JobLog (+3 more)

### Community 33 - "environment"
Cohesion: 0.67
Nodes (4): environment, DATABASE_URL, STORAGE_DIR, environment

### Community 35 - "re"
Cohesion: 0.15
Nodes (15): _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row(), parse_date() (+7 more)

### Community 37 - "api/cbr.py"
Cohesion: 0.19
Nodes (11): CaseFix, fix_case(), get_settings(), knowledge(), propose_settings(), SettingIn, SynIn, tools() (+3 more)

### Community 38 - "context.py"
Cohesion: 0.13
Nodes (19): build_state(), _cut(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+11 more)

### Community 39 - "monitor.py"
Cohesion: 0.12
Nodes (25): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+17 more)

### Community 40 - "config.py"
Cohesion: 0.12
Nodes (6): Settings, detect_mime(), main(), _norm(), test_required_retrieval_answer_set_zero_missing(), test_retrieval_error_distinct_from_empty()

### Community 45 - "execute_run"
Cohesion: 0.12
Nodes (25): new_trace(), wants_case_analysis(), _assistant(), _blocks(), cancel(), _cancelled(), complete_with_text(), _event() (+17 more)

### Community 46 - "test_continuity.py"
Cohesion: 0.22
Nodes (20): clear_faults(), inject_fault(), ContextHandoff, ContextUsage, run_chat(), _assistant_count(), _db(), _expire() (+12 more)

### Community 47 - "app/cbr.py"
Cohesion: 0.14
Nodes (27): failures(), aggregate(), _apply_revisions(), _case_query(), case_rows(), classify_outcome(), classify_symptom(), error_code_of() (+19 more)

### Community 48 - "memory_delivery.py"
Cohesion: 0.43
Nodes (4): _memory(), deliver(), sweep(), Outbox

### Community 49 - "sqlalchemy"
Cohesion: 0.18
Nodes (5): upgrade(), upgrade(), downgrade(), upgrade(), upgrade()

### Community 50 - "storage.py"
Cohesion: 0.21
Nodes (8): backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage, test_worker_resume_after_interruption()

### Community 51 - "Base"
Cohesion: 0.22
Nodes (6): extract_guidelines(), recompute_validity(), split_actions(), ActionGuideline, KnowledgeChunk, KnowledgeDocument

### Community 55 - "json"
Cohesion: 0.44
Nodes (5): backup(), _compose(), _counts(), _sha(), verify()

### Community 56 - "conftest.py"
Cohesion: 0.27
Nodes (5): admin(), client_for(), staff_a(), staff_b(), test_session_isolation_and_restore()

### Community 57 - "add_synonym"
Cohesion: 0.33
Nodes (7): add_synonym(), symptoms(), dictionary_version(), ensure_dictionary(), symptom_dict(), SymptomCode, SymptomCodeHistory

## Knowledge Gaps
- **12 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `sessions.py` to `orchestrator.py`, `auth.py`, `Record Candidate Approval`, `test_qa.py`, `row`, `audit`, `api/candidates.py`, `tools.py`, `seed.py`, `quality.py`, `api/integration.py`, `models.py`, `api/cbr.py`, `monitor.py`, `config.py`, `execute_run`, `app/cbr.py`, `memory_delivery.py`, `add_synonym`?**
  _High betweenness centrality (0.079) - this node is a cross-community bridge._
- **Are the 68 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 68 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend App Pages` be split into smaller, more focused modules?**
  _Cohesion score 0.09504950495049505 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `Import OCR Worker` to `auth.py`, `sqlalchemy`, `monitor.py`, `config.py`, `audit`, `execute_run`, `ocr.py`, `Model Provider Interface`, `test_continuity.py`, `tools.py`, `storage.py`, `seed.py`, `jobs.py`, `json`, `api/integration.py`, `models.py`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._
- **Are the 41 inferred relationships involving `RecordCandidate` (e.g. with `candidate_dict()` and `_get()`) actually correct?**
  _`RecordCandidate` has 41 INFERRED edges - model-reasoned connections that need verification._
- **Should `orchestrator.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12643678160919541 - nodes in this community are weakly interconnected._
- **Why does `execute_run()` connect `execute_run` to `orchestrator.py`, `sessions.py`, `sqlalchemy`, `context.py`, `monitor.py`, `row`, `audit`, `test_continuity.py`, `app/cbr.py`, `Model Provider Interface`, `tools.py`, `jobs.py`, `time`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._