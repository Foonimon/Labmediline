"""데이터 통합 관리 API: 유형별 일괄 업로드(imports API 공용), 폴더 등록, 파일별 통계, 매핑 편집·적용, 미리보기, 일괄 재검증·승인."""
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import candidates as svc
from .. import integration as integ
from ..audit import audit
from ..config import get_settings
from ..datatypes import DATA_TYPES, FIELD_SPECS, HISTORY_TYPES, MASTER_TYPES
from ..db import get_db
from ..ingest import storage
from ..models import (
    Customer,
    CustomerAlias,
    CustomerNameHistory,
    Device,
    DeviceEvent,
    Document,
    EquipmentModel,
    FailureItem,
    ImportBatch,
    ImportMapping,
    RecordCandidate,
    SourceRow,
    User,
)
from ..security import current_user, require_admin, require_data_manager, can_manage_data
from .common import Paging, err, jsonable, parse_uuid, row
from .imports import _doc_dict, finish_batch, register_file

router = APIRouter(prefix="/api/integration", tags=["integration"])


@router.get("/meta")
def meta(user: User = Depends(current_user)):
    return {"data_types": {k: v for k, v in DATA_TYPES.items() if not v.get("internal")}, "field_specs": {k: [{"field": f, "label": l, "required": r} for f, l, r in v] for k, v in FIELD_SPECS.items()},
            "master_types": sorted(MASTER_TYPES), "history_types": sorted(HISTORY_TYPES)}


@router.get("/overview")
def overview(user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    ov = integ.overview(db, user.org_id)
    files = []
    for d in db.scalars(select(Document).where(Document.org_id == user.org_id).order_by(Document.doc_no.desc()).limit(200)):
        files.append(_doc_dict(d) | {"stats": integ.file_stats(db, d), "data_type_label": DATA_TYPES[d.data_type]["label"]})
    return ov | {"files": files}


@router.get("/files/{document_id}")
def file_detail(document_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "파일 없음")
    maps = db.scalars(select(ImportMapping).where(ImportMapping.document_id == d.document_id).order_by(ImportMapping.sheet_name, ImportMapping.version)).all()
    sheets = {}
    for m in maps:
        sheets.setdefault(m.sheet_name, []).append(row(m, "mapping_id", "version", "record_type", "header_row", "headers", "mapping", "status", "missing_required", "created_at"))
    row_counts = {s: n for s, n in db.execute(select(SourceRow.sheet_name, func.count()).where(SourceRow.document_id == d.document_id, SourceRow.is_header.is_(False))
                                               .group_by(SourceRow.sheet_name))}
    cands = []
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id, RecordCandidate.status != "SUPERSEDED")
                        .order_by(RecordCandidate.sheet_name, RecordCandidate.row_no)):
        lc = svc.latest_case(db, c)
        vals = integ.norm_values(db, c)
        cands.append(row(c, "candidate_id", "record_type", "sheet_name", "row_no", "version", "status", "customer_id", "device_id")
                     | {"values": vals, "case": {"code": f"VF-{lc.case_no:03d}", "outcome": lc.outcome,
                                                 "codes": sorted({i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id))})} if lc else None})
    return {"document": _doc_dict(d) | {"data_type_label": DATA_TYPES[d.data_type]["label"]}, "stats": integ.file_stats(db, d),
            "sheets": [{"sheet_name": s, "rows": row_counts.get(s, 0), "mappings": ms, "current": ms[-1]} for s, ms in sheets.items()],
            "candidates": cands, "allowed_record_types": DATA_TYPES[d.data_type]["record_types"]}


@router.get("/files/{document_id}/rows")
def file_rows(document_id: str, sheet: str, paging: Paging = Depends(), user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "파일 없음")
    base = select(SourceRow).where(SourceRow.document_id == d.document_id, SourceRow.sheet_name == sheet)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    items = [row(r, "row_no", "page_no", "cells", "is_header") for r in db.scalars(base.order_by(SourceRow.row_no).offset(paging.offset).limit(paging.page_size))]
    return paging.wrap(items, total)


class MappingIn(BaseModel):
    record_type: str
    header_row: int | None = None
    mapping: dict[str, int | None]


@router.put("/mappings/{mapping_id}")
def update_mapping(mapping_id: str, body: MappingIn, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    m = db.get(ImportMapping, parse_uuid(mapping_id))
    if not m:
        raise err(404, "NOT_FOUND", "매핑 없음")
    d = db.get(Document, m.document_id)
    if d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "매핑 없음")
    if body.record_type not in DATA_TYPES[d.data_type]["record_types"]:
        raise err(422, "INVALID_RECORD_TYPE", "이 업로드 유형에서 허용되지 않는 기록 유형")
    valid = {f for f, _, _ in FIELD_SPECS[body.record_type]}
    mapping = {k: v for k, v in body.mapping.items() if v is not None}
    if set(mapping) - valid:
        raise err(422, "UNKNOWN_FIELD", f"알 수 없는 필드: {set(mapping) - valid}")
    if len(set(mapping.values())) != len(mapping):
        raise err(422, "DUPLICATE_COLUMN", "한 열을 여러 필드에 매핑할 수 없습니다")
    header_row = body.header_row if body.header_row is not None else m.header_row
    headers = m.headers
    if header_row != m.header_row:
        hr = db.scalar(select(SourceRow).where(SourceRow.document_id == d.document_id, SourceRow.sheet_name == m.sheet_name, SourceRow.row_no == header_row))
        if not hr:
            raise err(422, "INVALID_HEADER_ROW", "머리글 행 번호가 없습니다")
        for r in db.scalars(select(SourceRow).where(SourceRow.document_id == d.document_id, SourceRow.sheet_name == m.sheet_name)):
            r.is_header = r.row_no == header_row
        headers = hr.cells
    ver = db.scalar(select(func.max(ImportMapping.version)).where(ImportMapping.document_id == d.document_id, ImportMapping.sheet_name == m.sheet_name))
    from ..datatypes import required_fields

    missing = [f for f in required_fields(body.record_type) if f not in mapping]
    nm = ImportMapping(document_id=d.document_id, sheet_name=m.sheet_name, version=ver + 1, record_type=body.record_type, header_row=header_row,
                       headers=headers, mapping=mapping, status="INCOMPLETE" if missing else "SUGGESTED", missing_required=missing, created_by=user.user_id)
    db.add(nm)
    db.flush()
    n = 0
    if not missing:
        n = integ.apply_mapping(db, nm, user)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="integration.mapping_update", target_type="document", target_id=d.document_id,
          detail={"sheet": m.sheet_name, "version": nm.version, "missing": missing, "candidates": n})
    db.commit()
    return {"mapping": row(nm, "mapping_id", "version", "record_type", "header_row", "headers", "mapping", "status", "missing_required"), "candidates_created": n}


def _revalidate(db, cands, user) -> dict:
    out = {"revalidated": 0, "PASS": 0, "NEEDS_INPUT": 0, "FAIL": 0}
    for c in cands:
        case = svc.validate(db, c, actor_id=user.user_id)
        out["revalidated"] += 1
        out[case.outcome] += 1
    return out


@router.post("/files/{document_id}/revalidate")
def revalidate_file(document_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "파일 없음")
    cands = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id, RecordCandidate.status.not_in(integ.FINAL))).all()
    res = _revalidate(db, cands, user)
    db.commit()
    return res


@router.post("/revalidate-unlinked")
def revalidate_unlinked(user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    """기준 데이터 승인 후 미연결 이력을 재식별·재검증 (임의 연결 없음: 승인된 master 와 정확 일치할 때만 연결)."""
    cands = db.scalars(select(RecordCandidate).where(RecordCandidate.org_id == user.org_id, RecordCandidate.status.not_in(integ.FINAL),
                                                     RecordCandidate.record_type.in_(HISTORY_TYPES | {"EQUIPMENT", "EQUIPMENT_EVENT"}))).all()
    res = _revalidate(db, cands, user)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="integration.revalidate_unlinked", detail=res)
    db.commit()
    return res


@router.post("/files/{document_id}/approve-verified")
def approve_verified(document_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "파일 없음")
    ids = list(db.scalars(select(RecordCandidate.candidate_id).where(RecordCandidate.document_id == d.document_id, RecordCandidate.status == "VERIFIED")
                          .order_by(RecordCandidate.sheet_name, RecordCandidate.row_no)))
    ok, blocked = 0, []
    for cid in ids:
        sp = db.begin_nested()
        try:
            svc.approve(db, cid, user=user)
            sp.commit()
            ok += 1
        except svc.CandidateError as e:
            sp.rollback()
            svc.record_block(db, cid, user)
            blocked.append({"candidate_id": str(cid), "code": e.code, "message": e.message})
    integ.refresh_document_status(db, d.document_id)
    db.commit()
    return {"approved": ok, "blocked": blocked, "stats": integ.file_stats(db, d)}


# ------------------------------------------------------------------ 폴더 등록 (data_import/0X_*)
def _folder(data_type: str) -> Path:
    if not DATA_TYPES[data_type]["folder"]:
        raise err(422, "NO_FOLDER", "이 유형은 폴더 등록을 지원하지 않습니다(웹 업로드 사용)")
    return get_settings().data_import_dir / DATA_TYPES[data_type]["folder"]


@router.get("/folders")
def folders(user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    out = []
    for dt_key, meta in sorted(DATA_TYPES.items(), key=lambda x: x[1]["order"]):
        if not meta["folder"]:  # 통합 Master 는 업로드 전용(폴더 없음)
            continue
        p = _folder(dt_key)
        files = []
        if p.exists():
            for f in sorted(p.iterdir()):
                if f.is_file() and not f.name.startswith("."):
                    sha = storage.sha256_bytes(f.read_bytes())
                    doc = db.scalar(select(Document).where(Document.org_id == user.org_id, Document.sha256 == sha))
                    files.append({"name": f.name, "size": f.stat().st_size, "sha256": sha, "registered": bool(doc),
                                  "document_id": str(doc.document_id) if doc else None, "status": doc.status if doc else None})
        out.append({"data_type": dt_key, "label": meta["label"], "folder": f"data_import/{meta['folder']}", "files": files})
    return {"items": out}


class FolderImportIn(BaseModel):
    data_type: str
    attested: bool = False


@router.post("/folders/import")
def folder_import(body: FolderImportIn, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    if body.data_type not in DATA_TYPES or DATA_TYPES[body.data_type].get("internal"):
        raise err(422, "INVALID_DATA_TYPE", "데이터 유형 오류")
    if not body.attested:
        raise err(422, "ATTESTATION_REQUIRED", "합성 데이터 또는 사용 승인된 자료임을 확인해야 합니다")
    p = _folder(body.data_type)
    files = [f for f in sorted(p.iterdir()) if f.is_file() and not f.name.startswith(".")] if p.exists() else []
    if not files:
        raise err(422, "NO_FILES", f"{p.name} 폴더에 파일이 없습니다")
    batch = ImportBatch(org_id=user.org_id, name=f"[폴더] data_import/{p.name}", created_by=user.user_id)
    db.add(batch)
    db.flush()
    # 원본은 읽기만 하고 수정·이동·삭제하지 않는다 (저장소에는 해시 기반 사본 보존)
    results = [register_file(db, user, batch, f.name, f.read_bytes(), body.data_type, origin="FOLDER", origin_path=f"data_import/{p.name}/{f.name}") for f in files]
    return finish_batch(db, user, batch, results, body.attested)


# ------------------------------------------------------------------ Master Data 이력
@router.get("/master/customers/{customer_id}")
def customer_master(customer_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Customer, parse_uuid(customer_id))
    if not c or c.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "거래처 없음")
    from ..security import allowed_customer_ids

    if c.customer_id not in allowed_customer_ids(db, user):
        raise err(403, "DENIED", "접근 권한이 없는 거래처입니다")
    names = db.scalars(select(CustomerNameHistory).where(CustomerNameHistory.customer_id == c.customer_id).order_by(CustomerNameHistory.created_at)).all()
    aliases = db.scalars(select(CustomerAlias).where(CustomerAlias.customer_id == c.customer_id)).all()
    devs = db.scalars(select(Device).where(Device.customer_id == c.customer_id)).all()
    ev_q = select(DeviceEvent).where((DeviceEvent.from_customer_id == c.customer_id) | (DeviceEvent.to_customer_id == c.customer_id)).order_by(DeviceEvent.event_date)
    events = []
    for e in db.scalars(ev_q):
        d = db.get(Device, e.device_id)
        events.append(row(e, "event_type", "event_date", "note", "from_customer_id", "to_customer_id") | {"serial_no": d.serial_no, "model": d.model})
    return {"customer": row(c, "customer_id", "canonical_name", "region") | {"code": f"CUS-{c.customer_code:06d}"},
            "name_history": [row(n, "old_name", "new_name", "changed_on", "created_at") for n in names], "aliases": [a.alias for a in aliases],
            "devices": [row(d, "device_id", "model", "manufacturer", "serial_no", "status", "installed_at") | {"code": f"EQ-{d.device_code:06d}"} for d in devs],
            "device_events": events}


@router.get("/models")
def models(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": [row(m, "model_id", "manufacturer", "standard_name", "synonyms") for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == user.org_id))]}
