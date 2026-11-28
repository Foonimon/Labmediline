# ERD (자동 생성: `python -m scripts.gen_docs`)

모든 테이블·FK 는 `backend/app/models.py` 와 Alembic migration 이 정본이다.

```mermaid
erDiagram
  action_guidelines {
    UUID guideline_id PK
    UUID org_id FK
    String model
    String action_type
    String stance
    Text text
    UUID knowledge_id FK
    Integer page_no
  }
  admin_reviews {
    UUID review_id PK
    UUID case_id FK
    UUID reviewer_id FK
    String verdict
    Integer score
    Text comment
    DateTime created_at
  }
  agent_memories {
    UUID memory_id PK
    UUID agent_id FK
    Text content
    UUID source_message_id
    Boolean active
    DateTime created_at
  }
  agent_runs {
    UUID run_id PK
    UUID org_id FK
    UUID agent_id FK
    UUID session_id FK
    UUID user_id FK
    String request_id
    UUID user_message_id
    UUID assistant_message_id
    String status
    String policy_version
    String prompt_version
    String provider
    String model_id
    String trace_id
    JSONB plan
    JSONB retrieval
    JSONB verification
    Text manual_prompt
    String error_code
    Text error
    Integer latency_ms
    DateTime created_at
    DateTime finished_at
  }
  agents {
    UUID agent_id PK
    UUID user_id FK
    UUID org_id FK
    String policy_version
    DateTime created_at
  }
  audit_logs {
    BigInteger audit_id PK
    UUID org_id FK
    UUID actor_id FK
    String action
    String target_type
    String target_id
    String status
    String trace_id
    JSONB detail
    DateTime created_at
  }
  cal_events {
    UUID cal_id PK
    UUID org_id FK
    UUID device_id FK
    UUID report_id FK
    UUID candidate_id FK
    String source_sheet
    Date performed_at
    String analyte
    String lot
    String result
    UUID source_document_id FK
    Integer page_no
    Integer source_row
  }
  candidate_qc_rows {
    UUID row_id PK
    UUID candidate_id FK
    Integer row_no
    String kind
    String analyte
    String level
    String lot
    String value_raw
    Numeric value
    String unit
    String result
    Date measured_at
    Integer page_no
    JSONB bbox
    Text source_text
    String origin
    Boolean manual_verified
  }
  case_actions {
    UUID action_id PK
    UUID failure_case_id FK
    UUID visit_id FK
    UUID report_id FK
    Integer seq
    String action_type
    Text action_raw
    JSONB parts
    String staff
    Date performed_at
    Boolean combined
  }
  case_revisions {
    UUID revision_id PK
    UUID failure_case_id FK
    UUID anchor_report_id FK
    String field
    Text old_value
    Text new_value
    Text reason
    UUID revised_by FK
    DateTime created_at
  }
  case_visits {
    UUID visit_id PK
    UUID failure_case_id FK
    UUID report_id FK
    Integer visit_seq
    String visit_type
    Date visit_date
    Text outcome_raw
    String resolution_status
    Text follow_up
  }
  cbr_settings {
    UUID setting_id PK
    UUID org_id FK
    Integer version
    JSONB params
    String status
    UUID created_by FK
    DateTime created_at
  }
  chat_sessions {
    UUID session_id PK
    BigInteger session_no
    UUID agent_id FK
    UUID user_id FK
    UUID org_id FK
    String title
    Boolean archived
    JSONB context
    JSONB settings
    DateTime created_at
    DateTime updated_at
  }
  consultations {
    UUID consult_id PK
    BigInteger consult_no
    UUID org_id FK
    UUID customer_id FK
    UUID device_id FK
    Date occurred_at
    String channel
    Text content
    String staff
    UUID candidate_id FK
    UUID source_document_id FK
    String source_sheet
    Integer source_row
    Integer page_no
    UUID approved_by FK
    DateTime approved_at
  }
  context_checkpoints {
    UUID checkpoint_id PK
    BigInteger checkpoint_no
    UUID org_id FK
    String scope
    UUID agent_id FK
    UUID session_id FK
    UUID orchestrator_request_id
    UUID run_id
    String reason
    Integer from_seq
    Integer to_seq
    JSONB state
    Text summary
    String summarizer
    String model_key
    Integer tokens_before
    Integer tokens_after
    Boolean is_mock_tokens
    String harness_version
    JSONB verification
    String status
    DateTime created_at
  }
  context_handoffs {
    UUID handoff_id PK
    UUID org_id FK
    String kind
    UUID checkpoint_id FK
    UUID run_id
    UUID session_id
    JSONB checks
    String status
    Boolean needs_admin
    DateTime created_at
  }
  context_usage {
    BigInteger usage_id PK
    UUID org_id FK
    UUID run_id
    UUID agent_id
    UUID session_id
    String model_key
    Integer context_window
    JSONB breakdown
    Integer total_tokens
    Numeric ratio
    Boolean compacted
    UUID checkpoint_id
    Boolean is_mock
    DateTime created_at
  }
  corrections {
    UUID correction_id PK
    UUID from_candidate_id FK
    UUID to_candidate_id FK
    String target
    Text old_value
    Text new_value
    Text reason
    UUID corrected_by FK
    DateTime created_at
  }
  customer_aliases {
    UUID alias_id PK
    UUID org_id FK
    UUID customer_id FK
    String alias
    String normalized
  }
  customer_name_history {
    UUID history_id PK
    UUID customer_id FK
    String old_name
    String new_name
    Date changed_on
    UUID candidate_id
    DateTime created_at
  }
  customers {
    UUID customer_id PK
    BigInteger customer_code
    UUID org_id FK
    String canonical_name
    UUID source_candidate_id
    String region
    Boolean active
    JSONB attributes
    DateTime created_at
  }
  device_events {
    UUID event_id PK
    UUID device_id FK
    String event_type
    Date event_date
    UUID from_customer_id FK
    UUID to_customer_id FK
    UUID replaced_by_device_id FK
    Text note
    UUID candidate_id
    DateTime created_at
  }
  devices {
    UUID device_id PK
    BigInteger device_code
    UUID org_id FK
    UUID customer_id FK
    UUID model_id FK
    String manufacturer
    UUID source_candidate_id
    String model
    String serial_no
    Date installed_at
    JSONB attributes
    String status
    DateTime created_at
  }
  documents {
    UUID document_id PK
    BigInteger doc_no
    UUID org_id FK
    UUID batch_id FK
    String filename
    String data_type
    String origin
    String origin_path
    String storage_key
    String sha256
    BigInteger size_bytes
    String mime
    Integer page_count
    String status
    Integer attempts
    Integer checkpoint_page
    Text last_error
    DateTime lease_until
    String locked_by
    DateTime created_at
    DateTime updated_at
  }
  equipment_models {
    UUID model_id PK
    UUID org_id FK
    String manufacturer
    String standard_name
    JSONB synonyms
  }
  extracted_fields {
    UUID field_id PK
    UUID candidate_id FK
    String field_name
    Text raw_value
    Text normalized_value
    Integer page_no
    JSONB bbox
    Text source_text
    String source_ref
    String sheet_name
    Integer row_no
    Numeric confidence
    String origin
    Boolean manual_verified
  }
  failure_cases {
    UUID failure_case_id PK
    BigInteger case_no
    UUID org_id FK
    UUID customer_id FK
    UUID device_id FK
    String manufacturer
    String model
    String serial_no
    Date occurred_at
    Text symptom_raw
    String symptom_code
    String error_code
    String location
    Boolean is_repeat
    UUID prev_case_id FK
    Text suspected_cause
    Text confirmed_cause
    String resolution_status
    Date resolution_confirmed_at
    Text resolution_evidence
    String recurrence_status
    Date recurred_at
    Integer observation_days
    Date last_checked_at
    String extraction_method
    String verification_status
    String evidence_level
    UUID approved_by FK
    DateTime created_at
    DateTime updated_at
  }
  failure_items {
    UUID item_id PK
    UUID case_id FK
    String code
    String category
    String severity
    String target
    Text expected
    Text actual
    Integer page_no
    String message_id
    Text message
    String status
  }
  harness_versions {
    String version PK
    UUID org_id FK
    JSONB config
    String status
    String parent_version
    UUID regression_run_id
    UUID created_by FK
    UUID approved_by FK
    Text note
    DateTime created_at
    DateTime activated_at
  }
  import_batches {
    UUID batch_id PK
    BigInteger batch_no
    UUID org_id FK
    String name
    UUID created_by FK
    Integer submitted_count
    Integer duplicate_count
    Integer rejected_count
    DateTime created_at
  }
  import_events {
    UUID event_id PK
    UUID batch_id FK
    String filename
    String sha256
    String outcome
    UUID document_id FK
    Text detail
    DateTime created_at
  }
  import_mappings {
    UUID mapping_id PK
    UUID document_id FK
    String sheet_name
    Integer version
    String record_type
    Integer header_row
    JSONB headers
    JSONB mapping
    String status
    JSONB missing_required
    UUID created_by FK
    DateTime created_at
  }
  job_logs {
    BigInteger log_id PK
    UUID document_id FK
    Integer attempt
    String worker
    String event
    Text detail
    DateTime created_at
  }
  knowledge_chunks {
    UUID chunk_id PK
    UUID knowledge_id FK
    Integer page_no
    Text text
  }
  knowledge_documents {
    UUID knowledge_id PK
    UUID org_id FK
    String title
    String doc_kind
    JSONB models
    String doc_version
    String manufacturer
    String hw_version
    String sw_version
    Date revised_on
    String scope
    String validity_status
    Text validity_note
    UUID source_document_id FK
    UUID candidate_id FK
    UUID approved_by FK
    DateTime approved_at
  }
  master_change_requests {
    UUID request_id PK
    BigInteger request_code
    UUID org_id FK
    String kind
    String target_type
    UUID target_id
    JSONB changes
    Text reason
    String source
    UUID session_id FK
    UUID message_id
    String parser
    JSONB parse_notes
    String status
    UUID requested_by FK
    UUID reviewed_by FK
    DateTime reviewed_at
    Text review_note
    JSONB applied
    DateTime created_at
    DateTime updated_at
  }
  memory_versions {
    UUID memory_version_id PK
    UUID org_id FK
    String subject_type
    UUID subject_id
    Integer version
    Text summary
    UUID approved_by FK
    DateTime created_at
  }
  messages {
    UUID message_id PK
    UUID session_id FK
    Integer seq
    String role
    Text content
    JSONB content_blocks
    UUID run_id
    String status
    DateTime created_at
  }
  model_specs {
    String model_key PK
    String provider
    Integer context_window
    Integer max_output_tokens
    Numeric compaction_ratio
    String token_counter
    Boolean is_mock
    String spec_status
    Text note
    DateTime updated_at
  }
  orchestrator_requests {
    UUID request_id PK
    UUID org_id FK
    UUID user_id FK
    UUID session_id FK
    UUID run_id FK
    String kind
    JSONB input
    String status
    Integer attempts
    String engine
    Integer settings_version
    JSONB result
    Text error
    DateTime created_at
    DateTime finished_at
    String harness_version
    JSONB steps_done
    String next_step
    JSONB checkpoint
    DateTime last_checkpoint_at
    Boolean recoverable
    String delivery_status
  }
  orgs {
    UUID org_id PK
    String name
    DateTime created_at
  }
  outbox {
    UUID event_id PK
    UUID org_id FK
    String event_type
    JSONB payload
    String dedupe_key
    String status
    Integer attempts
    DateTime created_at
  }
  pages {
    UUID page_id PK
    UUID document_id FK
    Integer page_no
    String status
    String text_source
    Text ocr_text
    JSONB words
    Integer width
    Integer height
    Integer rotation
    String ocr_engine
    String engine_version
    Numeric confidence
    Text error
    DateTime processed_at
  }
  qc_results {
    UUID qc_id PK
    UUID org_id FK
    UUID device_id FK
    UUID report_id FK
    UUID candidate_id FK
    String source_sheet
    Date measured_at
    String analyte
    String level
    String lot
    Numeric value
    String value_raw
    String unit
    Numeric reference_low
    Numeric reference_high
    UUID source_document_id FK
    Integer page_no
    Integer source_row
  }
  record_candidates {
    UUID candidate_id PK
    UUID org_id FK
    UUID lineage_id
    Integer version
    UUID parent_candidate_id FK
    String source_type
    String record_type
    UUID document_id FK
    String sheet_name
    Integer row_no
    UUID mapping_id FK
    UUID session_id FK
    JSONB source_message_ids
    UUID customer_id FK
    UUID device_id FK
    JSONB identification
    String status
    String schema_version
    String extractor_version
    UUID created_by FK
    Text change_reason
    DateTime created_at
  }
  regression_cases {
    UUID regression_id PK
    UUID org_id FK
    UUID case_id FK
    JSONB input
    Text expected
    JSONB failure_codes
    UUID registered_by FK
    String last_run_status
    DateTime last_run_at
    DateTime created_at
  }
  regression_runs {
    UUID regression_run_id PK
    UUID org_id FK
    String harness_version
    String baseline_version
    Integer total
    Integer passed
    Integer failed
    JSONB results
    String status
    UUID run_by FK
    DateTime created_at
  }
  run_events {
    BigInteger event_id PK
    UUID run_id FK
    Integer seq
    String type
    JSONB data
    DateTime created_at
  }
  sales_lines {
    UUID sales_line_id PK
    UUID org_id FK
    UUID customer_id FK
    String customer_name_raw
    Date sale_date
    Date statement_date
    String product_code
    String product_name
    String spec
    Numeric quantity
    Numeric unit_price
    Numeric supply_amount
    Numeric tax_amount
    Numeric total_amount
    String lot_no
    String expiry
    Text detail_note
    Text note
    String tax_invoice
    String category
    String source_file_sha256
    Integer source_row
    DateTime created_at
  }
  scores {
    UUID score_id PK
    UUID case_id FK
    String scorer
    String status
    Numeric total
    JSONB breakdown
    String criteria_version
    UUID created_by FK
    DateTime created_at
  }
  service_reports {
    UUID report_id PK
    BigInteger report_no
    UUID org_id FK
    UUID customer_id FK
    UUID device_id FK
    Date occurred_at
    Text symptom
    Text suspected_cause
    Text confirmed_cause
    Text action
    Text outcome
    String outcome_verification
    String technician
    Text follow_up
    Integer revision
    String source_type
    UUID source_document_id FK
    UUID source_session_id FK
    String source_sheet
    Integer source_row
    Integer source_page
    UUID candidate_id FK
    UUID approved_by FK
    DateTime approved_at
  }
  session_inbox {
    UUID inbox_id PK
    UUID session_id FK
    UUID event_id FK
    Text summary
    DateTime created_at
    DateTime delivered_at
  }
  session_work_record_revisions {
    UUID revision_id PK
    UUID work_record_id FK
    Integer version
    String actor
    UUID actor_user_id FK
    UUID run_id FK
    JSONB data
    JSONB changed_fields
    Text note
    DateTime created_at
  }
  session_work_records {
    UUID work_record_id PK
    UUID org_id FK
    UUID session_id FK
    UUID user_id FK
    Integer seq
    Integer version
    String schema_version
    JSONB data
    String extractor
    Boolean extractor_is_mock
    String status
    UUID candidate_id FK
    DateTime created_at
    DateTime updated_at
  }
  source_rows {
    UUID source_row_id PK
    UUID document_id FK
    String sheet_name
    Integer row_no
    Integer page_no
    JSONB cells
    Boolean is_header
  }
  symptom_code_history {
    BigInteger history_id PK
    UUID org_id FK
    Integer version
    String code
    String action
    Text value
    Text reason
    UUID changed_by FK
    DateTime created_at
  }
  symptom_codes {
    String code PK
    UUID org_id FK
    String label
    JSONB synonyms
  }
  tool_calls {
    BigInteger call_id PK
    UUID org_id FK
    String caller
    UUID run_id
    UUID orchestrator_request_id
    String tool
    JSONB args
    String status
    Integer total_count
    Integer latency_ms
    Text error
    DateTime created_at
  }
  user_customer_scopes {
    UUID user_id PK
    UUID customer_id PK
  }
  users {
    UUID user_id PK
    UUID org_id FK
    String email
    String name
    String role
    String department
    String password_hash
    Boolean active
    DateTime created_at
  }
  validation_cases {
    UUID case_id PK
    BigInteger case_no
    UUID org_id FK
    UUID candidate_id FK
    UUID run_id FK
    String case_type
    Integer candidate_version
    UUID document_id FK
    UUID session_id FK
    String rule_version
    String scoring_version
    String trace_id
    String outcome
    Boolean blocking
    UUID triggered_by FK
    UUID previous_case_id FK
    DateTime created_at
  }
  web_search_requests {
    UUID search_id PK
    UUID org_id FK
    UUID user_id FK
    UUID run_id FK
    UUID session_id FK
    String provider
    Boolean is_mock
    Text sanitized_query
    JSONB redaction
    String policy_version
    String status
    Integer result_count
    Numeric cost_usd
    Integer latency_ms
    Text error
    DateTime created_at
  }
  web_sources {
    UUID web_source_id PK
    UUID search_id FK
    UUID run_id FK
    Integer rank
    String url
    String domain
    String title
    Text snippet
    String tier
    Date published_at
    DateTime retrieved_at
    String verification_status
    JSONB injection_flags
    JSONB conflicts
    Boolean is_mock
  }
  work_jobs {
    UUID job_id PK
    BigInteger job_no
    UUID org_id FK
    String kind
    UUID ref_id
    String idempotency_key
    UUID user_id FK
    UUID session_id FK
    String status
    Integer attempts
    Integer max_attempts
    String locked_by
    DateTime lease_until
    Integer timeout_seconds
    DateTime started_at
    String harness_version
    JSONB checkpoint
    Text last_error
    Boolean needs_admin
    JSONB history
    DateTime created_at
    DateTime updated_at
    DateTime finished_at
  }
  orgs ||--o{ users : "org_id"
  users ||--o{ user_customer_scopes : "user_id"
  customers ||--o{ user_customer_scopes : "customer_id"
  orgs ||--o{ customers : "org_id"
  orgs ||--o{ customer_aliases : "org_id"
  customers ||--o{ customer_aliases : "customer_id"
  customers ||--o{ customer_name_history : "customer_id"
  orgs ||--o{ equipment_models : "org_id"
  orgs ||--o{ devices : "org_id"
  customers ||--o{ devices : "customer_id"
  equipment_models ||--o{ devices : "model_id"
  devices ||--o{ device_events : "replaced_by_device_id"
  customers ||--o{ device_events : "from_customer_id"
  customers ||--o{ device_events : "to_customer_id"
  devices ||--o{ device_events : "device_id"
  users ||--o{ import_batches : "created_by"
  orgs ||--o{ import_batches : "org_id"
  import_batches ||--o{ documents : "batch_id"
  orgs ||--o{ documents : "org_id"
  documents ||--o{ import_events : "document_id"
  import_batches ||--o{ import_events : "batch_id"
  documents ||--o{ pages : "document_id"
  documents ||--o{ source_rows : "document_id"
  users ||--o{ import_mappings : "created_by"
  documents ||--o{ import_mappings : "document_id"
  documents ||--o{ job_logs : "document_id"
  documents ||--o{ record_candidates : "document_id"
  chat_sessions ||--o{ record_candidates : "session_id"
  record_candidates ||--o{ record_candidates : "parent_candidate_id"
  users ||--o{ record_candidates : "created_by"
  orgs ||--o{ record_candidates : "org_id"
  customers ||--o{ record_candidates : "customer_id"
  import_mappings ||--o{ record_candidates : "mapping_id"
  devices ||--o{ record_candidates : "device_id"
  record_candidates ||--o{ extracted_fields : "candidate_id"
  record_candidates ||--o{ candidate_qc_rows : "candidate_id"
  record_candidates ||--o{ corrections : "from_candidate_id"
  users ||--o{ corrections : "corrected_by"
  record_candidates ||--o{ corrections : "to_candidate_id"
  users ||--o{ service_reports : "approved_by"
  customers ||--o{ service_reports : "customer_id"
  documents ||--o{ service_reports : "source_document_id"
  devices ||--o{ service_reports : "device_id"
  orgs ||--o{ service_reports : "org_id"
  record_candidates ||--o{ service_reports : "candidate_id"
  chat_sessions ||--o{ service_reports : "source_session_id"
  service_reports ||--o{ qc_results : "report_id"
  orgs ||--o{ qc_results : "org_id"
  record_candidates ||--o{ qc_results : "candidate_id"
  documents ||--o{ qc_results : "source_document_id"
  devices ||--o{ qc_results : "device_id"
  documents ||--o{ cal_events : "source_document_id"
  service_reports ||--o{ cal_events : "report_id"
  orgs ||--o{ cal_events : "org_id"
  record_candidates ||--o{ cal_events : "candidate_id"
  devices ||--o{ cal_events : "device_id"
  customers ||--o{ consultations : "customer_id"
  record_candidates ||--o{ consultations : "candidate_id"
  devices ||--o{ consultations : "device_id"
  orgs ||--o{ consultations : "org_id"
  users ||--o{ consultations : "approved_by"
  documents ||--o{ consultations : "source_document_id"
  users ||--o{ knowledge_documents : "approved_by"
  orgs ||--o{ knowledge_documents : "org_id"
  documents ||--o{ knowledge_documents : "source_document_id"
  record_candidates ||--o{ knowledge_documents : "candidate_id"
  knowledge_documents ||--o{ knowledge_chunks : "knowledge_id"
  orgs ||--o{ symptom_codes : "org_id"
  users ||--o{ symptom_code_history : "changed_by"
  orgs ||--o{ symptom_code_history : "org_id"
  users ||--o{ regression_cases : "registered_by"
  orgs ||--o{ regression_cases : "org_id"
  validation_cases ||--o{ regression_cases : "case_id"
  customers ||--o{ failure_cases : "customer_id"
  devices ||--o{ failure_cases : "device_id"
  orgs ||--o{ failure_cases : "org_id"
  failure_cases ||--o{ failure_cases : "prev_case_id"
  users ||--o{ failure_cases : "approved_by"
  failure_cases ||--o{ case_visits : "failure_case_id"
  service_reports ||--o{ case_visits : "report_id"
  case_visits ||--o{ case_actions : "visit_id"
  service_reports ||--o{ case_actions : "report_id"
  failure_cases ||--o{ case_actions : "failure_case_id"
  service_reports ||--o{ case_revisions : "anchor_report_id"
  users ||--o{ case_revisions : "revised_by"
  failure_cases ||--o{ case_revisions : "failure_case_id"
  knowledge_documents ||--o{ action_guidelines : "knowledge_id"
  orgs ||--o{ action_guidelines : "org_id"
  orgs ||--o{ cbr_settings : "org_id"
  users ||--o{ cbr_settings : "created_by"
  orgs ||--o{ orchestrator_requests : "org_id"
  users ||--o{ orchestrator_requests : "user_id"
  chat_sessions ||--o{ orchestrator_requests : "session_id"
  agent_runs ||--o{ orchestrator_requests : "run_id"
  orgs ||--o{ tool_calls : "org_id"
  agent_runs ||--o{ validation_cases : "run_id"
  documents ||--o{ validation_cases : "document_id"
  users ||--o{ validation_cases : "triggered_by"
  validation_cases ||--o{ validation_cases : "previous_case_id"
  record_candidates ||--o{ validation_cases : "candidate_id"
  chat_sessions ||--o{ validation_cases : "session_id"
  orgs ||--o{ validation_cases : "org_id"
  validation_cases ||--o{ failure_items : "case_id"
  validation_cases ||--o{ scores : "case_id"
  users ||--o{ scores : "created_by"
  users ||--o{ admin_reviews : "reviewer_id"
  validation_cases ||--o{ admin_reviews : "case_id"
  orgs ||--o{ agents : "org_id"
  users ||--o{ agents : "user_id"
  agents ||--o{ chat_sessions : "agent_id"
  orgs ||--o{ chat_sessions : "org_id"
  users ||--o{ chat_sessions : "user_id"
  chat_sessions ||--o{ messages : "session_id"
  chat_sessions ||--o{ agent_runs : "session_id"
  users ||--o{ agent_runs : "user_id"
  orgs ||--o{ agent_runs : "org_id"
  agents ||--o{ agent_runs : "agent_id"
  agent_runs ||--o{ run_events : "run_id"
  agents ||--o{ agent_memories : "agent_id"
  users ||--o{ web_search_requests : "user_id"
  chat_sessions ||--o{ web_search_requests : "session_id"
  orgs ||--o{ web_search_requests : "org_id"
  agent_runs ||--o{ web_search_requests : "run_id"
  web_search_requests ||--o{ web_sources : "search_id"
  agent_runs ||--o{ web_sources : "run_id"
  record_candidates ||--o{ session_work_records : "candidate_id"
  chat_sessions ||--o{ session_work_records : "session_id"
  orgs ||--o{ session_work_records : "org_id"
  users ||--o{ session_work_records : "user_id"
  session_work_records ||--o{ session_work_record_revisions : "work_record_id"
  agent_runs ||--o{ session_work_record_revisions : "run_id"
  users ||--o{ session_work_record_revisions : "actor_user_id"
  orgs ||--o{ memory_versions : "org_id"
  users ||--o{ memory_versions : "approved_by"
  orgs ||--o{ outbox : "org_id"
  chat_sessions ||--o{ session_inbox : "session_id"
  outbox ||--o{ session_inbox : "event_id"
  orgs ||--o{ audit_logs : "org_id"
  users ||--o{ audit_logs : "actor_id"
  chat_sessions ||--o{ work_jobs : "session_id"
  users ||--o{ work_jobs : "user_id"
  orgs ||--o{ work_jobs : "org_id"
  agents ||--o{ context_checkpoints : "agent_id"
  chat_sessions ||--o{ context_checkpoints : "session_id"
  orgs ||--o{ context_checkpoints : "org_id"
  context_checkpoints ||--o{ context_handoffs : "checkpoint_id"
  orgs ||--o{ context_handoffs : "org_id"
  orgs ||--o{ context_usage : "org_id"
  orgs ||--o{ harness_versions : "org_id"
  users ||--o{ harness_versions : "approved_by"
  users ||--o{ harness_versions : "created_by"
  orgs ||--o{ regression_runs : "org_id"
  users ||--o{ regression_runs : "run_by"
  users ||--o{ master_change_requests : "requested_by"
  users ||--o{ master_change_requests : "reviewed_by"
  chat_sessions ||--o{ master_change_requests : "session_id"
  orgs ||--o{ master_change_requests : "org_id"
  customers ||--o{ sales_lines : "customer_id"
  orgs ||--o{ sales_lines : "org_id"
```
