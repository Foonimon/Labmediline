"""PostgreSQL 업무 정본 스키마 (기획서 v2.2 §05).

- 모든 시각은 timestamptz(UTC) 저장, 화면에서 KST 표시.
- 업무 테이블은 org_id 로 조직 범위를 강제한다.
- 정본(service_reports/qc_results/cal_events)은 승인 트랜잭션에서만 생성된다.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def fk(target: str, nullable: bool = False, ondelete: str | None = None) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True)


# ---------------------------------------------------------------- 조직/사용자
class Org(Base):
    __tablename__ = "orgs"
    org_id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = created()


class User(Base):
    __tablename__ = "users"
    user_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # STAFF | ADMIN
    department: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created()


class UserCustomerScope(Base):
    """직원별 거래처 접근 범위. 행이 없으면 조직 전체 거래처 접근."""

    __tablename__ = "user_customer_scopes"
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id"), primary_key=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.customer_id"), primary_key=True)


# ---------------------------------------------------------------- 거래처/장비
class Customer(Base):
    __tablename__ = "customers"
    customer_id: Mapped[uuid.UUID] = pk()
    customer_code: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)  # 변경되지 않는 내부 고유 ID (CUS-000001)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    canonical_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_candidate_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    region: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("org_id", "canonical_name", "region", name="uq_customer_name_region"),)


class CustomerAlias(Base):
    __tablename__ = "customer_aliases"
    alias_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    alias: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    __table_args__ = (UniqueConstraint("customer_id", "normalized", name="uq_alias_customer_norm"),)


class CustomerNameHistory(Base):
    __tablename__ = "customer_name_history"
    history_id: Mapped[uuid.UUID] = pk()
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    old_name: Mapped[str] = mapped_column(String(200), nullable=False)
    new_name: Mapped[str] = mapped_column(String(200), nullable=False)
    changed_on: Mapped[date | None] = mapped_column(Date)
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = created()


class EquipmentModel(Base):
    """장비 모델·제조사 표준 (기준 데이터). synonyms 로 표기 변형을 표준명으로 정규화."""

    __tablename__ = "equipment_models"
    model_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    manufacturer: Mapped[str] = mapped_column(String(100), nullable=False)
    standard_name: Mapped[str] = mapped_column(String(100), nullable=False)
    synonyms: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    __table_args__ = (UniqueConstraint("org_id", "standard_name", name="uq_equipment_model"),)


class Device(Base):
    __tablename__ = "devices"
    device_id: Mapped[uuid.UUID] = pk()
    device_code: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)  # 내부 고유 ID (EQ-000001)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    model_id: Mapped[uuid.UUID | None] = fk("equipment_models.model_id", nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(100))
    source_candidate_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    model: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    serial_no: Mapped[str] = mapped_column(String(100), nullable=False)
    installed_at: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("org_id", "serial_no", name="uq_device_serial"),)


class DeviceEvent(Base):
    """장비 설치·이전·교체·폐기 이력. event_type: INSTALL | TRANSFER | REPLACE | DISPOSE"""

    __tablename__ = "device_events"
    event_id: Mapped[uuid.UUID] = pk()
    device_id: Mapped[uuid.UUID] = fk("devices.device_id")
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    from_customer_id: Mapped[uuid.UUID | None] = fk("customers.customer_id", nullable=True)
    to_customer_id: Mapped[uuid.UUID | None] = fk("customers.customer_id", nullable=True)
    replaced_by_device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", nullable=True)
    note: Mapped[str | None] = mapped_column(Text)
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- 수입/원본
class ImportBatch(Base):
    __tablename__ = "import_batches"
    batch_id: Mapped[uuid.UUID] = pk()
    batch_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    submitted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = created()


class Document(Base):
    """원본 파일 1건. status 는 상호배타:
    QUEUED | PROCESSING | NEEDS_REVIEW | APPROVED | FAILED | REJECTED
    """

    __tablename__ = "documents"
    document_id: Mapped[uuid.UUID] = pk()
    doc_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    batch_id: Mapped[uuid.UUID] = fk("import_batches.batch_id")
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    data_type: Mapped[str] = mapped_column(String(30), nullable=False, default="SERVICE_REPORT", index=True)
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="UPLOAD")  # UPLOAD | FOLDER
    origin_path: Mapped[str | None] = mapped_column(String(500))
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime: Mapped[str] = mapped_column(String(100), nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="QUEUED", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checkpoint_page: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("org_id", "sha256", name="uq_document_sha"),)


class ImportEvent(Base):
    """배치 등록 시 제출된 모든 파일의 처리 결과(등록/중복/거부) — 대사용."""

    __tablename__ = "import_events"
    event_id: Mapped[uuid.UUID] = pk()
    batch_id: Mapped[uuid.UUID] = fk("import_batches.batch_id")
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)  # REGISTERED | DUPLICATE | REJECTED
    document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", nullable=True)
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class Page(Base):
    __tablename__ = "pages"
    page_id: Mapped[uuid.UUID] = pk()
    document_id: Mapped[uuid.UUID] = fk("documents.document_id")
    page_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")  # PENDING|DONE|FAILED
    text_source: Mapped[str | None] = mapped_column(String(20))  # TEXT_LAYER | OCR
    ocr_text: Mapped[str | None] = mapped_column(Text)
    words: Mapped[list | None] = mapped_column(JSONB)  # [{text, conf, bbox:[x,y,w,h], line}]
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    rotation: Mapped[int | None] = mapped_column(Integer)
    ocr_engine: Mapped[str | None] = mapped_column(String(100))
    engine_version: Mapped[str | None] = mapped_column(String(100))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    error: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("document_id", "page_no", name="uq_page_doc_no"),)


class SourceRow(Base):
    """Excel 시트 행 / PDF 표 행의 추출 데이터 (원본 파일과 분리 저장). 원본 추적: document_id + sheet_name + row_no."""

    __tablename__ = "source_rows"
    source_row_id: Mapped[uuid.UUID] = pk()
    document_id: Mapped[uuid.UUID] = fk("documents.document_id")
    sheet_name: Mapped[str] = mapped_column(String(120), nullable=False)  # Excel 시트명 또는 PDF 'p{페이지}'
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)  # Excel 1-based 행 번호 / PDF 라인 번호
    page_no: Mapped[int | None] = mapped_column(Integer)
    cells: Mapped[list] = mapped_column(JSONB, nullable=False)
    is_header: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    __table_args__ = (UniqueConstraint("document_id", "sheet_name", "row_no", name="uq_source_row"),)


class ImportMapping(Base):
    """시트별 열 → DB 필드 매핑 (버전 관리). mapping: {"field_name": column_index}"""

    __tablename__ = "import_mappings"
    mapping_id: Mapped[uuid.UUID] = pk()
    document_id: Mapped[uuid.UUID] = fk("documents.document_id")
    sheet_name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    record_type: Mapped[str | None] = mapped_column(String(30))
    header_row: Mapped[int | None] = mapped_column(Integer)
    headers: Mapped[list | None] = mapped_column(JSONB)
    mapping: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="SUGGESTED")  # SUGGESTED | INCOMPLETE | APPLIED | SUPERSEDED
    missing_required: Mapped[list | None] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("document_id", "sheet_name", "version", name="uq_mapping_version"),)


class JobLog(Base):
    __tablename__ = "job_logs"
    log_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    document_id: Mapped[uuid.UUID] = fk("documents.document_id")
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    worker: Mapped[str] = mapped_column(String(100), nullable=False)
    event: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- 후보/추출
class RecordCandidate(Base):
    """기록 후보 버전. 수정 시 새 버전 생성 (원 버전은 SUPERSEDED).
    status: DRAFT | VALIDATING | VERIFIED | NEEDS_INPUT | FAILED | APPROVED | REJECTED | SUPERSEDED
    source_type: DOCUMENT(스캔) | CHAT(개인 에이전트 대화)
    """

    __tablename__ = "record_candidates"
    candidate_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    lineage_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_candidate_id: Mapped[uuid.UUID | None] = fk("record_candidates.candidate_id", nullable=True)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)  # DOCUMENT | EXCEL | PDF_TABLE | CHAT
    record_type: Mapped[str] = mapped_column(String(30), nullable=False, default="SERVICE_REPORT", index=True)
    document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", nullable=True)
    sheet_name: Mapped[str | None] = mapped_column(String(120))
    row_no: Mapped[int | None] = mapped_column(Integer)
    mapping_id: Mapped[uuid.UUID | None] = fk("import_mappings.mapping_id", nullable=True)
    session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    source_message_ids: Mapped[list | None] = mapped_column(JSONB)
    customer_id: Mapped[uuid.UUID | None] = fk("customers.customer_id", nullable=True)
    device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", nullable=True)
    identification: Mapped[dict | None] = mapped_column(JSONB)  # 식별 결과(후보 목록 등)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", index=True)
    schema_version: Mapped[str] = mapped_column(String(40), nullable=False)
    extractor_version: Mapped[str] = mapped_column(String(40), nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("lineage_id", "version", name="uq_candidate_lineage_version"),)


class ExtractedField(Base):
    __tablename__ = "extracted_fields"
    field_id: Mapped[uuid.UUID] = pk()
    candidate_id: Mapped[uuid.UUID] = fk("record_candidates.candidate_id")
    field_name: Mapped[str] = mapped_column(String(50), nullable=False)
    raw_value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    page_no: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[list | None] = mapped_column(JSONB)
    source_text: Mapped[str | None] = mapped_column(Text)
    source_ref: Mapped[str | None] = mapped_column(String(100))  # message_id 또는 Excel 셀 참조 (Sheet!C5)
    sheet_name: Mapped[str | None] = mapped_column(String(120))
    row_no: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="EXTRACTED")  # EXTRACTED | MANUAL
    manual_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    __table_args__ = (UniqueConstraint("candidate_id", "field_name", name="uq_field_candidate_name"),)


class CandidateQcRow(Base):
    __tablename__ = "candidate_qc_rows"
    row_id: Mapped[uuid.UUID] = pk()
    candidate_id: Mapped[uuid.UUID] = fk("record_candidates.candidate_id")
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="QC")  # QC | CAL
    analyte: Mapped[str | None] = mapped_column(String(50))
    level: Mapped[str | None] = mapped_column(String(20))
    lot: Mapped[str | None] = mapped_column(String(50))
    value_raw: Mapped[str | None] = mapped_column(String(50))
    value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    unit: Mapped[str | None] = mapped_column(String(30))
    result: Mapped[str | None] = mapped_column(String(100))  # CAL 결과
    measured_at: Mapped[date | None] = mapped_column(Date)
    page_no: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[list | None] = mapped_column(JSONB)
    source_text: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="EXTRACTED")
    manual_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    __table_args__ = (UniqueConstraint("candidate_id", "row_no", name="uq_qcrow_candidate_no"),)


class Correction(Base):
    __tablename__ = "corrections"
    correction_id: Mapped[uuid.UUID] = pk()
    from_candidate_id: Mapped[uuid.UUID] = fk("record_candidates.candidate_id")
    to_candidate_id: Mapped[uuid.UUID] = fk("record_candidates.candidate_id")
    target: Mapped[str] = mapped_column(String(80), nullable=False)  # field:<name> | qc:<row_no>:<col>
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    corrected_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- 승인 정본
class ServiceReport(Base):
    __tablename__ = "service_reports"
    report_id: Mapped[uuid.UUID] = pk()
    report_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", nullable=True)
    occurred_at: Mapped[date] = mapped_column(Date, nullable=False)
    symptom: Mapped[str | None] = mapped_column(Text)
    suspected_cause: Mapped[str | None] = mapped_column(Text)
    confirmed_cause: Mapped[str | None] = mapped_column(Text)
    action: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(Text)
    outcome_verification: Mapped[str | None] = mapped_column(String(30))  # DOCUMENTED | STAFF_REPORTED
    technician: Mapped[str | None] = mapped_column(String(100))
    follow_up: Mapped[str | None] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    source_document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", nullable=True)
    source_session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(120))  # Excel 시트명
    source_row: Mapped[int | None] = mapped_column(Integer)  # Excel 행 번호
    source_page: Mapped[int | None] = mapped_column(Integer)  # PDF/스캔 페이지
    candidate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("record_candidates.candidate_id"), unique=True, nullable=False)
    approved_by: Mapped[uuid.UUID] = fk("users.user_id")
    approved_at: Mapped[datetime] = created()
    __table_args__ = (Index("ix_report_customer_date", "customer_id", "occurred_at"), Index("ix_report_device_date", "device_id", "occurred_at"))


class QcResult(Base):
    __tablename__ = "qc_results"
    qc_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    device_id: Mapped[uuid.UUID] = fk("devices.device_id")
    report_id: Mapped[uuid.UUID | None] = fk("service_reports.report_id", nullable=True)
    candidate_id: Mapped[uuid.UUID | None] = fk("record_candidates.candidate_id", nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(120))
    measured_at: Mapped[date] = mapped_column(Date, nullable=False)
    analyte: Mapped[str] = mapped_column(String(50), nullable=False)
    level: Mapped[str | None] = mapped_column(String(20))
    lot: Mapped[str | None] = mapped_column(String(50))
    value: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    value_raw: Mapped[str] = mapped_column(String(50), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(30))
    reference_low: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))  # 승인 기준이 원문에 있을 때만
    reference_high: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    source_document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", nullable=True)
    page_no: Mapped[int | None] = mapped_column(Integer)
    source_row: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = (
        Index("ix_qc_device_date_analyte", "device_id", "measured_at", "analyte"),
        UniqueConstraint("report_id", "source_row", name="uq_qc_report_row"),
    )


class CalEvent(Base):
    __tablename__ = "cal_events"
    cal_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    device_id: Mapped[uuid.UUID] = fk("devices.device_id")
    report_id: Mapped[uuid.UUID | None] = fk("service_reports.report_id", nullable=True)
    candidate_id: Mapped[uuid.UUID | None] = fk("record_candidates.candidate_id", nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(120))
    performed_at: Mapped[date] = mapped_column(Date, nullable=False)
    analyte: Mapped[str] = mapped_column(String(50), nullable=False)
    lot: Mapped[str | None] = mapped_column(String(50))
    result: Mapped[str] = mapped_column(String(100), nullable=False)
    source_document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", nullable=True)
    page_no: Mapped[int | None] = mapped_column(Integer)
    source_row: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = (UniqueConstraint("report_id", "source_row", name="uq_cal_report_row"),)


class Consultation(Base):
    """상담·통화·기타 업무 이력 (승인 정본)."""

    __tablename__ = "consultations"
    consult_id: Mapped[uuid.UUID] = pk()
    consult_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", nullable=True)
    occurred_at: Mapped[date] = mapped_column(Date, nullable=False)
    channel: Mapped[str | None] = mapped_column(String(30))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    staff: Mapped[str | None] = mapped_column(String(100))
    candidate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("record_candidates.candidate_id"), unique=True, nullable=False)
    source_document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(120))
    source_row: Mapped[int | None] = mapped_column(Integer)
    page_no: Mapped[int | None] = mapped_column(Integer)
    approved_by: Mapped[uuid.UUID] = fk("users.user_id")
    approved_at: Mapped[datetime] = created()
    __table_args__ = (Index("ix_consult_customer_date", "customer_id", "occurred_at"),)


class KnowledgeDocument(Base):
    """기술 매뉴얼·SOP (승인 정본). 검색 조각은 knowledge_chunks (파생 데이터)."""

    __tablename__ = "knowledge_documents"
    knowledge_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    doc_kind: Mapped[str | None] = mapped_column(String(30))  # MANUAL | SOP
    models: Mapped[list | None] = mapped_column(JSONB)
    doc_version: Mapped[str | None] = mapped_column(String(50))
    manufacturer: Mapped[str | None] = mapped_column(String(100))
    hw_version: Mapped[str | None] = mapped_column(String(50))
    sw_version: Mapped[str | None] = mapped_column(String(50))
    revised_on: Mapped[date | None] = mapped_column(Date)
    scope: Mapped[str | None] = mapped_column(String(200))
    validity_status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="CURRENT")  # CURRENT | SUPERSEDED | CONFLICT_REVIEW
    validity_note: Mapped[str | None] = mapped_column(Text)
    source_document_id: Mapped[uuid.UUID] = fk("documents.document_id")
    candidate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("record_candidates.candidate_id"), unique=True, nullable=False)
    approved_by: Mapped[uuid.UUID] = fk("users.user_id")
    approved_at: Mapped[datetime] = created()


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    chunk_id: Mapped[uuid.UUID] = pk()
    knowledge_id: Mapped[uuid.UUID] = fk("knowledge_documents.knowledge_id")
    page_no: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)


# ---------------------------------------------------------------- 사례 기반 추론(CBR): 장애 사례 · 방문 · 조치 · 결과
class SymptomCode(Base):
    """표준 증상 분류 + 동의어 (Query Expansion 사전). 원본 표현은 failure_cases.symptom_raw 에 별도 보존."""

    __tablename__ = "symptom_codes"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    synonyms: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)


class SymptomCodeHistory(Base):
    """분류 사전 변경 이력 (버전 = 누적 변경 번호)."""

    __tablename__ = "symptom_code_history"
    history_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)  # SEED | ADD_SYNONYM | REMOVE_SYNONYM | RELABEL
    value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    changed_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    created_at: Mapped[datetime] = created()


class RegressionCase(Base):
    """관리자가 승인한 실패 사례 → 회귀 테스트 데이터셋 (하네스·사전·정책 변경 전후 재검증용)."""

    __tablename__ = "regression_cases"
    regression_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("validation_cases.case_id"), unique=True, nullable=False)
    input: Mapped[dict] = mapped_column(JSONB, nullable=False)  # 재현 입력 (메시지 원문·대상 후보 등)
    expected: Mapped[str] = mapped_column(Text, nullable=False)  # 관리자가 확정한 올바른 결과
    failure_codes: Mapped[list] = mapped_column(JSONB, nullable=False)
    registered_by: Mapped[uuid.UUID] = fk("users.user_id")
    last_run_status: Mapped[str | None] = mapped_column(String(20))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()


class FailureCase(Base):
    """고유 장애 사례 (동일 장비·동일 증상의 반복 방문은 하나의 사례로 묶고 방문을 case_visits 로 연결).
    resolution_status: RESOLVED | PARTIAL | UNRESOLVED | UNKNOWN
    recurrence_status: RECURRED | NO_RECURRENCE_OBSERVED | UNKNOWN  (관찰 기간 미충족·후속 기록 없음 → UNKNOWN)"""

    __tablename__ = "failure_cases"
    failure_case_id: Mapped[uuid.UUID] = pk()
    case_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    device_id: Mapped[uuid.UUID] = fk("devices.device_id")
    manufacturer: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    serial_no: Mapped[str] = mapped_column(String(100), nullable=False)
    occurred_at: Mapped[date] = mapped_column(Date, nullable=False)
    symptom_raw: Mapped[str | None] = mapped_column(Text)
    symptom_code: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # UNCLASSIFIED 허용
    error_code: Mapped[str | None] = mapped_column(String(50))
    location: Mapped[str | None] = mapped_column(String(100))
    is_repeat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prev_case_id: Mapped[uuid.UUID | None] = fk("failure_cases.failure_case_id", nullable=True)
    suspected_cause: Mapped[str | None] = mapped_column(Text)
    confirmed_cause: Mapped[str | None] = mapped_column(Text)
    resolution_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN")
    resolution_confirmed_at: Mapped[date | None] = mapped_column(Date)
    resolution_evidence: Mapped[str | None] = mapped_column(Text)
    recurrence_status: Mapped[str] = mapped_column(String(30), nullable=False, default="UNKNOWN")
    recurred_at: Mapped[date | None] = mapped_column(Date)
    observation_days: Mapped[int | None] = mapped_column(Integer)
    last_checked_at: Mapped[date | None] = mapped_column(Date)
    extraction_method: Mapped[str] = mapped_column(String(40), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="APPROVED")
    evidence_level: Mapped[str] = mapped_column(String(20), nullable=False)  # DOCUMENTED | STAFF_REPORTED
    approved_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (Index("ix_failure_model_symptom", "model", "symptom_code"),)


class CaseVisit(Base):
    __tablename__ = "case_visits"
    visit_id: Mapped[uuid.UUID] = pk()
    failure_case_id: Mapped[uuid.UUID] = fk("failure_cases.failure_case_id")
    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("service_reports.report_id"), unique=True, nullable=False)
    visit_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    visit_type: Mapped[str] = mapped_column(String(20), nullable=False)  # INITIAL | FOLLOW_UP
    visit_date: Mapped[date] = mapped_column(Date, nullable=False)
    outcome_raw: Mapped[str | None] = mapped_column(Text)
    resolution_status: Mapped[str] = mapped_column(String(20), nullable=False)
    follow_up: Mapped[str | None] = mapped_column(Text)


class CaseAction(Base):
    """방문별 수행 조치 (원문 + 표준 조치 유형). combined=True 면 같은 방문에 다른 조치가 함께 수행됨 → 단독 효과로 귀속 금지."""

    __tablename__ = "case_actions"
    action_id: Mapped[uuid.UUID] = pk()
    failure_case_id: Mapped[uuid.UUID] = fk("failure_cases.failure_case_id")
    visit_id: Mapped[uuid.UUID] = fk("case_visits.visit_id")
    report_id: Mapped[uuid.UUID] = fk("service_reports.report_id")
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    action_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    action_raw: Mapped[str] = mapped_column(Text, nullable=False)
    parts: Mapped[list | None] = mapped_column(JSONB)
    staff: Mapped[str | None] = mapped_column(String(100))
    performed_at: Mapped[date] = mapped_column(Date, nullable=False)
    combined: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class CaseRevision(Base):
    """관리자 정정 이력 — 원본/기존 값 덮어쓰기 없이 보존."""

    __tablename__ = "case_revisions"
    revision_id: Mapped[uuid.UUID] = pk()
    # 사례는 승인 리포트에서 재생성되는 파생 데이터 → 정정은 기준 리포트(anchor)에 묶어 재생성 후에도 다시 적용
    failure_case_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("failure_cases.failure_case_id", ondelete="SET NULL"), index=True)
    anchor_report_id: Mapped[uuid.UUID] = fk("service_reports.report_id")
    field: Mapped[str] = mapped_column(String(50), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    revised_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()


class ActionGuideline(Base):
    """승인된 매뉴얼·SOP 에서 추출한 조치 지침. stance: RECOMMENDED | CAUTION | PROHIBITED"""

    __tablename__ = "action_guidelines"
    guideline_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    model: Mapped[str | None] = mapped_column(String(100))
    action_type: Mapped[str] = mapped_column(String(40), nullable=False)
    stance: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    knowledge_id: Mapped[uuid.UUID] = fk("knowledge_documents.knowledge_id")
    page_no: Mapped[int | None] = mapped_column(Integer)


class CbrSetting(Base):
    """가중치·최소 표본·관찰 기간 (관리자 설정, 버전 관리). 초기값은 검증용 제안값(PROPOSED) — Owner 승인 전 운영 기준 아님."""

    __tablename__ = "cbr_settings"
    setting_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROPOSED")  # PROPOSED | APPROVED
    created_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("org_id", "version", name="uq_cbr_setting_version"),)


class OrchestratorRequest(Base):
    """개별 에이전트 → 총괄 분석 요청. 요청자 권한 범위·대상 세션은 백엔드가 확정(AI 변경 불가)."""

    __tablename__ = "orchestrator_requests"
    request_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    user_id: Mapped[uuid.UUID] = fk("users.user_id")
    session_id: Mapped[uuid.UUID] = fk("chat_sessions.session_id")
    run_id: Mapped[uuid.UUID | None] = fk("agent_runs.run_id", nullable=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)  # CBR_ANALYSIS
    input: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="QUEUED")  # QUEUED|RUNNING|COMPLETED|FAILED
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    engine: Mapped[str] = mapped_column(String(40), nullable=False)  # cbr-rules-0.1.0 (MVP) | (6단계) orchestrator-claude
    settings_version: Mapped[int | None] = mapped_column(Integer)
    result: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ToolCall(Base):
    """도구 실행 로그 (개별 에이전트·총괄 공통)."""

    __tablename__ = "tool_calls"
    call_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    caller: Mapped[str] = mapped_column(String(20), nullable=False)  # AGENT | ORCHESTRATOR
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    orchestrator_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    tool: Mapped[str] = mapped_column(String(60), nullable=False)
    args: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    total_count: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- 검증/평가
class ValidationCase(Base):
    __tablename__ = "validation_cases"
    case_id: Mapped[uuid.UUID] = pk()
    case_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    candidate_id: Mapped[uuid.UUID | None] = fk("record_candidates.candidate_id", nullable=True)
    run_id: Mapped[uuid.UUID | None] = fk("agent_runs.run_id", nullable=True)  # 개인 에이전트 실행 평가 (검색 누락·출처·모순·환각)
    case_type: Mapped[str] = mapped_column(String(20), nullable=False, default="CANDIDATE")  # CANDIDATE | AGENT_RUN
    candidate_version: Mapped[int | None] = mapped_column(Integer)
    document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", nullable=True)
    session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False)
    scoring_version: Mapped[str] = mapped_column(String(40), nullable=False)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)  # PASS | NEEDS_INPUT | FAIL
    blocking: Mapped[bool] = mapped_column(Boolean, nullable=False)
    triggered_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    previous_case_id: Mapped[uuid.UUID | None] = fk("validation_cases.case_id", nullable=True)
    created_at: Mapped[datetime] = created()


class FailureItem(Base):
    __tablename__ = "failure_items"
    item_id: Mapped[uuid.UUID] = pk()
    case_id: Mapped[uuid.UUID] = fk("validation_cases.case_id")
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # e.g. NUM-01
    category: Mapped[str] = mapped_column(String(10), nullable=False)  # NUM, EXT, ...
    severity: Mapped[str] = mapped_column(String(10), nullable=False)  # CRITICAL | MAJOR | MINOR
    target: Mapped[str | None] = mapped_column(String(80))
    expected: Mapped[str | None] = mapped_column(Text)
    actual: Mapped[str | None] = mapped_column(Text)
    page_no: Mapped[int | None] = mapped_column(Integer)
    message_id: Mapped[str | None] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")


class Score(Base):
    """규칙/AI/관리자 점수를 각각 독립 행으로 저장. AI 점수는 MVP에서 NOT_RUN."""

    __tablename__ = "scores"
    score_id: Mapped[uuid.UUID] = pk()
    case_id: Mapped[uuid.UUID] = fk("validation_cases.case_id")
    scorer: Mapped[str] = mapped_column(String(10), nullable=False)  # RULE | AI | ADMIN
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # SCORED | NOT_RUN
    total: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    breakdown: Mapped[dict | None] = mapped_column(JSONB)
    criteria_version: Mapped[str] = mapped_column(String(40), nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    created_at: Mapped[datetime] = created()


class AdminReview(Base):
    __tablename__ = "admin_reviews"
    review_id: Mapped[uuid.UUID] = pk()
    case_id: Mapped[uuid.UUID] = fk("validation_cases.case_id")
    reviewer_id: Mapped[uuid.UUID] = fk("users.user_id")
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)  # AGREE | FALSE_POSITIVE | NEEDS_MORE
    score: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- 에이전트/세션
class Agent(Base):
    __tablename__ = "agents"
    agent_id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id"), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = created()


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    session_id: Mapped[uuid.UUID] = pk()
    session_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    agent_id: Mapped[uuid.UUID] = fk("agents.agent_id")
    user_id: Mapped[uuid.UUID] = fk("users.user_id")
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="새 대화")
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    context: Mapped[dict | None] = mapped_column(JSONB)  # 확정된 customer_id/device_id 등
    settings: Mapped[dict | None] = mapped_column(JSONB)  # {"search_mode": "AUTO"|"INTERNAL_ONLY", "web_enabled": bool}
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class Message(Base):
    __tablename__ = "messages"
    message_id: Mapped[uuid.UUID] = pk()
    session_id: Mapped[uuid.UUID] = fk("chat_sessions.session_id")
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_blocks: Mapped[dict | None] = mapped_column(JSONB)  # evidence, provider label 등
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="COMPLETE")
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("session_id", "seq", name="uq_message_session_seq"),)


class AgentRun(Base):
    """QUEUED → RUNNING → RETRIEVING → MODEL → VERIFYING → COMPLETED
    예외: NEEDS_INPUT | WAITING_MANUAL | FAILED | CANCELLED"""

    __tablename__ = "agent_runs"
    run_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    agent_id: Mapped[uuid.UUID] = fk("agents.agent_id")
    session_id: Mapped[uuid.UUID] = fk("chat_sessions.session_id")
    user_id: Mapped[uuid.UUID] = fk("users.user_id")
    request_id: Mapped[str] = mapped_column(String(80), nullable=False)
    user_message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    assistant_message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="QUEUED")
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(40), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model_id: Mapped[str | None] = mapped_column(String(80))
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    plan: Mapped[dict | None] = mapped_column(JSONB)
    retrieval: Mapped[dict | None] = mapped_column(JSONB)
    verification: Mapped[dict | None] = mapped_column(JSONB)
    manual_prompt: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("user_id", "session_id", "request_id", name="uq_run_request"),)


class RunEvent(Base):
    __tablename__ = "run_events"
    event_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[uuid.UUID] = fk("agent_runs.run_id")
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # status|retrieval|evidence|text|draft|done|error
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("run_id", "seq", name="uq_run_event_seq"),)


class AgentMemory(Base):
    """개인 메모리: 해당 agent 에서만 읽힘. 공용 지식(승인 정본)과 분리."""

    __tablename__ = "agent_memories"
    memory_id: Mapped[uuid.UUID] = pk()
    agent_id: Mapped[uuid.UUID] = fk("agents.agent_id")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created()


class WebSearchRequest(Base):
    """외부 웹 검색 실행 이력. 원문 질의는 저장하지 않고 민감정보 제거된 질의와 제거 요약만 저장한다."""

    __tablename__ = "web_search_requests"
    search_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    user_id: Mapped[uuid.UUID] = fk("users.user_id")
    run_id: Mapped[uuid.UUID | None] = fk("agent_runs.run_id", nullable=True)
    session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)  # mock | anthropic_web_search(5단계)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False)
    sanitized_query: Mapped[str | None] = mapped_column(Text)
    redaction: Mapped[dict | None] = mapped_column(JSONB)  # {"removed": {"customer_name": 1, "serial": 1, ...}, "policy": ...}
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # OK | EMPTY | ERROR | BLOCKED | DISABLED
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class WebSource(Base):
    """외부 출처. 내부 정본과 분리 저장하며 승인 전 공용 메모리에 반영하지 않는다."""

    __tablename__ = "web_sources"
    web_source_id: Mapped[uuid.UUID] = pk()
    search_id: Mapped[uuid.UUID] = fk("web_search_requests.search_id")
    run_id: Mapped[uuid.UUID | None] = fk("agent_runs.run_id", nullable=True)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    domain: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    snippet: Mapped[str | None] = mapped_column(Text)
    tier: Mapped[str] = mapped_column(String(20), nullable=False)  # MANUFACTURER | GOVERNMENT | ACADEMIC | OTHER
    published_at: Mapped[date | None] = mapped_column(Date)
    retrieved_at: Mapped[datetime] = created()
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNVERIFIED")  # UNVERIFIED | CONFLICT | BLOCKED
    injection_flags: Mapped[list | None] = mapped_column(JSONB)
    conflicts: Mapped[list | None] = mapped_column(JSONB)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False)


class SessionWorkRecord(Base):
    """개별 채팅 세션의 실시간 업무 기록 (Staging). 공식 정본이 아니며, 제출→검증→관리자 승인 후에만 정본 반영.
    status: DRAFT | SUBMITTED | VERIFIED | NEEDS_INPUT | FAILED | APPROVED | REJECTED"""

    __tablename__ = "session_work_records"
    work_record_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    session_id: Mapped[uuid.UUID] = fk("chat_sessions.session_id")
    user_id: Mapped[uuid.UUID] = fk("users.user_id")
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # 세션 내 기록 번호 (제출 후 새 기록 시작)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    schema_version: Mapped[str] = mapped_column(String(40), nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)  # WorkRecordData JSON (JSON Schema 검증)
    extractor: Mapped[str] = mapped_column(String(40), nullable=False)  # rules-1.0 | (5단계) anthropic-structured-output
    extractor_is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    candidate_id: Mapped[uuid.UUID | None] = fk("record_candidates.candidate_id", nullable=True)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("session_id", "seq", name="uq_work_record_session_seq"),)


class SessionWorkRecordRevision(Base):
    """구조화 기록의 모든 갱신(자동 추출·직원 수정) 이력. 원본 대화는 messages 에 별도 보존."""

    __tablename__ = "session_work_record_revisions"
    revision_id: Mapped[uuid.UUID] = pk()
    work_record_id: Mapped[uuid.UUID] = fk("session_work_records.work_record_id")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    actor: Mapped[str] = mapped_column(String(20), nullable=False)  # EXTRACTOR | STAFF | SYSTEM
    actor_user_id: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    run_id: Mapped[uuid.UUID | None] = fk("agent_runs.run_id", nullable=True)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    changed_fields: Mapped[list | None] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("work_record_id", "version", name="uq_work_record_rev"),)


# ---------------------------------------------------------------- 후속(6단계) 계약 + 감사
class MemoryVersion(Base):
    __tablename__ = "memory_versions"
    memory_version_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    subject_type: Mapped[str] = mapped_column(String(30), nullable=False)  # SERVICE_REPORT
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    approved_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("subject_type", "subject_id", "version", name="uq_memver"),)


class Outbox(Base):
    __tablename__ = "outbox"
    event_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")  # 6단계 worker 가 처리
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = created()


class SessionInbox(Base):
    """승인된 통합 메모리 → 권한 있는 관련 세션 전달함. 다음 실행 시 근거로 주입(delivered_at 기록)."""

    __tablename__ = "session_inbox"
    inbox_id: Mapped[uuid.UUID] = pk()
    session_id: Mapped[uuid.UUID] = fk("chat_sessions.session_id")
    event_id: Mapped[uuid.UUID] = fk("outbox.event_id")
    summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("session_id", "event_id", name="uq_inbox_session_event"),)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    audit_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID | None] = fk("orgs.org_id", nullable=True)
    actor_id: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(40))
    target_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OK")
    trace_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()
