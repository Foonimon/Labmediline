# Graph Report - labmediline  (2026-11-27)

## Corpus Check
- 93 files · ~81,298 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: (none) 6, .example 1, .ini 1)

## Summary
- 1080 nodes · 3993 edges · 36 communities (31 shown, 5 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 500 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9bf66c8c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Frontend App Pages
- orchestrator.py
- Docker Compose Services
- Authentication API
- sessions.py
- test_qa.py
- Record Candidate Approval
- Data Models and Memory Delivery
- app/cbr.py
- record_findings
- Common Paging and Records API
- sqlalchemy
- Document Import API
- Integration API Endpoints
- Local File Storage
- Model Provider Interface
- Agent Query Tools
- Customer Device Identification
- Frontend Package Dependencies
- seed.py
- OCR Processing
- Candidates API
- app/integration.py
- row
- TypeScript Config
- End-to-End Browser Tests
- eval_ocr.py
- Config and Doc Generation
- Quality Review API
- Import OCR Worker
- re
- Backup and Restore

## God Nodes (most connected - your core abstractions)
1. `User` - 111 edges
2. `RecordCandidate` - 67 edges
3. `Base` - 61 edges
4. `Document` - 56 edges
5. `row()` - 51 edges
6. `get_settings()` - 49 edges
7. `err()` - 47 edges
8. `Customer` - 45 edges
9. `audit()` - 43 edges
10. `parse_uuid()` - 37 edges

## Surprising Connections (you probably didn't know these)
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `me_dict()` --uses--> `Agent`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py
- `me_dict()` --uses--> `Org`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py
- `me_dict()` --uses--> `User`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py
- `login()` --uses--> `User`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py

## Import Cycles
- None detected.

## Communities (36 total, 5 thin omitted)

### Community 0 - "Frontend App Pages"
Cohesion: 0.09
Nodes (78): Analytics(), pct(), Bubble(), ChatPage(), EV_LABEL, Msg, TABS, FileDetail() (+70 more)

### Community 1 - "orchestrator.py"
Cohesion: 0.14
Nodes (16): AggregateIn, execute(), ExpandSymptomIn, FailureHistoryIn, publish_session_context(), PublishIn, RankIn, request_analysis() (+8 more)

### Community 2 - "Docker Compose Services"
Cohesion: 0.04
Nodes (47): build, command, condition, depends_on, env_file, environment, ports, volumes (+39 more)

### Community 3 - "Authentication API"
Cohesion: 0.09
Nodes (17): login(), LoginIn, logout(), me(), me_dict(), session(), get_request(), retry_request() (+9 more)

### Community 4 - "sessions.py"
Cohesion: 0.05
Nodes (67): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), edit_work_record(), get_run(), get_work_record() (+59 more)

### Community 5 - "test_qa.py"
Cohesion: 0.05
Nodes (37): AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider(), injection_flags(), MockSearchProvider, run_web_search(), sanitize() (+29 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.15
Nodes (28): approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates(), fields_of() (+20 more)

### Community 7 - "Data Models and Memory Delivery"
Cohesion: 0.14
Nodes (17): corr(), extract_guidelines(), recompute_validity(), Base, approve_record(), ActionGuideline, CalEvent, Consultation (+9 more)

### Community 8 - "app/cbr.py"
Cohesion: 0.07
Nodes (49): add_synonym(), CaseFix, failures(), fix_case(), get_settings(), knowledge(), propose_settings(), SettingIn (+41 more)

### Community 9 - "record_findings"
Cohesion: 0.31
Nodes (9): _case_findings(), _fields_dict(), norm_values(), record_findings(), cust_findings(), dev_findings(), in_batch_dup(), _today() (+1 more)

### Community 10 - "Common Paging and Records API"
Cohesion: 0.31
Nodes (21): parse_uuid(), cal(), _check_customer(), customer_detail(), customers(), dashboard(), devices(), qc() (+13 more)

### Community 11 - "sqlalchemy"
Cohesion: 0.29
Nodes (4): upgrade(), upgrade(), downgrade(), upgrade()

### Community 12 - "Document Import API"
Cohesion: 0.20
Nodes (18): batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches(), list_documents() (+10 more)

### Community 13 - "Integration API Endpoints"
Cohesion: 0.19
Nodes (17): approve_verified(), customer_master(), file_detail(), _folder(), folder_import(), FolderImportIn, folders(), MappingIn (+9 more)

### Community 14 - "Local File Storage"
Cohesion: 0.12
Nodes (10): backend(), derived_dir(), LocalStorage, original_path(), originals_key(), save_original(), sha256_bytes(), StorageBackend (+2 more)

### Community 15 - "Model Provider Interface"
Cohesion: 0.15
Nodes (10): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, default_provider(), generate(), provider_names() (+2 more)

### Community 16 - "Agent Query Tools"
Cohesion: 0.19
Nodes (21): jsonable(), gen(), CalHistoryIn, ConsultationsIn, _device_checked(), execute(), get_cal_history(), get_qc_history() (+13 more)

### Community 17 - "Customer Device Identification"
Cohesion: 0.16
Nodes (16): detect_models(), _has(), keywords(), memory_command(), plan(), wants_draft(), _alias_rows(), _cust_dict() (+8 more)

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.14
Nodes (17): devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3, typescript@5.7.3, name, private, scripts (+9 more)

### Community 20 - "seed.py"
Cohesion: 0.07
Nodes (32): EquipmentModel, Org, UserCustomerScope, hash_password(), consultations(), customers(), equipment(), lx_history() (+24 more)

### Community 21 - "OCR Processing"
Cohesion: 0.20
Nodes (12): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+4 more)

### Community 22 - "Candidates API"
Cohesion: 0.26
Nodes (14): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), reject() (+6 more)

### Community 23 - "app/integration.py"
Cohesion: 0.09
Nodes (31): field_names(), required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping() (+23 more)

### Community 24 - "row"
Cohesion: 0.26
Nodes (9): list_candidates(), Paging, row(), file_rows(), web_log(), audit_log(), health(), status() (+1 more)

### Community 26 - "TypeScript Config"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.11
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 29 - "eval_ocr.py"
Cohesion: 0.38
Nodes (3): detect_mime(), main(), _norm()

### Community 31 - "Quality Review API"
Cohesion: 0.29
Nodes (10): case_dict(), add_review(), case_detail(), list_cases(), ReviewIn, summary(), AdminReview, FailureItem (+2 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.30
Nodes (8): get_settings(), claim(), _fail(), _log(), process(), _renew(), run(), JobLog

### Community 35 - "re"
Cohesion: 0.12
Nodes (18): build_draft(), _sentences(), _closest(), extract(), Extraction, _label_re(), Line, _normalize_field() (+10 more)

### Community 37 - "Backup and Restore"
Cohesion: 0.29
Nodes (7): _evidence_tokens(), verify(), backup(), _compose(), _counts(), _sha(), verify()

## Knowledge Gaps
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `Integration API Endpoints` to `orchestrator.py`, `Authentication API`, `sessions.py`, `test_qa.py`, `Data Models and Memory Delivery`, `app/cbr.py`, `Common Paging and Records API`, `Document Import API`, `Local File Storage`, `Agent Query Tools`, `seed.py`, `Candidates API`, `row`, `Quality Review API`?**
  _High betweenness centrality (0.102) - this node is a cross-community bridge._
- **Are the 92 inferred relationships involving `User` (e.g. with `login()` and `me()`) actually correct?**
  _`User` has 92 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend App Pages` be split into smaller, more focused modules?**
  _Cohesion score 0.08833047782219684 - nodes in this community are weakly interconnected._
- **Why does `RecordCandidate` connect `Record Candidate Approval` to `sessions.py`, `test_qa.py`, `Data Models and Memory Delivery`, `app/cbr.py`, `record_findings`, `Common Paging and Records API`, `Document Import API`, `Integration API Endpoints`, `seed.py`, `Candidates API`, `app/integration.py`, `row`, `Quality Review API`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._
- **Are the 47 inferred relationships involving `RecordCandidate` (e.g. with `candidate_dict()` and `_get()`) actually correct?**
  _`RecordCandidate` has 47 INFERRED edges - model-reasoned connections that need verification._
- **Should `orchestrator.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13675213675213677 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `Import OCR Worker` to `Authentication API`, `sessions.py`, `test_qa.py`, `Backup and Restore`, `Integration API Endpoints`, `Local File Storage`, `Model Provider Interface`, `Agent Query Tools`, `seed.py`, `OCR Processing`, `row`, `eval_ocr.py`, `Config and Doc Generation`?**
  _High betweenness centrality (0.026) - this node is a cross-community bridge._