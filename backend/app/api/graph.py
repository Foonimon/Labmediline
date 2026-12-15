"""사내 DB 지식 그래프 API(Owner 2026-12-15) — app/kgraph.py. 보는 사람의 거래처 범위 안만."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import kgraph
from ..db import get_db
from ..models import User
from ..security import allowed_customer_ids, current_user

router = APIRouter(prefix="/api/graph", tags=["graph"])


def _g(db, user):
    return kgraph.build(db, user.org_id, allowed_customer_ids(db, user))


@router.get("")
def graph(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _g(db, user)


@router.get("/neighbors")
def neighbors(node: str = Query(..., max_length=200), limit: int = Query(30, ge=1, le=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return kgraph.neighbors(_g(db, user), node, limit)


@router.get("/find")
def find(q: str = Query(..., min_length=1, max_length=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _g(db, user)
    hits = kgraph.find(g, q)
    return {"items": hits, "top": kgraph.neighbors(g, hits[0]["id"], 15) if hits else None}
