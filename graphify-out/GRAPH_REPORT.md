# Graph Report - labmediline  (2026-11-27)

## Corpus Check
- 109 files · ~101,832 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: (none) 6, .example 1, .ini 1)

## Summary
- 1259 nodes · 4645 edges · 55 communities (46 shown, 9 thin omitted)
- Extraction: 88% EXTRACTED · 12% INFERRED · 0% AMBIGUOUS · INFERRED: 573 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `57716ae8`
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
- seed.py
- tabular.py
- worker
- User
- web
- ocr.py
- Model Provider Interface
- Agent Query Tools
- Customer Device Identification
- db
- Frontend Package Dependencies
- seed.py
- jobs.py
- norm_key
- app/integration.py
- status
- services
- TypeScript Config
- healthcheck
- End-to-End Browser Tests
- time
- runtime.py
- tunnel
- Import OCR Worker
- environment
- re
- api/cbr.py
- context.py
- versions.py
- monitor.py
- execute_run
- test_continuity.py
- app/cbr.py
- models.py
- sqlalchemy
- analyze
- Base
- security.py
- pre-compact.sh
- session-start.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 119 edges
2. `Base` - 68 edges
3. `RecordCandidate` - 64 edges
4. `get_settings()` - 63 edges
5. `audit()` - 54 edges
6. `Document` - 53 edges
7. `err()` - 53 edges
8. `row()` - 51 edges
9. `execute_run()` - 48 edges
10. `Customer` - 47 edges

## Surprising Connections (you probably didn't know these)
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `_job()` --uses--> `WorkJob`  [INFERRED]
  backend/app/api/monitor.py → backend/app/models.py
- `overview()` --uses--> `AgentRun`  [INFERRED]
  backend/app/api/monitor.py → backend/app/models.py
- `overview()` --uses--> `AuditLog`  [INFERRED]
  backend/app/api/monitor.py → backend/app/models.py
- `overview()` --uses--> `ChatSession`  [INFERRED]
  backend/app/api/monitor.py → backend/app/models.py

## Import Cycles
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`

## Communities (55 total, 9 thin omitted)

### Community 0 - "Frontend App Pages"
Cohesion: 0.09
Nodes (80): Analytics(), pct(), Bubble(), ChatPage(), EV_LABEL, Msg, TABS, FileDetail() (+72 more)

### Community 1 - "orchestrator.py"
Cohesion: 0.12
Nodes (15): AggregateIn, ExpandSymptomIn, FailureHistoryIn, publish_session_context(), PublishIn, RankIn, request_analysis(), ResolveModelIn (+7 more)

### Community 2 - "api"
Cohesion: 0.22
Nodes (9): build, command, depends_on, env_file, ports, volumes, condition, db (+1 more)

### Community 3 - "auth.py"
Cohesion: 0.18
Nodes (10): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+2 more)

### Community 4 - "sessions.py"
Cohesion: 0.07
Nodes (46): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), edit_work_record(), get_run(), get_work_record() (+38 more)

### Community 5 - "sqlalchemy"
Cohesion: 0.11
Nodes (13): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider(), injection_flags(), MockSearchProvider, run_web_search(), sanitize() (+5 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.17
Nodes (26): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+18 more)

### Community 7 - "record_findings"
Cohesion: 0.36
Nodes (7): _case_findings(), record_findings(), cust_findings(), dev_findings(), in_batch_dup(), _today(), Finding

### Community 8 - "test_qa.py"
Cohesion: 0.09
Nodes (26): admin(), client_for(), run_chat(), staff_a(), staff_b(), test_new_session_restores_related_context_only(), go(), test_personal_memory_relevance_filter() (+18 more)

### Community 9 - "seed.py"
Cohesion: 0.22
Nodes (11): Org, UserCustomerScope, approve_verified(), base(), copy_to_data_import(), folder_register(), log(), main() (+3 more)

### Community 10 - "tabular.py"
Cohesion: 0.15
Nodes (7): required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping()

### Community 11 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 12 - "User"
Cohesion: 0.06
Nodes (91): approve(), ApproveIn, candidate_dict(), case_dict(), customer_options(), FieldEdit, _get(), get_candidate() (+83 more)

### Community 13 - "web"
Cohesion: 0.22
Nodes (9): API_INTERNAL_URL, args, context, API_INTERNAL_URL, web, build, depends_on, environment (+1 more)

### Community 14 - "ocr.py"
Cohesion: 0.07
Nodes (25): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+17 more)

### Community 15 - "Model Provider Interface"
Cohesion: 0.19
Nodes (7): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, generate(), ManualProvider

### Community 16 - "Agent Query Tools"
Cohesion: 0.17
Nodes (22): jsonable(), gen(), CalHistoryIn, ConsultationsIn, _device_checked(), execute(), get_cal_history(), get_qc_history() (+14 more)

### Community 17 - "Customer Device Identification"
Cohesion: 0.14
Nodes (18): identify(), detect_models(), _has(), keywords(), memory_command(), plan(), wants_draft(), submit() (+10 more)

### Community 18 - "db"
Cohesion: 0.22
Nodes (9): environment, image, ports, volumes, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ (+1 more)

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 20 - "seed.py"
Cohesion: 0.09
Nodes (24): backup(), _compose(), _counts(), _sha(), verify(), consultations(), customers(), equipment() (+16 more)

### Community 21 - "jobs.py"
Cohesion: 0.10
Nodes (17): checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue(), _enqueue_sweep(), _fail() (+9 more)

### Community 22 - "norm_key"
Cohesion: 0.33
Nodes (7): _customer_by_code(), _customers_by_name(), identify_record(), _pending_master(), resolve_customer_ref(), resolve_device_ref(), CustomerAlias

### Community 23 - "app/integration.py"
Cohesion: 0.13
Nodes (26): field_names(), _label_re(), apply_mapping(), approve_record(), col_letter(), create_label_candidate(), create_row_candidate(), _fields_dict() (+18 more)

### Community 24 - "status"
Cohesion: 0.38
Nodes (5): health(), status(), users(), default_provider(), status()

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

### Community 30 - "runtime.py"
Cohesion: 0.11
Nodes (5): get_db(), job_id_for(), recover_interrupted(), lifespan(), erd()

### Community 31 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

### Community 32 - "Import OCR Worker"
Cohesion: 0.27
Nodes (9): get_settings(), Settings, claim(), _fail(), _log(), process(), _renew(), run() (+1 more)

### Community 33 - "environment"
Cohesion: 0.67
Nodes (4): environment, DATABASE_URL, STORAGE_DIR, environment

### Community 35 - "re"
Cohesion: 0.14
Nodes (17): build_draft(), _sentences(), _closest(), extract(), Extraction, Line, _normalize_field(), page_lines() (+9 more)

### Community 37 - "api/cbr.py"
Cohesion: 0.13
Nodes (20): add_synonym(), CaseFix, failures(), fix_case(), get_settings(), knowledge(), propose_settings(), SettingIn (+12 more)

### Community 38 - "context.py"
Cohesion: 0.14
Nodes (19): build_state(), _cut(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint(), measure() (+11 more)

### Community 39 - "versions.py"
Cohesion: 0.16
Nodes (14): _evidence_tokens(), verify(), activate(), active_config(), ensure_baseline(), flag(), HarnessError, _replay() (+6 more)

### Community 40 - "monitor.py"
Cohesion: 0.19
Nodes (14): activate(), create_version(), harness_versions(), HarnessIn, _hv(), _job(), list_checkpoints(), list_jobs() (+6 more)

### Community 45 - "execute_run"
Cohesion: 0.17
Nodes (18): wants_case_analysis(), _assistant(), _blocks(), cancel(), _cancelled(), complete_with_text(), _event(), execute_run() (+10 more)

### Community 46 - "test_continuity.py"
Cohesion: 0.20
Nodes (18): claim_and_process(), clear_faults(), drain(), inject_fault(), ContextHandoff, ContextUsage, _assistant_count(), _db() (+10 more)

### Community 47 - "app/cbr.py"
Cohesion: 0.19
Nodes (15): _apply_revisions(), _case_query(), classify_outcome(), classify_symptom(), error_code_of(), is_routine(), _last_checked(), parts_of() (+7 more)

### Community 48 - "models.py"
Cohesion: 0.18
Nodes (10): new_trace(), deliver(), sweep(), AuditLog, created(), fk(), Outbox, pk() (+2 more)

### Community 49 - "sqlalchemy"
Cohesion: 0.18
Nodes (5): upgrade(), upgrade(), downgrade(), upgrade(), upgrade()

### Community 50 - "analyze"
Cohesion: 0.19
Nodes (14): aggregate(), excluded_counts(), guidelines_for(), rank_actions(), resolve_equipment_model(), analyze(), _staff_ctx(), test_cbr_scope_respects_permissions() (+6 more)

### Community 51 - "Base"
Cohesion: 0.18
Nodes (8): extract_guidelines(), recompute_validity(), split_actions(), Base, ActionGuideline, EquipmentModel, KnowledgeChunk, KnowledgeDocument

### Community 52 - "security.py"
Cohesion: 0.24
Nodes (4): current_user(), hash_password(), issue_token(), main()

## Knowledge Gaps
- **9 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `get_settings()` connect `Import OCR Worker` to `auth.py`, `sqlalchemy`, `versions.py`, `seed.py`, `User`, `ocr.py`, `Model Provider Interface`, `Agent Query Tools`, `test_continuity.py`, `security.py`, `jobs.py`, `seed.py`, `status`, `runtime.py`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Are the 96 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 96 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend App Pages` be split into smaller, more focused modules?**
  _Cohesion score 0.08751123090745733 - nodes in this community are weakly interconnected._
- **Why does `User` connect `User` to `orchestrator.py`, `auth.py`, `sessions.py`, `api/cbr.py`, `monitor.py`, `seed.py`, `test_qa.py`, `execute_run`, `Agent Query Tools`, `models.py`, `analyze`, `Base`, `security.py`, `status`, `runtime.py`?**
  _High betweenness centrality (0.056) - this node is a cross-community bridge._
- **Are the 43 inferred relationships involving `RecordCandidate` (e.g. with `candidate_dict()` and `_get()`) actually correct?**
  _`RecordCandidate` has 43 INFERRED edges - model-reasoned connections that need verification._
- **Should `orchestrator.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12307692307692308 - nodes in this community are weakly interconnected._
- **Why does `Customer` connect `User` to `sessions.py`, `api/cbr.py`, `context.py`, `Record Candidate Approval`, `sqlalchemy`, `seed.py`, `app/cbr.py`, `Agent Query Tools`, `Customer Device Identification`, `models.py`, `Base`, `security.py`, `norm_key`, `app/integration.py`, `status`, `runtime.py`?**
  _High betweenness centrality (0.021) - this node is a cross-community bridge._