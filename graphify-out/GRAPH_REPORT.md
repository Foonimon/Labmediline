# Graph Report - labmediline  (2026-11-27)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 1075 nodes · 3978 edges · 45 communities (40 shown, 5 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 500 edges (avg confidence: 0.94)
- Token cost: 46,455 input · 573 output

## Graph Freshness
- Built from commit: `69e4732a`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Frontend App Pages
- Orchestrator Engine
- Docker Compose Services
- Authentication API
- Chat Session API
- Migrations and Web Search
- Record Candidate Approval
- Data Models and Memory Delivery
- CBR Case Classification
- Data Integration Mapping
- Common Paging and Records API
- Work Record Extraction
- Document Import API
- Integration API Endpoints
- Local File Storage
- Model Provider Interface
- Agent Query Tools
- Customer Device Identification
- QA Test Suite
- Frontend Package Dependencies
- Settings and Seed Data
- OCR Processing
- Candidates API
- Tabular Data Type Mapping
- CBR Knowledge API
- Synthetic Integration Data Generator
- TypeScript Config
- Synthetic Scan Fixtures
- End-to-End Browser Tests
- Rule-Based Planner
- Config and Doc Generation
- Quality Review API
- Import OCR Worker
- Failure Case Analysis
- Chat Drafts and Verifier
- Service Report Field Extraction
- CBR Aggregation Tests
- Backup and Restore
- Test Fixtures Setup
- Validation Rules Engine
- Manual Guideline Extraction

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
10. `Device` - 37 edges

## Surprising Connections (you probably didn't know these)
- `erd()` --uses--> `Base`  [INFERRED]
  backend/scripts/gen_docs.py → backend/app/db.py
- `add_review()` --uses--> `AgentRun`  [INFERRED]
  backend/app/api/quality.py → backend/app/models.py
- `case_detail()` --uses--> `AgentRun`  [INFERRED]
  backend/app/api/quality.py → backend/app/models.py
- `messages()` --uses--> `AgentRun`  [INFERRED]
  backend/app/api/sessions.py → backend/app/models.py
- `_own_run()` --uses--> `AgentRun`  [INFERRED]
  backend/app/api/sessions.py → backend/app/models.py

## Import Cycles
- None detected.

## Communities (45 total, 5 thin omitted)

### Community 0 - "Frontend App Pages"
Cohesion: 0.10
Nodes (68): Analytics(), pct(), Bubble(), ChatPage(), EV_LABEL, Msg, FileDetail(), Integration() (+60 more)

### Community 1 - "Orchestrator Engine"
Cohesion: 0.07
Nodes (39): AggregateIn, _case_findings(), execute(), ExpandSymptomIn, FailureHistoryIn, publish_session_context(), PublishIn, RankIn (+31 more)

### Community 2 - "Docker Compose Services"
Cohesion: 0.04
Nodes (47): build, command, condition, depends_on, env_file, environment, ports, volumes (+39 more)

### Community 3 - "Authentication API"
Cohesion: 0.08
Nodes (17): login(), LoginIn, logout(), me(), me_dict(), session(), audit(), get_db() (+9 more)

### Community 4 - "Chat Session API"
Cohesion: 0.12
Nodes (32): add_memory(), cancel_run(), create_run(), create_session(), del_memory(), edit_work_record(), get_run(), get_work_record() (+24 more)

### Community 5 - "Migrations and Web Search"
Cohesion: 0.08
Nodes (18): upgrade(), upgrade(), downgrade(), upgrade(), AnthropicWebSearchProvider, build_query(), conflicts_with_internal(), get_provider() (+10 more)

### Community 6 - "Record Candidate Approval"
Cohesion: 0.19
Nodes (23): new_trace(), approve(), _approve_generic(), _approve_report(), CandidateError, create_from_chat(), create_from_extraction(), _duplicates() (+15 more)

### Community 7 - "Data Models and Memory Delivery"
Cohesion: 0.11
Nodes (20): corr(), Base, approve_record(), _memory(), deliver(), CalEvent, Consultation, Correction (+12 more)

### Community 8 - "CBR Case Classification"
Cohesion: 0.12
Nodes (21): fix_case(), _apply_revisions(), classify_outcome(), classify_symptom(), ensure_dictionary(), error_code_of(), is_routine(), _last_checked() (+13 more)

### Community 9 - "Data Integration Mapping"
Cohesion: 0.14
Nodes (24): field_names(), parse_date(), apply_mapping(), col_letter(), create_label_candidate(), create_row_candidate(), _customer_by_code(), _customers_by_name() (+16 more)

### Community 10 - "Common Paging and Records API"
Cohesion: 0.23
Nodes (20): Paging, parse_uuid(), cal(), _check_customer(), customer_detail(), customers(), dashboard(), devices() (+12 more)

### Community 11 - "Work Record Extraction"
Cohesion: 0.13
Nodes (16): AnthropicStructuredExtractor, extractor(), FieldValue, _messages_since(), _open_record(), RulesExtractor, _sentences(), staff_edit() (+8 more)

### Community 12 - "Document Import API"
Cohesion: 0.19
Nodes (19): err(), batch_detail(), _doc_dict(), document_detail(), finish_batch(), _get_doc(), _get_doc_any_role(), list_batches() (+11 more)

### Community 13 - "Integration API Endpoints"
Cohesion: 0.16
Nodes (18): approve_verified(), customer_master(), file_detail(), file_rows(), _folder(), FolderImportIn, folders(), MappingIn (+10 more)

### Community 14 - "Local File Storage"
Cohesion: 0.12
Nodes (10): backend(), derived_dir(), LocalStorage, original_path(), originals_key(), save_original(), sha256_bytes(), StorageBackend (+2 more)

### Community 15 - "Model Provider Interface"
Cohesion: 0.17
Nodes (8): AnthropicProvider, ModelProvider, ModelRequest, ModelResponse, FixtureProvider, generate(), provider_names(), ManualProvider

### Community 16 - "Agent Query Tools"
Cohesion: 0.19
Nodes (21): jsonable(), gen(), CalHistoryIn, ConsultationsIn, _device_checked(), execute(), get_cal_history(), get_qc_history() (+13 more)

### Community 17 - "Customer Device Identification"
Cohesion: 0.19
Nodes (14): identify(), reidentify(), _alias_rows(), _cust_dict(), _dev_dict(), device_customer_at(), devices_for(), find_customer_mentions() (+6 more)

### Community 18 - "QA Test Suite"
Cohesion: 0.15
Nodes (16): run_chat(), _db(), test_auto_retrieval_and_empty_vs_ambiguous(), test_case_revision_preserves_original(), test_cbr_no_evidence_questions(), test_corrupt_pdf_failed_not_fabricated(), test_customer_scope_denied(), test_internal_only_setting_skips_web() (+8 more)

### Community 19 - "Frontend Package Dependencies"
Cohesion: 0.11
Nodes (22): dependencies, next@15.1.6, react@19.0.0, react-dom@19.0.0, devDependencies, @types/node@22.10.7, @types/react@19.0.7, @types/react-dom@19.0.3 (+14 more)

### Community 20 - "Settings and Seed Data"
Cohesion: 0.19
Nodes (15): get_settings(), Org, UserCustomerScope, default_provider(), status(), hash_password(), approve_verified(), base() (+7 more)

### Community 21 - "OCR Processing"
Cohesion: 0.19
Nodes (11): _deskew_angle(), OcrError, page_count(), PageResult, _pdf_text_layer(), poppler_version(), preprocess(), process_page() (+3 more)

### Community 22 - "Candidates API"
Cohesion: 0.27
Nodes (15): approve(), ApproveIn, candidate_dict(), customer_options(), FieldEdit, _get(), get_candidate(), list_candidates() (+7 more)

### Community 23 - "Tabular Data Type Mapping"
Cohesion: 0.14
Nodes (12): required_fields(), _cell_str(), detect_header(), _match_field(), pdf_rows_from_page(), read_excel(), suggest_mapping(), _make_mapping() (+4 more)

### Community 24 - "CBR Knowledge API"
Cohesion: 0.23
Nodes (13): add_synonym(), CaseFix, get_request(), get_settings(), knowledge(), propose_settings(), retry_request(), SettingIn (+5 more)

### Community 25 - "Synthetic Integration Data Generator"
Cohesion: 0.24
Nodes (10): consultations(), customers(), equipment(), lx_history(), main(), _manual_pdf(), manuals(), qc_cal() (+2 more)

### Community 26 - "TypeScript Config"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 27 - "Synthetic Scan Fixtures"
Cohesion: 0.20
Nodes (9): _degrade(), _fields(), _font(), _header(), main(), _page_canvas(), render_pages(), render_text_pdf() (+1 more)

### Community 28 - "End-to-End Browser Tests"
Cohesion: 0.11
Nodes (8): { chromium }, consoleErrors, fs, LIVE_FILE, path, results, ROOT, SHOTS

### Community 29 - "Rule-Based Planner"
Cohesion: 0.19
Nodes (10): detect_models(), _has(), keywords(), memory_command(), plan(), wants_draft(), norm_key(), detect_mime() (+2 more)

### Community 31 - "Quality Review API"
Cohesion: 0.33
Nodes (9): case_dict(), add_review(), case_detail(), list_cases(), ReviewIn, summary(), AdminReview, FailureItem (+1 more)

### Community 32 - "Import OCR Worker"
Cohesion: 0.24
Nodes (8): tesseract_version(), claim(), _fail(), _log(), process(), _renew(), run(), JobLog

### Community 33 - "Failure Case Analysis"
Cohesion: 0.22
Nodes (11): failures(), _case_query(), case_rows(), dictionary_version(), excluded_counts(), guidelines_for(), rank_actions(), validate_sources() (+3 more)

### Community 34 - "Chat Drafts and Verifier"
Cohesion: 0.23
Nodes (5): build_draft(), _sentences(), _evidence_tokens(), verify(), _label_re()

### Community 35 - "Service Report Field Extraction"
Cohesion: 0.36
Nodes (9): _closest(), extract(), Extraction, Line, _normalize_field(), page_lines(), _parse_cal_row(), _parse_qc_row() (+1 more)

### Community 36 - "CBR Aggregation Tests"
Cohesion: 0.25
Nodes (9): aggregate(), resolve_equipment_model(), _staff_ctx(), test_cbr_scope_respects_permissions(), test_cbr_statistics_exact(), test_combined_action_not_attributed(), test_dictionary_versioning(), test_similar_model_excluded() (+1 more)

### Community 37 - "Backup and Restore"
Cohesion: 0.44
Nodes (5): backup(), _compose(), _counts(), _sha(), verify()

### Community 38 - "Test Fixtures Setup"
Cohesion: 0.27
Nodes (5): admin(), client_for(), staff_a(), staff_b(), test_session_isolation_and_restore()

### Community 39 - "Validation Rules Engine"
Cohesion: 0.29
Nodes (4): parse_decimal(), _dnorm(), _num_tokens(), run_rules()

### Community 40 - "Manual Guideline Extraction"
Cohesion: 0.25
Nodes (5): extract_guidelines(), recompute_validity(), split_actions(), ActionGuideline, KnowledgeDocument

## Knowledge Gaps
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `Candidates API` to `Failure Case Analysis`, `Orchestrator Engine`, `Authentication API`, `Chat Session API`, `CBR Aggregation Tests`, `Data Models and Memory Delivery`, `CBR Case Classification`, `Common Paging and Records API`, `Document Import API`, `Integration API Endpoints`, `Local File Storage`, `Agent Query Tools`, `QA Test Suite`, `Settings and Seed Data`, `CBR Knowledge API`, `Quality Review API`?**
  _High betweenness centrality (0.078) - this node is a cross-community bridge._
- **Are the 92 inferred relationships involving `User` (e.g. with `login()` and `me()`) actually correct?**
  _`User` has 92 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend App Pages` be split into smaller, more focused modules?**
  _Cohesion score 0.10355306217858813 - nodes in this community are weakly interconnected._
- **Why does `get_settings()` connect `Settings and Seed Data` to `Import OCR Worker`, `Orchestrator Engine`, `Authentication API`, `Migrations and Web Search`, `Backup and Restore`, `Integration API Endpoints`, `Local File Storage`, `Model Provider Interface`, `Agent Query Tools`, `OCR Processing`, `Rule-Based Planner`, `Config and Doc Generation`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._
- **Are the 47 inferred relationships involving `RecordCandidate` (e.g. with `candidate_dict()` and `_get()`) actually correct?**
  _`RecordCandidate` has 47 INFERRED edges - model-reasoned connections that need verification._
- **Should `Orchestrator Engine` be split into smaller, more focused modules?**
  _Cohesion score 0.07179487179487179 - nodes in this community are weakly interconnected._
- **Why does `Document` connect `Integration API Endpoints` to `Import OCR Worker`, `Failure Case Analysis`, `Authentication API`, `Record Candidate Approval`, `Data Models and Memory Delivery`, `CBR Case Classification`, `Data Integration Mapping`, `Common Paging and Records API`, `Document Import API`, `Local File Storage`, `QA Test Suite`, `Settings and Seed Data`, `Candidates API`, `Tabular Data Type Mapping`, `Quality Review API`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._