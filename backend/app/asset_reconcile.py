"""AR-01: 자산 대장(Excel) ↔ DB 장비 대조·정정 (관리자 전용).

- 대장 형식: 'No. · 구분 · 품명(제조사) · 모델명 · Serial Number · … · 현위치(일자/장소) · 비고' 머리행을 자동으로 찾는다.
- 대조는 읽기 전용. 반영은 관리자가 고른 행만, 기존 정정 요청(master change) 이력·감사·'요청 당시 값' 보호로 처리한다.
- 삭제하지 않는다: DB 에만 있는 장비는 목록으로만 보여 준다. 거래처는 자동 생성하지 않는다(거래처 Master 는 고객사 등록 자료만).
- 실제 회사 자료는 저장소에 넣지 않는다(업로드 파일은 서버 저장소의 관리자 전용 폴더에만).
"""
import hashlib
import io
import re
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timezone

from sqlalchemy import select

from . import master_changes as mc
from .config import get_settings
from .identify import resolve_customer
from .ingest.extract import norm_key
from .models import Customer, Device, MasterChangeRequest
from .names import display_forms

ACQ = {"임대": "임대", "판매": "판매", "구매": "구매", "지원임대": "지원임대"}
OWN_SITE = re.compile(r"랩메디라인|본사|창고")
CATEGORY_LABEL = {
    "MATCH": "일치", "MOVE": "설치처 변경", "NEW": "DB에 없는 장비(신규 등록 가능)", "NEW_UNRESOLVED": "DB에 없음·거래처 미식별",
    "MOVE_UNRESOLVED": "설치처 다름·대장 거래처 미식별", "OWN_SITE": "자사 보관(랩메디라인 등)", "NO_SN": "S/N 없음·손상(날짜 변환 등)",
    "DUP_SN": "대장 안 S/N 중복", "DB_MULTI": "DB 안 같은 S/N 여러 대",
}


def _sn(v) -> str:
    """S/N 정규화. '확인불능'·'확인필요'·'사용X' 같은 한글 표시값은 S/N 이 아니다(빈 값으로)."""
    s = re.sub(r"\s+", "", str(v or "")).upper()
    return "" if (not s or re.search(r"[가-힣]", s) or s in {"-", "N/A", "NA", "NONE", "X"}) else s


def _txt(v) -> str:
    return "" if v is None else str(v).strip()


def parse_ledger(data: bytes) -> dict:
    """머리행('Serial Number'·'현위치')을 찾아 행을 읽는다. 여러 시트면 머리행이 있고 데이터가 가장 많은 시트."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    best = None
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        for hi, r in enumerate(rows[:15]):
            heads = [_txt(x) for x in r]
            if any("serial" in h.lower() for h in heads) and any("현위치" in h for h in heads):
                col = {}
                for i, h in enumerate(heads):
                    hl = h.lower().replace(" ", "")
                    if "serial" in hl:
                        col["sn"] = i
                    elif h == "구분":
                        col["category"] = i
                    elif h.startswith("품명"):
                        col["maker"] = i
                    elif h.startswith("모델"):
                        col["model"] = i
                    elif h == "비고":
                        col["note"] = i
                    elif h == "현위치":
                        sub = [_txt(x) for x in (rows[hi + 1] if hi + 1 < len(rows) else [])]
                        col["loc"] = i + 1 if i + 1 < len(sub) and sub[i + 1] == "장소" else i
                body = []
                for ri, rr in enumerate(rows[hi + 1:], start=hi + 2):
                    g = lambda k: _txt(rr[col[k]]) if k in col and col[k] < len(rr) else ""  # noqa: E731
                    if (g("loc") in ("장소", "일자") and not g("sn") and not g("model")) or not any((g("sn"), g("model"), g("loc"))):
                        continue
                    raw_model = g("model")
                    model = raw_model.split(",", 1)[1].strip() if "," in raw_model else raw_model
                    raw_sn = rr[col["sn"]] if "sn" in col and col["sn"] < len(rr) else None
                    # 엑셀이 S/N 을 날짜로 바꿔 저장한 칸(예: '2295-04-01 00:00:00')은 S/N 이 아니다 — 등록·대조하지 않고 문제로 표시
                    date_sn = isinstance(raw_sn, (datetime, date))
                    issue = "엑셀이 날짜로 바꾼 S/N — 장비 명판 확인 필요" if date_sn else ("S/N 빈칸" if not g("sn") else
                                                                                   (None if _sn(g("sn")) else f"S/N 대신 '{g('sn')}'"))
                    body.append({"row": ri, "sn": "" if date_sn else _sn(g("sn")), "sn_raw": g("sn"), "sn_issue": issue,
                                 "category": g("category"), "maker": g("maker"),
                                 "model_raw": raw_model, "model": model, "location": g("loc"), "note": g("note")})
                if best is None or len(body) > len(best["rows"]):
                    best = {"sheet": ws.title, "header_row": hi + 1, "rows": body}
                break
    wb.close()
    if not best:
        raise ValueError("'Serial Number'·'현위치' 머리행을 찾지 못했습니다")
    return best


def _resolver(db, org_id):
    cache = {}

    def resolve(loc: str) -> dict:
        if loc in cache:
            return cache[loc]
        if not loc:
            out = {"status": "EMPTY"}
        elif OWN_SITE.search(loc):
            out = {"status": "OWN_SITE"}
        else:
            out = {"status": "EMPTY"}
            for name in [loc, *display_forms(loc)]:
                r = resolve_customer(db, org_id, name)
                if r["status"] == "OK" and not r["method"].startswith("FUZZY"):
                    out = {"status": "OK", "customer_id": r["customer_id"], "name": r["candidates"][0]["name"], "method": r["method"]}
                    break
                if r["status"] == "AMBIGUOUS":
                    out = {"status": "AMBIGUOUS", "candidates": [c["name"] for c in r["candidates"]][:5]}
                elif r["status"] == "OK" and out["status"] == "EMPTY":  # 유사 이름만 맞음 — 자동 반영하지 않고 후보로만
                    out = {"status": "FUZZY", "candidates": [r["candidates"][0]["name"]]}
        cache[loc] = out
        return out
    return resolve


def _model_same(ledger_model: str, device: Device) -> bool:
    a, b = norm_key(ledger_model), norm_key(device.model)
    if not a or not b:
        return True
    return a == b or a in b or b in a


def reconcile(db, admin, ledger: dict) -> dict:
    org = admin.org_id
    devices = list(db.scalars(select(Device).where(Device.org_id == org)))
    by_sn = defaultdict(list)
    for d in devices:
        by_sn[_sn(d.serial_no)].append(d)
    cust_name = {c.customer_id: c.canonical_name for c in db.scalars(select(Customer).where(Customer.org_id == org))}
    sn_count = Counter(r["sn"] for r in ledger["rows"] if r["sn"])
    resolve = _resolver(db, org)
    items, seen_sn = [], set()
    for r in ledger["rows"]:
        it = {k: r[k] for k in ("row", "sn_raw", "category", "maker", "model_raw", "location", "note")}
        it["actions"] = []
        if not r["sn"]:
            it["category_code"] = "NO_SN"
            it["sn_issue"] = r.get("sn_issue")
            items.append(it)
            continue
        seen_sn.add(r["sn"])
        if sn_count[r["sn"]] > 1:
            it["category_code"] = "DUP_SN"
            items.append(it)
            continue
        loc = resolve(r["location"])
        it["location_match"] = loc
        ds = by_sn.get(r["sn"], [])
        if len(ds) > 1:
            it["category_code"] = "DB_MULTI"
            it["device_ids"] = [str(d.device_id) for d in ds]
            items.append(it)
            continue
        if ds:
            d = ds[0]
            it.update(device_id=str(d.device_id), db_model=d.model, db_customer=cust_name.get(d.customer_id), db_status=d.status,
                      db_acquisition=(d.attributes or {}).get("acquisition_type"))
            if loc["status"] == "OK" and loc["customer_id"] != str(d.customer_id):
                it["category_code"] = "MOVE"
                it["actions"].append({"key": f"{r['row']}:move", "label": f"설치처 {it['db_customer']} → {loc['name']}"})
            elif loc["status"] == "OWN_SITE":
                it["category_code"] = "OWN_SITE"
            elif loc["status"] != "OK":
                it["category_code"] = "MOVE_UNRESOLVED"
            else:
                it["category_code"] = "MATCH"
            if r["model"] and not _model_same(r["model"], d):
                it["model_diff"] = True
                it["actions"].append({"key": f"{r['row']}:model", "label": f"모델 {d.model} → {r['model']}", "default": False})
            acq = ACQ.get(r["note"])
            if acq and it["db_acquisition"] != acq:
                it["actions"].append({"key": f"{r['row']}:acq", "label": f"도입 형태 {it['db_acquisition'] or '없음'} → {acq}"})
        else:
            if loc["status"] == "OK" and r["model"]:
                it["category_code"] = "NEW"
                it["actions"].append({"key": f"{r['row']}:new", "label": f"{loc['name']}에 {r['model']} ({r['sn_raw']}) 신규 등록"})
            else:
                it["category_code"] = "OWN_SITE" if loc["status"] == "OWN_SITE" else "NEW_UNRESOLVED"
        items.append(it)
    db_only = [{"device_id": str(d.device_id), "sn": d.serial_no, "model": d.model, "customer": cust_name.get(d.customer_id), "status": d.status}
               for sn, ds in by_sn.items() if sn and sn not in seen_sn for d in ds]
    summary = Counter(i["category_code"] for i in items)
    return {"sheet": ledger["sheet"], "rows": len(items), "summary": {k: {"count": summary.get(k, 0), "label": v} for k, v in CATEGORY_LABEL.items()},
            "model_diff": sum(1 for i in items if i.get("model_diff")), "acquisition_diff": sum(1 for i in items for a in i["actions"] if a["key"].endswith(":acq")),
            "db_only": {"count": len(db_only), "items": db_only[:500], "note": "대장에 없는 DB 장비 — 자동 삭제·비활성 없음(확인용)"},
            "unresolved_locations": Counter(i["location"] for i in items if i.get("category_code") in ("NEW_UNRESOLVED", "MOVE_UNRESOLVED")).most_common(50),
            "items": items}


# ------------------------------------------------------------------ 업로드 보관·반영
def _dir():
    p = get_settings().storage_dir / "asset_reconcile"
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_upload(data: bytes) -> str:
    token = hashlib.sha256(data).hexdigest()[:32]
    (_dir() / f"{token}.xlsx").write_bytes(data)
    return token


def load_upload(token: str) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{32}", token or ""):
        raise ValueError("잘못된 대조 번호")
    p = _dir() / f"{token}.xlsx"
    if not p.exists():
        raise ValueError("대조 파일이 없습니다 — 다시 올려 주세요")
    return p.read_bytes()


def apply(db, admin, token: str, keys: list[str]) -> dict:
    """선택한 조치만 반영. 반영 시점 DB 로 다시 대조해, 미리보기 이후 바뀐 행은 반영하지 않는다(요청 당시 값 보호)."""
    rep = reconcile(db, admin, parse_ledger(load_upload(token)))
    want = set(keys)
    by_row = {i["row"]: i for i in rep["items"]}
    results = []
    for key in keys:
        row_no, op = key.split(":", 1)
        it = by_row.get(int(row_no))
        if not it or key not in {a["key"] for a in it["actions"]}:
            results.append({"key": key, "status": "SKIPPED", "reason": "현재 DB 기준 더 이상 해당 조치가 아님"})
            continue
        try:
            with db.begin_nested():
                req = _request(db, admin, it, op)
                db.add(req)
                db.flush()
                if req.kind == "UPDATE":
                    mc.refresh_old(db, req)  # 현재 값을 '요청 당시 값'으로 기록 → 반영 직전 다시 비교
                req.status = "PROPOSED"
                out = mc.apply(db, req, admin, f"자산 대장 대조 반영(행 {row_no})")
            results.append({"key": key, "status": "APPLIED", "request_code": f"MC-{req.request_code:06d}", "target_id": str(req.target_id),
                            "after": out.get("after") if isinstance(out, dict) else None})
        except mc.Stale as e:
            results.append({"key": key, "status": "STALE", "reason": str(e)[:200]})
        except Exception as e:  # 한 행 실패가 다른 행을 막지 않게
            results.append({"key": key, "status": "ERROR", "reason": f"{type(e).__name__}: {str(e)[:150]}"})
    from .audit import audit
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="asset_reconcile.apply", target_type="ledger", target_id=token,
          detail={"requested": len(want), "applied": sum(r["status"] == "APPLIED" for r in results)})
    return {"results": results, "applied": sum(r["status"] == "APPLIED" for r in results), "at": datetime.now(timezone.utc).isoformat()}


def _request(db, admin, it, op) -> MasterChangeRequest:
    base = dict(org_id=admin.org_id, source="LEDGER", parser="asset-reconcile-1", requested_by=admin.user_id,
                reason=f"자산 대장 행 {it['row']}: {it['location']} · {it['model_raw']} · {it['sn_raw']}"[:900])
    if op == "move":
        return MasterChangeRequest(**base, kind="UPDATE", target_type="DEVICE", target_id=uuid.UUID(it["device_id"]),
                                   changes={"customer_id": {"new": it["location_match"]["customer_id"], "new_label": it["location_match"]["name"]}})
    if op == "model":
        return MasterChangeRequest(**base, kind="UPDATE", target_type="DEVICE", target_id=uuid.UUID(it["device_id"]),
                                   changes={"model": {"new": it["model_raw"].split(",", 1)[-1].strip()}})
    if op == "acq":
        return MasterChangeRequest(**base, kind="UPDATE", target_type="DEVICE", target_id=uuid.UUID(it["device_id"]),
                                   changes={"attr:acquisition_type": {"new": ACQ[it["note"]]}})
    if op == "new":
        attrs = {"attr:acquisition_type": {"new": ACQ[it["note"]]}} if ACQ.get(it["note"]) else {}
        return MasterChangeRequest(**base, kind="CREATE", target_type="DEVICE", target_id=None,
                                   changes={"customer_id": {"new": it["location_match"]["customer_id"], "new_label": it["location_match"]["name"]},
                                            "model": {"new": it["model_raw"].split(",", 1)[-1].strip()}, "serial_no": {"new": it["sn_raw"].strip()},
                                            **({"manufacturer": {"new": it["maker"]}} if it["maker"] else {}), **attrs})
    raise ValueError(f"알 수 없는 조치: {op}")
