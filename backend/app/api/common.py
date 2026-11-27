import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException, Query


def err(status: int, code: str, message: str):
    return HTTPException(status, detail={"code": code, "message": message})


def parse_uuid(v: str, what: str = "id") -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (ValueError, TypeError):
        raise err(404, "NOT_FOUND", f"{what} 없음")


def jsonable(v):
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v.normalize()) if v == v.to_integral() else format(v.normalize(), "f")
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    return v


def row(obj, *cols) -> dict:
    return {c: jsonable(getattr(obj, c)) for c in cols}


class Paging:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200)):
        self.page, self.page_size = page, page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def wrap(self, items, total: int) -> dict:
        return {"items": items, "total_count": total, "page": self.page, "page_size": self.page_size,
                "pages": (total + self.page_size - 1) // self.page_size, "status": "OK" if total else "EMPTY"}
