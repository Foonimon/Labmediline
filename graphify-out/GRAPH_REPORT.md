# Graph Report - labmediline  (2026-11-27)

## Corpus Check
- 96 files · ~83,029 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: (none) 6, .example 1, .ini 1)

## Summary
- 1104 nodes · 4017 edges · 41 communities (34 shown, 7 thin omitted)
- Extraction: 88% EXTRACTED · 12% INFERRED · 0% AMBIGUOUS · INFERRED: 474 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `412ee337`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Frontend App Pages
- models.py
- api
- security.py
- sessions.py
- sqlalchemy
- Record Candidate Approval
- approve_record
- app/cbr.py
- seed.py
- tabular.py
- worker
- User
- web
- Local File Storage
- Model Provider Interface
- Agent Query Tools
- Customer Device Identification
- db
- Frontend Package Dependencies
- seed.py
- OCR Processing
- norm_key
- app/integration.py
- main.py
- services
- TypeScript Config
- healthcheck
- End-to-End Browser Tests
- config.py
- Config and Doc Generation
- tunnel
- Import OCR Worker
- environment
- re

## God Nodes (most connected - your core abstractions)
1. `User` - 109 edges
2. `RecordCandidate` - 62 edges
3. `Base` - 61 edges
4. `Document` - 53 edges
5. `get_settings()` - 52 edges
6. `row()` - 51 edges
7. `err()` - 47 edges
8. `Customer` - 45 edges
9. `audit()` - 45 edges
10. `Device` - 37 edges

## Surprising Connections (you probably didn't know these)
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `get_request()` --uses--> `OrchestratorRequest`  [INFERRED]
  backend/app/api/cbr.py → backend/app/models.py
- `retry_request()` --uses--> `OrchestratorRequest`  [INFERRED]
  backend/app/api/cbr.py → backend/app/models.py
- `analyze()` --uses--> `OrchestratorRequest`  [INFERRED]
  backend/app/harness/orchestrator.py → backend/app/models.py
- `get_request()` --uses--> `ToolCall`  [INFERRED]
  backend/app/api/cbr.py → backend/app/models.py

## Import Cycles
- None detected.

## Communities (41 total, 7 thin omitted)

### Community 0 - "Frontend App Pages"
Cohesion: 0.09
Nodes (78): Analytics(), pct(), Bubble(), ChatPage(), EV_LABEL, Msg, TABS, FileDetail() (+70 more)

### Community 1 - "models.py"
Cohesion: 0.06
Nodes (59): case_dict(), add_review(), case_detail(), list_cases(), ReviewIn, summary(), Base, AggregateIn (+51 more)

### Community 2 - "api"
Cohesion: 0.22
Nodes (9): build, command, depends_on, env_file, ports, volumes, condition, db (+1 more)

### Community 3 - "security.py"
Cohesion: 0.09
Nodes (15): auth_config(), _client_ip(), login(), LoginIn, logout(), me(), me_dict(), _recent() (+7 more)

### Community 4 - "sessions.py"
Cohesion: 0.07
Nodes (36): add_memory(), create_session(), edit_work_record(), get_work_record(), inbox(), list_sessions(), ManualIn, memories() (+28 more)

### Community 5 - "sqlalchemy"
Cohesion: 0.08
Nodes (18): upgrade(), upgrade(), downgrade(), upgrade(), AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider() (+10 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.16
Nodes (28): new_trace(), approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates() (+20 more)

### Community 7 - "approve_record"
Cohesion: 0.21
Nodes (11): recompute_validity(), approve_record(), _fields_dict(), norm_values(), record_findings(), cust_findings(), dev_findings(), in_batch_dup() (+3 more)

### Community 8 - "app/cbr.py"
Cohesion: 0.05
Nodes (62): failures(), aggregate(), _apply_revisions(), _case_query(), case_rows(), classify_outcome(), classify_symptom(), dictionary_version() (+54 more)

### Community 9 - "seed.py"
Cohesion: 0.22
Nodes (11): Org, UserCustomerScope, approve_verified(), base(), copy_to_data_import(), folder_register(), log(), main() (+3 more)

### Community 10 - "tabular.py"
Cohesion: 0.17
Nodes (8): required_fields(), _cell_str(), detect_header(), _match_field(), read_excel(), suggest_mapping(), _make_mapping(), process_excel()

### Community 11 - "worker"
Cohesion: 0.22
Nodes (9): condition, api, worker, build, command, depends_on, env_file, restart (+1 more)

### Community 12 - "User"
Cohesion: 0.06
Nodes (101): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), list_candidates() (+93 more)

### Community 13 - "web"
Cohesion: 0.22
Nodes (9): API_INTERNAL_URL, args, context, API_INTERNAL_URL, web, build, depends_on, environment (+1 more)

### Community 14 - "Local File Storage"
Cohesion: 0.13
Nodes (9): backend(), derived_dir(), LocalStorage, original_path(), originals_key(), save_original(), StorageBackend, SupabaseStorage (+1 more)

### Community 15 - "Model Provider Interface"
Cohesion: 0.14
Nodes (9): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, default_provider(), provider_names(), status() (+1 more)

### Community 16 - "Agent Query Tools"
Cohesion: 0.19
Nodes (21): jsonable(), CalHistoryIn, ConsultationsIn, _device_checked(), execute(), get_cal_history(), get_qc_history(), list_devices() (+13 more)

### Community 17 - "Customer Device Identification"
Cohesion: 0.10
Nodes (20): detect_models(), _has(), keywords(), memory_command(), plan(), wants_draft(), _alias_rows(), _cust_dict() (+12 more)

### Community 18 - "db"
Cohesion: 0.22
Nodes (9): environment, image, ports, volumes, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, TZ (+1 more)

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 20 - "seed.py"
Cohesion: 0.08
Nodes (26): _evidence_tokens(), verify(), backup(), _compose(), _counts(), _sha(), verify(), consultations() (+18 more)

### Community 21 - "OCR Processing"
Cohesion: 0.20
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 22 - "norm_key"
Cohesion: 0.39
Nodes (6): norm_key(), _customer_by_code(), _customers_by_name(), identify_record(), resolve_customer_ref(), resolve_device_ref()

### Community 23 - "app/integration.py"
Cohesion: 0.14
Nodes (21): field_names(), pdf_rows_from_page(), apply_mapping(), col_letter(), create_label_candidate(), create_row_candidate(), _memory(), normalize() (+13 more)

### Community 24 - "main.py"
Cohesion: 0.21
Nodes (4): health(), lifespan(), status(), users()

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

### Community 29 - "config.py"
Cohesion: 0.16
Nodes (4): Settings, detect_mime(), main(), _norm()

### Community 31 - "tunnel"
Cohesion: 0.40
Nodes (5): tunnel, command, depends_on, image, profiles

### Community 32 - "Import OCR Worker"
Cohesion: 0.30
Nodes (8): get_settings(), claim(), _fail(), _log(), process(), _renew(), run(), JobLog

### Community 33 - "environment"
Cohesion: 0.67
Nodes (4): environment, DATABASE_URL, STORAGE_DIR, environment

### Community 35 - "re"
Cohesion: 0.12
Nodes (18): build_draft(), _sentences(), _closest(), extract(), Extraction, _label_re(), Line, _normalize_field() (+10 more)

## Knowledge Gaps
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `models.py`, `security.py`, `sessions.py`, `app/cbr.py`, `seed.py`, `Agent Query Tools`, `app/integration.py`, `main.py`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Are the 87 inferred relationships involving `User` (e.g. with `approve()` and `candidate_dict()`) actually correct?**
  _`User` has 87 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend App Pages` be split into smaller, more focused modules?**
  _Cohesion score 0.08833047782219684 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `Import OCR Worker` to `models.py`, `security.py`, `sqlalchemy`, `seed.py`, `User`, `Local File Storage`, `Model Provider Interface`, `Agent Query Tools`, `seed.py`, `OCR Processing`, `main.py`, `config.py`, `Config and Doc Generation`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._
- **Are the 42 inferred relationships involving `RecordCandidate` (e.g. with `candidate_dict()` and `_get()`) actually correct?**
  _`RecordCandidate` has 42 INFERRED edges - model-reasoned connections that need verification._
- **Should `models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05595959595959596 - nodes in this community are weakly interconnected._
- **Why does `audit()` connect `User` to `Import OCR Worker`, `models.py`, `security.py`, `sessions.py`, `Record Candidate Approval`, `app/integration.py`?**
  _High betweenness centrality (0.022) - this node is a cross-community bridge._