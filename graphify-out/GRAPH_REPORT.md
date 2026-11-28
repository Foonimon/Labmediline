# Graph Report - labmediline  (2026-11-28)

## Corpus Check
- 119 files · ~119,017 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: (none) 6, .example 1, .ini 1)

## Summary
- 1299 nodes · 4651 edges · 58 communities (45 shown, 13 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 414 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `cf713d71`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Frontend App Pages
- orchestrator.py
- api
- main.py
- Customer
- sqlalchemy
- Record Candidate Approval
- tools.py
- test_qa.py
- seed.py
- gen_synthetic.py
- worker
- User
- web
- ocr.py
- Model Provider Interface
- api/candidates.py
- work_records.py
- db
- Frontend Package Dependencies
- gen_integration.py
- jobs.py
- quality.py
- app/integration.py
- extract.py
- services
- TypeScript Config
- db
- End-to-End Browser Tests
- models.py
- get_settings
- tunnel
- Import OCR Worker
- environment
- approve_record
- context.py
- versions.py
- eval_ocr.py
- execute_run
- app/cbr.py
- memory_delivery.py
- sqlalchemy
- storage.py
- LocalStorage
- pre-compact.sh
- session-start.sh
- json
- re
- dev_up.sh

## God Nodes (most connected - your core abstractions)
1. `User` - 118 edges
2. `Base` - 68 edges
3. `get_settings()` - 65 edges
4. `RecordCandidate` - 59 edges
5. `audit()` - 54 edges
6. `err()` - 53 edges
7. `row()` - 52 edges
8. `Document` - 51 edges
9. `execute_run()` - 48 edges
10. `Pill()` - 38 edges

## Surprising Connections (you probably didn't know these)
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `revise()` --calls--> `_norm()`  [INFERRED]
  backend/app/candidates.py → backend/scripts/eval_ocr.py
- `get_request()` --uses--> `OrchestratorRequest`  [INFERRED]
  backend/app/api/cbr.py → backend/app/models.py
- `retry_request()` --uses--> `OrchestratorRequest`  [INFERRED]
  backend/app/api/cbr.py → backend/app/models.py
- `overview()` --uses--> `OrchestratorRequest`  [INFERRED]
  backend/app/api/monitor.py → backend/app/models.py

## Import Cycles
- 2-file cycle: `backend/app/candidates.py -> backend/app/harness/versions.py -> backend/app/candidates.py`
- 2-file cycle: `backend/app/harness/runtime.py -> backend/app/jobs.py -> backend/app/harness/runtime.py`

## Communities (58 total, 13 thin omitted)

### Community 0 - "Frontend App Pages"
Cohesion: 0.08
Nodes (83): Analytics(), pct(), Bubble(), ChatPage(), EV_LABEL, Msg, TABS, FileDetail() (+75 more)

### Community 1 - "orchestrator.py"
Cohesion: 0.12
Nodes (18): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, _orch_checkpoint(), publish_session_context(), PublishIn (+10 more)

### Community 2 - "api"
Cohesion: 0.20
Nodes (10): build, command, depends_on, env_file, ports, restart, volumes, condition (+2 more)

### Community 3 - "main.py"
Cohesion: 0.06
Nodes (19): _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent(), session() (+11 more)

### Community 4 - "Customer"
Cohesion: 0.12
Nodes (25): detect_models(), _has(), keywords(), memory_command(), plan(), wants_draft(), _alias_rows(), _cust_dict() (+17 more)

### Community 5 - "sqlalchemy"
Cohesion: 0.12
Nodes (12): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider(), injection_flags(), MockSearchProvider, run_web_search(), sanitize() (+4 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.16
Nodes (26): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+18 more)

### Community 7 - "tools.py"
Cohesion: 0.19
Nodes (21): jsonable(), gen(), CalHistoryIn, ConsultationsIn, _device_checked(), execute(), get_cal_history(), get_qc_history() (+13 more)

### Community 8 - "test_qa.py"
Cohesion: 0.06
Nodes (45): claim_and_process(), clear_faults(), drain(), inject_fault(), admin(), client_for(), run_chat(), staff_a() (+37 more)

### Community 9 - "seed.py"
Cohesion: 0.22
Nodes (11): EquipmentModel, Org, approve_verified(), base(), copy_to_data_import(), folder_register(), log(), main() (+3 more)

### Community 10 - "gen_synthetic.py"
Cohesion: 0.20
Nodes (9): _degrade(), _fields(), _font(), _header(), main(), _page_canvas(), render_pages(), render_text_pdf() (+1 more)

### Community 11 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 12 - "User"
Cohesion: 0.05
Nodes (101): list_candidates(), get_request(), retry_request(), err(), Paging, parse_uuid(), row(), batch_detail() (+93 more)

### Community 13 - "web"
Cohesion: 0.20
Nodes (10): API_INTERNAL_URL, args, context, API_INTERNAL_URL, web, build, depends_on, environment (+2 more)

### Community 14 - "ocr.py"
Cohesion: 0.19
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 15 - "Model Provider Interface"
Cohesion: 0.21
Nodes (7): ModelProvider, ModelRequest, ModelResponse, FixtureProvider, generate(), provider_names(), ManualProvider

### Community 16 - "api/candidates.py"
Cohesion: 0.22
Nodes (15): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), reject() (+7 more)

### Community 17 - "work_records.py"
Cohesion: 0.13
Nodes (15): AnthropicStructuredExtractor, current(), extractor(), FieldValue, json_schema(), _messages_since(), _open_record(), RulesExtractor (+7 more)

### Community 18 - "db"
Cohesion: 0.40
Nodes (5): environment, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 20 - "gen_integration.py"
Cohesion: 0.22
Nodes (10): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+2 more)

### Community 21 - "jobs.py"
Cohesion: 0.09
Nodes (16): checkpoint(), checkpoint_data(), claim(), complete_in_tx(), _dispatch(), enqueue(), _enqueue_sweep(), _fail() (+8 more)

### Community 22 - "quality.py"
Cohesion: 0.24
Nodes (10): case_dict(), add_review(), case_detail(), ReviewIn, summary(), AdminReview, FailureItem, Score (+2 more)

### Community 23 - "app/integration.py"
Cohesion: 0.11
Nodes (26): field_names(), required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping() (+18 more)

### Community 24 - "extract.py"
Cohesion: 0.29
Nodes (10): _closest(), extract(), Extraction, _label_re(), Line, _normalize_field(), page_lines(), _parse_cal_row() (+2 more)

### Community 25 - "services"
Cohesion: 0.33
Nodes (5): name, services, volumes, originals, pgdata

### Community 26 - "TypeScript Config"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 27 - "db"
Cohesion: 0.20
Nodes (10): healthcheck, image, ports, restart, volumes, interval, retries, test (+2 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.08
Nodes (15): { chromium, devices }, fs, OUT, path, [PDF, XLSX], ROOT, steps, { chromium } (+7 more)

### Community 29 - "models.py"
Cohesion: 0.13
Nodes (14): _job(), list_checkpoints(), list_jobs(), overview(), requeue(), AuditLog, created(), fk() (+6 more)

### Community 30 - "get_settings"
Cohesion: 0.21
Nodes (6): auth_config(), get_settings(), Settings, AnthropicProvider, default_provider(), status()

### Community 31 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

### Community 32 - "Import OCR Worker"
Cohesion: 0.30
Nodes (7): claim(), _fail(), _log(), process(), _renew(), run(), JobLog

### Community 33 - "environment"
Cohesion: 0.40
Nodes (6): environment, DATA_IMPORT_DIR, DATABASE_URL, FIXTURES_DIR, STORAGE_DIR, environment

### Community 35 - "approve_record"
Cohesion: 0.13
Nodes (16): parse_decimal(), approve_record(), _fields_dict(), norm_values(), record_findings(), cust_findings(), dev_findings(), in_batch_dup() (+8 more)

### Community 38 - "context.py"
Cohesion: 0.11
Nodes (23): Base, build_state(), _cut(), _entities(), estimate_tokens(), extract_numbers(), _fields(), latest_checkpoint() (+15 more)

### Community 39 - "versions.py"
Cohesion: 0.24
Nodes (11): activate(), active_config(), ensure_baseline(), HarnessError, _replay(), rollback(), run_regression(), _switch() (+3 more)

### Community 40 - "eval_ocr.py"
Cohesion: 0.38
Nodes (3): detect_mime(), main(), _norm()

### Community 45 - "execute_run"
Cohesion: 0.14
Nodes (23): new_trace(), _assistant(), _blocks(), cancel(), _cancelled(), complete_with_text(), _event(), execute_run() (+15 more)

### Community 47 - "app/cbr.py"
Cohesion: 0.06
Nodes (59): add_synonym(), CaseFix, failures(), fix_case(), get_settings(), knowledge(), propose_settings(), SettingIn (+51 more)

### Community 48 - "memory_delivery.py"
Cohesion: 0.43
Nodes (5): _memory(), deliver(), sweep(), MemoryVersion, Outbox

### Community 49 - "sqlalchemy"
Cohesion: 0.23
Nodes (5): upgrade(), upgrade(), downgrade(), upgrade(), upgrade()

### Community 50 - "storage.py"
Cohesion: 0.21
Nodes (8): backend(), derived_dir(), original_path(), originals_key(), save_original(), sha256_bytes(), SupabaseStorage, test_worker_resume_after_interruption()

### Community 55 - "json"
Cohesion: 0.44
Nodes (5): backup(), _compose(), _counts(), _sha(), verify()

### Community 58 - "re"
Cohesion: 0.18
Nodes (10): build_draft(), _sentences(), _evidence_tokens(), verify(), flag(), split_hospital(), client(), main() (+2 more)

## Knowledge Gaps
- **13 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `orchestrator.py`, `main.py`, `context.py`, `tools.py`, `test_qa.py`, `seed.py`, `execute_run`, `app/cbr.py`, `api/candidates.py`, `memory_delivery.py`, `quality.py`, `models.py`?**
  _High betweenness centrality (0.066) - this node is a cross-community bridge._
- **Are the 67 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 67 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend App Pages` be split into smaller, more focused modules?**
  _Cohesion score 0.08409785932721713 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `get_settings` to `Import OCR Worker`, `main.py`, `sqlalchemy`, `context.py`, `versions.py`, `tools.py`, `eval_ocr.py`, `gen_synthetic.py`, `seed.py`, `User`, `execute_run`, `ocr.py`, `Model Provider Interface`, `test_qa.py`, `storage.py`, `gen_integration.py`, `jobs.py`, `json`?**
  _High betweenness centrality (0.062) - this node is a cross-community bridge._
- **Are the 25 inferred relationships involving `RecordCandidate` (e.g. with `candidate_dict()` and `_get()`) actually correct?**
  _`RecordCandidate` has 25 INFERRED edges - model-reasoned connections that need verification._
- **Should `orchestrator.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12473118279569892 - nodes in this community are weakly interconnected._
- **Why does `audit()` connect `User` to `Import OCR Worker`, `main.py`, `Record Candidate Approval`, `versions.py`, `execute_run`, `app/cbr.py`, `jobs.py`, `quality.py`, `app/integration.py`, `models.py`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._