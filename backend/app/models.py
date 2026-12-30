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
    ai_test_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")  # 임시 외부 AI 시험 허용(관리자 지정)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")  # 임시 비밀번호 발급 후 첫 로그인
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
    attributes: Mapped[dict | None] = mapped_column(JSONB)  # 고객사 원본의 추가 열(담당 직원·확인·비고 등) 보존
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
    attributes: Mapped[dict | None] = mapped_column(JSONB)  # 원본 추가 열(세팅·제조 년월·대분류·구분·도입 형태·팀·담당·비고) 보존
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
    approved_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=True)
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
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("orgs.org_id"), primary_key=True, index=True)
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
    # 업무 단위 실행 컨텍스트 상태 (A9 3.5) — 총괄은 대화 이력이 아니라 이 상태로 재개한다
    harness_version: Mapped[str | None] = mapped_column(String(40))
    steps_done: Mapped[list | None] = mapped_column(JSONB)
    next_step: Mapped[str | None] = mapped_column(String(40))
    checkpoint: Mapped[dict | None] = mapped_column(JSONB)
    last_checkpoint_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recoverable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    delivery_status: Mapped[str | None] = mapped_column(String(20))  # DELIVERED(요청 세션) | FAILED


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


class CustomerNote(Base):
    """거래처 특이사항(공용): 채팅 “기억해: …” 또는 화면에서 직원이 남긴 메모. 정본(검증 데이터)이 아닌 직원 기록 — 작성자·일시 표시, 삭제는 비활성화."""

    __tablename__ = "customer_notes"
    note_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created()
    # 0018 (A33 §13): 신규 메모는 PROPOSED → 팀장 승인. 기존 행은 LEGACY_ACTIVE(계속 표시)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROPOSED", server_default="LEGACY_ACTIVE")
    reviewed_by: Mapped[uuid.UUID | None] = fk("users.user_id", True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_reason: Mapped[str | None] = mapped_column(Text)
    valid_until: Mapped[date | None] = mapped_column(Date)


class UserPracticeRole(Base):
    """0018 (A33 §11): 실무 팀장 역할 이력. ADMIN 과 독립. revoked_at 이 비어 있는 행만 유효."""
    __tablename__ = "user_practice_roles"
    role_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    user_id: Mapped[uuid.UUID] = fk("users.user_id")
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="TEAM_LEAD")
    department_scope: Mapped[str | None] = mapped_column(String(100))
    granted_by: Mapped[uuid.UUID] = fk("users.user_id")
    granted_at: Mapped[datetime] = created()
    revoked_by: Mapped[uuid.UUID | None] = fk("users.user_id", True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(Text)


class Material(Base):
    """0018 (A33 §16): QC·Cal 물질(Control·Calibrator·Reagent) 제품명·Lot."""
    __tablename__ = "materials"
    material_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    lot_no: Mapped[str] = mapped_column(String(100), nullable=False)
    level_or_point: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    analyte: Mapped[str | None] = mapped_column(String(100))
    expires_on: Mapped[date | None] = mapped_column(Date)
    source_document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", True)
    page_no: Mapped[int | None] = mapped_column(Integer)
    source_row: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()


class RecordMaterial(Base):
    __tablename__ = "record_materials"
    link_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    record_type: Mapped[str] = mapped_column(String(10), nullable=False)
    record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    material_id: Mapped[uuid.UUID] = fk("materials.material_id")
    role: Mapped[str | None] = mapped_column(String(30))
    source_ref: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()


class WorkActivity(Base):
    """0018 (A34-DATA-01): 전 부서 공통 업무 활동 단위. KPI 는 activity_id 단위 1회 집계."""
    __tablename__ = "work_activities"
    activity_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    request_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    incident_ref_type: Mapped[str | None] = mapped_column(String(30))
    incident_ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    performer_user_id: Mapped[uuid.UUID] = fk("users.user_id")
    performer_department: Mapped[str | None] = mapped_column(String(100))
    co_performer_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_min: Mapped[int | None] = mapped_column(Integer)
    travel_min: Mapped[int | None] = mapped_column(Integer)
    wait_min: Mapped[int | None] = mapped_column(Integer)
    customer_id: Mapped[uuid.UUID | None] = fk("customers.customer_id", True)
    activity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text)
    face_to_face: Mapped[bool | None] = mapped_column(Boolean)
    detail: Mapped[str | None] = mapped_column(Text)
    action: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    progress_status: Mapped[str | None] = mapped_column(String(20))
    resolution_status: Mapped[str | None] = mapped_column(String(20))
    follow_up: Mapped[str | None] = mapped_column(Text)
    confirmation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    confirmed_by: Mapped[uuid.UUID | None] = fk("users.user_id", True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING_AI")
    source_session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", True)
    source_message_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    source_attachment_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = created()


class WorkActivityRevision(Base):
    __tablename__ = "work_activity_revisions"
    revision_id: Mapped[uuid.UUID] = pk()
    activity_id: Mapped[uuid.UUID] = fk("work_activities.activity_id")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_id: Mapped[uuid.UUID] = fk("users.user_id")
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict] = mapped_column(JSONB, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class WorkActivityLink(Base):
    __tablename__ = "work_activity_links"
    activity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("work_activities.activity_id"), primary_key=True)
    target_type: Mapped[str] = mapped_column(String(20), primary_key=True)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)


class AssetLedgerHolding(Base):
    """0019: 자산 대장 보류함. DB 에 바로 넣지 못한 대장 행을 원문 그대로 보관 — 직원 요청 시 AI 가 구조화해 등록(RESOLVED)."""
    __tablename__ = "asset_ledger_holdings"
    holding_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
    source_token: Mapped[str] = mapped_column(String(32), nullable=False)
    ledger_row: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    sn_raw: Mapped[str | None] = mapped_column(String(200))
    sn_issue: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(100))
    maker: Mapped[str | None] = mapped_column(String(200))
    model_raw: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(300))
    note: Mapped[str | None] = mapped_column(String(300))
    raw: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="HOLD")
    resolved_device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", True)
    resolved_by: Mapped[uuid.UUID | None] = fk("users.user_id", True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()


class TeamMember(Base):
    """팀 일정 담당자 명단(대시보드). 로그인 계정과 별개 — user_id 로 연결하면 개인 에이전트·내 일정과 이어진다."""

    __tablename__ = "team_members"
    member_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    color: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created()


class TeamEvent(Base):
    """팀 공유 일정·할 일. start_date 가 없으면 '날짜 미정'(대시보드 우측 목록) — 캘린더로 끌어 놓으면 날짜가 정해진다."""

    __tablename__ = "team_events"
    event_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="TASK")  # VISIT | TASK | MEETING | LEAVE | ETC
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    start_time: Mapped[str] = mapped_column(String(5), nullable=False, default="")  # HH:MM (선택)
    assignee_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)  # team_members.member_id 목록
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.customer_id"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="TODO")  # TODO | DONE
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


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


# ---------------------------------------------------------------- 업무 연속성 (A9 PHASE 3~5, migration 0004)
class WorkJob(Base):
    """영속 업무 큐. 에이전트 실행·outbox 정리 등을 프로세스와 분리해 재시작 후에도 재개한다.
    QUEUED → RUNNING(lease) → SUCCEEDED | FAILED | QUARANTINED(반복 실패·관리자 검토)"""

    __tablename__ = "work_jobs"
    job_id: Mapped[uuid.UUID] = pk()
    job_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    kind: Mapped[str] = mapped_column(String(30), nullable=False)  # AGENT_RUN | OUTBOX_SWEEP
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)  # run_id 등
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    user_id: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="QUEUED")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    locked_by: Mapped[str | None] = mapped_column(String(120))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    harness_version: Mapped[str | None] = mapped_column(String(40))
    checkpoint: Mapped[dict | None] = mapped_column(JSONB)  # {"steps_done": [...], "next_step": ...}
    last_error: Mapped[str | None] = mapped_column(Text)
    needs_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    history: Mapped[list | None] = mapped_column(JSONB)  # 시도별 결과 [{attempt, worker, outcome, at}]
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_work_jobs_claim", "status", "lease_until"),)


class ModelSpec(Base):
    """모델 사양 — 컨텍스트 한도는 코드가 아니라 이 표에서 읽는다(A9 3.2). 실제 모델 값은 5단계 연동 시 공식 문서로 확인 후 VERIFIED."""

    __tablename__ = "model_specs"
    model_key: Mapped[str] = mapped_column(String(80), primary_key=True)  # fixture-demo | claude-opus-5-5
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    context_window: Mapped[int | None] = mapped_column(Integer)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer)
    compaction_ratio: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)  # 사용량/한도 가 이 값을 넘으면 압축 (PROPOSED)
    token_counter: Mapped[str] = mapped_column(String(40), nullable=False)  # MOCK_CHAR_ESTIMATE | API_COUNT_TOKENS
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    spec_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROPOSED")  # PROPOSED | VERIFIED | UNVERIFIED
    note: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ContextCheckpoint(Base):
    """맥락 체크포인트 — 원문은 messages 에 그대로 두고, 구조화 상태 + 원문 참조 + 요약을 분리 저장(A9 3.3)."""

    __tablename__ = "context_checkpoints"
    checkpoint_id: Mapped[uuid.UUID] = pk()
    checkpoint_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    scope: Mapped[str] = mapped_column(String(20), nullable=False)  # AGENT_SESSION | ORCH_TASK
    agent_id: Mapped[uuid.UUID | None] = fk("agents.agent_id", nullable=True)
    session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    orchestrator_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reason: Mapped[str] = mapped_column(String(20), nullable=False)  # THRESHOLD | RECOVERY | MANUAL
    from_seq: Mapped[int | None] = mapped_column(Integer)  # 압축 대상 원문 메시지 범위(원문은 삭제하지 않음)
    to_seq: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[dict] = mapped_column(JSONB, nullable=False)  # confirmed / inferred / entities / numbers / open_issues / pending / sources / errors
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    summarizer: Mapped[str] = mapped_column(String(40), nullable=False)  # rules-0.1.0 (MVP) | claude (5단계)
    model_key: Mapped[str | None] = mapped_column(String(80))
    tokens_before: Mapped[int | None] = mapped_column(Integer)
    tokens_after: Mapped[int | None] = mapped_column(Integer)
    is_mock_tokens: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    harness_version: Mapped[str] = mapped_column(String(40), nullable=False)
    verification: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # VALID | INVALID
    created_at: Mapped[datetime] = created()


class ContextHandoff(Base):
    """새 실행 컨텍스트로의 인계 기록. 검증 실패 시 완료 처리하지 않고 관리자 검토(A9 4.2)."""

    __tablename__ = "context_handoffs"
    handoff_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # SAME_SESSION | NEW_SESSION | JOB_RETRY
    checkpoint_id: Mapped[uuid.UUID | None] = fk("context_checkpoints.checkpoint_id", nullable=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    checks: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # VERIFIED | FAILED
    needs_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created()


class ContextUsage(Base):
    """실행별 컨텍스트 사용량 (모의 추정과 실제 계수를 is_mock 으로 구분)."""

    __tablename__ = "context_usage"
    usage_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    model_key: Mapped[str] = mapped_column(String(80), nullable=False)
    context_window: Mapped[int | None] = mapped_column(Integer)
    breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False)  # system/tools/history/evidence/memories/reserved_output
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    ratio: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    compacted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    checkpoint_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created()


class HarnessVersion(Base):
    """하네스(정책·프롬프트·검색 정책·분류 사전 묶음) 버전. 변경은 관리자 승인 + 회귀 통과 후에만 ACTIVE(A6-5, A9 5.2)."""

    __tablename__ = "harness_versions"
    version: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # DRAFT | APPROVED | ACTIVE | RETIRED | ROLLED_BACK
    parent_version: Mapped[str | None] = mapped_column(String(40))
    regression_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    approved_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RegressionRun(Base):
    """회귀 데이터셋 재실행 결과(하네스 변경 전후 비교)."""

    __tablename__ = "regression_runs"
    regression_run_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    harness_version: Mapped[str] = mapped_column(String(40), nullable=False)
    baseline_version: Mapped[str | None] = mapped_column(String(40))
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    results: Mapped[list] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # PASS | FAIL
    run_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    created_at: Mapped[datetime] = created()


# 대량 Excel 파일 내 중복(DUP-03) 조회용 함수 인덱스 — migration 0006 (모델에 선언해 autogenerate 가 지우지 않게 함)

# ---------------------------------------------------------------- 기준 정보(거래처·장비) 정정 요청 (Owner 2026-11-28, migration 0008)
class MasterChangeRequest(Base):
    """채팅·화면에서 직원이 올린 거래처·장비 정보 정정/추가 요청. 관리자 승인 시에만 정본에 반영(이전 값 스냅샷 보존).
    kind: UPDATE | CREATE · target_type: CUSTOMER | DEVICE · status: DRAFT | PROPOSED | APPLIED | REJECTED | CANCELLED"""

    __tablename__ = "master_change_requests"
    request_id: Mapped[uuid.UUID] = pk()
    request_code: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)  # MC-000001
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="UPDATE")
    target_type: Mapped[str] = mapped_column(String(10), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    changes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # {field: {"old": .., "new": ..}}
    reason: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="CHAT")  # CHAT | SCREEN
    session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), unique=True)  # 같은 메시지 재처리 시 중복 생성 방지
    parser: Mapped[str | None] = mapped_column(String(30))
    parse_notes: Mapped[list | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="DRAFT", index=True)
    requested_by: Mapped[uuid.UUID] = fk("users.user_id")
    reviewed_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    applied: Mapped[dict | None] = mapped_column(JSONB)  # 반영 직전 정본 스냅샷 + 반영 결과
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)



# ---------------------------------------------------------------- 매출 명세(참고 자료, migration 0009)
class SalesLine(Base):
    """고객사 매출명세서 건별 행. 참고 자료로만 적재(검증·승인 워크플로 없음, 정본 판단 근거 아님).
    거래처는 Master 이름(별칭) 정확 일치로만 연결, 미연결은 customer_id NULL 로 보존."""

    __tablename__ = "sales_lines"
    sales_line_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID | None] = fk("customers.customer_id", nullable=True)
    customer_name_raw: Mapped[str] = mapped_column(String(200), nullable=False)
    sale_date: Mapped[date | None] = mapped_column(Date, index=True)
    statement_date: Mapped[date | None] = mapped_column(Date)
    product_code: Mapped[str | None] = mapped_column(String(40))
    product_name: Mapped[str | None] = mapped_column(String(300))
    spec: Mapped[str | None] = mapped_column(String(100))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    supply_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    tax_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    lot_no: Mapped[str | None] = mapped_column(String(100))
    expiry: Mapped[str | None] = mapped_column(String(20))
    detail_note: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    tax_invoice: Mapped[str | None] = mapped_column(String(10))
    category: Mapped[str | None] = mapped_column(String(40))  # 규칙 추정(장비/시약·소모품 등) — 확정 아님
    source_file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_row: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("org_id", "source_file_sha256", "source_row", name="uq_sales_line_source_row"),
                      Index("ix_sales_lines_customer", "customer_id", "sale_date"))


Index("ix_extracted_fields_key", ExtractedField.field_name, func.upper(ExtractedField.normalized_value))


# A21 shared practical work; not an AgentRun, review candidate or calendar event.
class PracticalTask(Base):
    __tablename__ = "practical_tasks"
    task_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    assignee_id: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    customer_id: Mapped[uuid.UUID | None] = fk("customers.customer_id", nullable=True)
    device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    department: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="NORMAL")
    planned_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[str] = mapped_column(Text, nullable=False, default="")
    follow_up: Mapped[str] = mapped_column(Text, nullable=False, default="")
    parent_task_id: Mapped[uuid.UUID | None] = fk("practical_tasks.task_id", nullable=True)
    request_key: Mapped[str] = mapped_column(String(100), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("org_id","created_by","request_key",name="uq_practical_request"),)


class PracticalTaskRevision(Base):
    __tablename__ = "practical_task_revisions"
    revision_id: Mapped[uuid.UUID] = pk()
    task_id: Mapped[uuid.UUID] = fk("practical_tasks.task_id")
    actor_id: Mapped[uuid.UUID] = fk("users.user_id")
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("task_id","revision",name="uq_practical_revision"),)


class PracticalTaskLink(Base):
    __tablename__ = "practical_task_links"
    link_id: Mapped[uuid.UUID] = pk()
    task_id: Mapped[uuid.UUID] = fk("practical_tasks.task_id")
    event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("team_events.event_id"), unique=True)
    report_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("service_reports.report_id"), unique=True)
    consult_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("consultations.consult_id"), unique=True)
    work_record_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("session_work_records.work_record_id"), unique=True)
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()


class PersonalAgentSetting(Base):
    __tablename__ = "personal_agent_settings"
    agent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agents.agent_id"), primary_key=True)
    briefing_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    briefing_time: Mapped[str] = mapped_column(String(5), nullable=False, default="08:00")
    reminder_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    suggestion_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    chat_session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class PersonalBriefing(Base):
    __tablename__ = "personal_briefings"
    briefing_id: Mapped[uuid.UUID] = pk()
    agent_id: Mapped[uuid.UUID] = fk("agents.agent_id")
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    user_id: Mapped[uuid.UUID] = fk("users.user_id")
    briefing_date: Mapped[date] = mapped_column(Date, nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    generated_at: Mapped[datetime] = created()
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("agent_id","briefing_date",name="uq_personal_briefing_day"),)


# A27: explicit source-bound visit constraint. Draft staff reports are not rules.
class VisitConstraint(Base):
    __tablename__ = "visit_constraints"
    rule_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    source_note_id: Mapped[uuid.UUID] = fk("customer_notes.note_id")
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    daypart: Mapped[str] = mapped_column(String(20), nullable=False)
    weekdays: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    approved_by: Mapped[uuid.UUID | None] = fk("users.user_id", nullable=True)
    memory_version_id: Mapped[uuid.UUID | None] = fk("memory_versions.memory_version_id", nullable=True)
    supersedes_id: Mapped[uuid.UUID | None] = fk("visit_constraints.rule_id", nullable=True)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EventPlanning(Base):
    __tablename__ = "event_planning"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("team_events.event_id"), primary_key=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    movable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmed_appointment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_by: Mapped[uuid.UUID] = fk("users.user_id")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class RecordRegistration(Base):
    """A32 actual saved record, separate from independent review verdict."""
    __tablename__ = "record_registrations"
    candidate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("record_candidates.candidate_id"), primary_key=True)
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    customer_id: Mapped[uuid.UUID] = fk("customers.customer_id")
    device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", nullable=True)
    registered_by: Mapped[uuid.UUID] = fk("users.user_id")
    session_id: Mapped[uuid.UUID | None] = fk("chat_sessions.session_id", nullable=True)
    report_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("service_reports.report_id"), unique=True)
    qc_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("qc_results.qc_id"), unique=True)
    cal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("cal_events.cal_id"), unique=True)
    work_record_id: Mapped[uuid.UUID | None] = fk("session_work_records.work_record_id", nullable=True)
    basic_case_id: Mapped[uuid.UUID] = fk("validation_cases.case_id")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    review_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING_AI")
    source_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    registered_at: Mapped[datetime] = created()
    __table_args__ = (Index("ix_registration_org_review","org_id","review_status","registered_at"),)



class ComparisonStudy(Base):
    """0020 장비 비교검사 묶음(시트의 검체 1건). 환자 이름은 저장하지 않는다(검체 순번만)."""
    __tablename__ = "comparison_studies"
    study_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", True)
    mapping_id: Mapped[uuid.UUID | None] = fk("import_mappings.mapping_id", True)
    sheet_name: Mapped[str | None] = mapped_column(String(120))
    sample_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sample_label: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str | None] = mapped_column(String(300))
    external_lab: Mapped[str | None] = mapped_column(String(100))
    instrument: Mapped[str | None] = mapped_column(String(200))
    customer_id: Mapped[uuid.UUID | None] = fk("customers.customer_id", True)
    device_id: Mapped[uuid.UUID | None] = fk("devices.device_id", True)
    study_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="PROPOSED")  # PROPOSED(판독·승인 대기)|ACTIVE(관리자 승인)|REJECTED|VOID
    reader: Mapped[str] = mapped_column(String(12), nullable=False, default="MAPPING")   # MAPPING(열 매핑)|HERMES(Hermes 판독)
    reader_note: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID | None] = fk("users.user_id", True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = fk("users.user_id", True)
    created_at: Mapped[datetime] = created()


class ComparisonResult(Base):
    """0020 비교검사 항목별 결과: 외부(타 기관) 값·원내 값·단위·참고치와 계산한 차이."""
    __tablename__ = "comparison_results"
    result_id: Mapped[uuid.UUID] = pk()
    study_id: Mapped[uuid.UUID] = fk("comparison_studies.study_id")
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    source_row: Mapped[int | None] = mapped_column(Integer)
    instrument: Mapped[str | None] = mapped_column(String(200))
    analyte: Mapped[str] = mapped_column(String(200), nullable=False)
    hl_flag: Mapped[str | None] = mapped_column(String(20))
    dp_flag: Mapped[str | None] = mapped_column(String(20))
    external_raw: Mapped[str | None] = mapped_column(String(60))
    external_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    internal_raw: Mapped[str | None] = mapped_column(String(60))
    internal_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    unit: Mapped[str | None] = mapped_column(String(40))
    reference_raw: Mapped[str | None] = mapped_column(String(80))
    reference_low: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    reference_high: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    diff: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    diff_pct: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    external_in_range: Mapped[bool | None] = mapped_column(Boolean)
    internal_in_range: Mapped[bool | None] = mapped_column(Boolean)


# ---------------------------------------------------------------- 0021 장비별 시약 PARAMETER(Owner 2026-12-18, 구조만 먼저)
class ReagentParameterSet(Base):
    """장비 모델 × 검사 항목 × 시약 × 버전 = 파라미터 묶음 1개. 같은 모델·항목·시약에 ACTIVE 는 1개(부분 고유 색인).
    새 버전은 이전 묶음을 SUPERSEDED 로 남긴다(삭제 없음). 원본(엑셀 매뉴얼 시트)을 추적한다."""
    __tablename__ = "reagent_parameter_sets"
    set_id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    model_id: Mapped[uuid.UUID | None] = fk("equipment_models.model_id", True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(100))
    test_item: Mapped[str] = mapped_column(String(100), nullable=False)
    reagent_name: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    reagent_maker: Mapped[str | None] = mapped_column(String(100))
    catalog_no: Mapped[str | None] = mapped_column(String(100))
    parameter_version: Mapped[str | None] = mapped_column(String(50))
    effective_from: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="PROPOSED", server_default="PROPOSED")  # PROPOSED|ACTIVE|SUPERSEDED|VOID
    supersedes_set_id: Mapped[uuid.UUID | None] = fk("reagent_parameter_sets.set_id", True)
    source_knowledge_id: Mapped[uuid.UUID | None] = fk("knowledge_documents.knowledge_id", True)
    source_document_id: Mapped[uuid.UUID | None] = fk("documents.document_id", True)
    source_sheet: Mapped[str | None] = mapped_column(String(120))
    source_page: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = fk("users.user_id")
    created_at: Mapped[datetime] = created()
    approved_by: Mapped[uuid.UUID | None] = fk("users.user_id", True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReagentParameter(Base):
    """파라미터 묶음 안 항목 1줄. 원문 값(value_text)은 항상 보존, 숫자면 value_num 도."""
    __tablename__ = "reagent_parameters"
    param_id: Mapped[uuid.UUID] = pk()
    set_id: Mapped[uuid.UUID] = fk("reagent_parameter_sets.set_id")
    org_id: Mapped[uuid.UUID] = fk("orgs.org_id")
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    section: Mapped[str | None] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    value_text: Mapped[str] = mapped_column(Text, nullable=False)
    value_num: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    unit: Mapped[str | None] = mapped_column(String(40))
    source_row: Mapped[int | None] = mapped_column(Integer)
    source_col: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- 0022 거래처 온라인 점검 신청(Owner 2026-12-23)
class ServiceRequest(Base):
    """로그인 없는 공개 화면에서 거래처가 낸 점검 신청. 직원이 접수하면 콜(PracticalTask kind=CALL)에 연결된다.
    기관명·모델·S/N 은 신청자가 적은 그대로(정본 아님). 연락처·사진은 보유 기간 뒤 비운다."""
    __tablename__ = "service_requests"
    request_id: Mapped[uuid.UUID] = pk()
    request_no: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("orgs.org_id"), nullable=False)
    client_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="NEW", server_default="NEW")  # NEW|CLAIMED(직원이 맡음)|ACCEPTED|REJECTED
    hospital: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    requester: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False, default="", server_default="")
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    serial_no: Mapped[str] = mapped_column(String(100), nullable=False)  # Owner 2026-12-23: 양식에서 뺌 — 새 신청은 빈 값
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    error_code: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    category: Mapped[str] = mapped_column(String(12), nullable=False)
    device_state: Mapped[str] = mapped_column(String(12), nullable=False)
    occurred: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    symptom: Mapped[str] = mapped_column(Text, nullable=False)
    tried: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    visit1_date: Mapped[date] = mapped_column(Date, nullable=False)
    visit1_part: Mapped[str] = mapped_column(String(2), nullable=False)  # AM|PM
    visit2_date: Mapped[date | None] = mapped_column(Date)
    visit2_part: Mapped[str | None] = mapped_column(String(2))
    pre_visit: Mapped[str | None] = mapped_column(String(3))  # YES|NO, 0023 전 신청은 비어 있음
    visit_note: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    photos: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = created()
    call_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("practical_tasks.task_id"), unique=True)
    handled_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    co_handlers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")  # 공동 담당 직원 user_id 목록(0027). 주담당은 handled_by, 접수 뒤에는 콜 담당자
    reject_reason: Mapped[str | None] = mapped_column(String(300))
    want_guide: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")  # 신청자가 AI 사전 안내 받기를 고름(0025)
    repair_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 입고수리로 정한 때(0026). 비어 있으면 아님
    repair_in_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    ai_note: Mapped[dict | None] = mapped_column(JSONB)  # Hermes 사전 검토(0024) — app/request_precheck.py
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("org_id", "client_key", name="uq_service_request_key"),
                      Index("ix_service_request_list", "org_id", "status", "created_at"))
