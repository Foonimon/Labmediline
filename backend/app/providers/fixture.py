"""FixtureProvider: 명시적 DEMO 모의 응답. 실제 AI 가 아니며 evidence 의 기록 코드·건수만 인용한다.
업무 수치(QC 값 등)는 문장에 쓰지 않고 UI 가 SQL 결과를 직접 렌더링한다."""
from .base import ModelRequest, ModelResponse

DEMO_TAG = "[DEMO 모의 응답 · 실제 AI 아님]"


def project_evidence(evidence: dict) -> dict:
    """Fixture has no LLM/tool loop: pass exactly the fields it reads.

    Full SQL rows remain in run.retrieval and evidence panels. This adapter
    projection is NOT used for real external providers.
    """
    result = {k: evidence[k] for k in ("context", "org_summary", "profile", "draft", "work_context")
              if k in evidence}
    cb = evidence.get("cbr")
    if cb:
        result["cbr"] = {k: cb[k] for k in ("narrative", "status", "error", "limits") if k in cb}
    hist = evidence.get("service_history")
    if hist:
        result["service_history"] = {"status":hist.get("status"),"total_count":hist.get("total_count", len(hist.get("records", []))),
            "records":[{k: row.get(k) for k in ("code", "occurred_at", "symptom", "action", "outcome")}
                       for row in hist.get("records", [])]}
    result["qc_history"] = [{"status":q.get("status"),"total_count":q.get("total_count"),
                              "scope":{"label":(q.get("scope") or {}).get("label","")}}
                             for q in evidence.get("qc_history", [])]
    atts = evidence.get("attachments")
    if atts:  # A33 §19: 첨부 처리 상태만(OCR 값 자체는 패널에서 원본과 대조)
        result["attachments"] = [{"type": a.get("type"), "processing": a.get("processing"),
                                  "records": [{"qc_cal_rows": r.get("qc_cal_rows"), "fields": bool(r.get("fields"))}
                                              for r in a.get("records") or []]} for a in atts]
    sim = evidence.get("similar_cases")
    if sim:
        result["similar_cases"] = {"status":sim.get("status"),"records":[{} for _ in sim.get("records",[])]}
    return result


class FixtureProvider:
    name = "fixture"

    def generate(self, req: ModelRequest) -> ModelResponse:
        ev = req.evidence or {}
        if req.purpose == "PLAN":
            # Explicit deterministic DEMO output, not actual LLM inference.
            import json
            pc=ev.get("planner_contract") or {}
            refs=[r["ref"] for r in pc.get("results",[])]
            decision={"action":"DONE","intent":"READ" if refs else "GENERAL",
                      "objective":"DEMO existing result check","answer_refs":refs,
                      "result_ref":refs[-1] if refs else None}
            return ModelResponse(status="COMPLETED",text=json.dumps(decision),provider=self.name,
                                 model_id="fixture-demo",is_demo=True)
        lines = [DEMO_TAG]
        ctx = ev.get("context") or {}
        if ctx.get("customer_name"):
            dev = ctx.get("device_label")
            lines.append(f"식별: {ctx['customer_name']}" + (f" / {dev}" if dev else "") + " (서버 규칙 식별 결과)")
        # A33 §19: 첨부를 근거로 넘긴 요청은 장비 목록보다 첨부 분석을 먼저 다룬다(OCR 후보는 확정 기록 아님).
        _proc = {"QUEUED": "대기", "PROCESSING": "처리 중", "NEEDS_REVIEW": "추출 완료·확인 필요", "APPROVED": "등록 완료",
                 "FAILED": "처리 실패", "REGISTERED": "등록 완료"}
        for a in (ev.get("attachments") or [])[:3]:
            has = any((r.get("qc_cal_rows") or r.get("fields")) for r in a.get("records") or [])
            lines.append(f"첨부 자료 확인({a.get('type') or '자료'}): 처리 상태 {_proc.get(a.get('processing'), '확인 중')} · "
                         + ("추출 후보가 있습니다 — 값은 OCR 후보이므로 우측 패널에서 원본과 대조 후 등록하세요."
                            if has else "아직 읽힌 측정값이 없습니다 — 원본 확인 또는 재처리가 필요합니다."))
        osum = (ev.get("org_summary") or {}).get("records") or []
        if osum:
            o = osum[0]
            lines.append(f"현재 등록 현황(권한 범위): 거래처 {o['customers']}곳 · 장비 {o['devices']}대 · 서비스리포트 {o['service_reports']}건 · 검수 대기 {o['review_pending']}건 · 정보 정정 승인 대기 {o['master_change_pending']}건")
        prof = ev.get("profile") or {}
        if prof.get("status") == "OK":
            recs = prof.get("records") or []
            if recs:
                lines.append(f"등록 장비 {len(recs)}대(승인 Master 기준):")
                for r in recs[:8]:
                    extra = " · ".join(x for x in [r.get("category_major"), r.get("installed_ym") and f"세팅 {r['installed_ym']}", r.get("acquisition_type"),
                                                     r.get("account_manager") and f"담당 {r['account_manager']}"] if x)
                    lines.append(f"· {r['model']} (S/N {r['serial_no']})" + (f" — {extra}" if extra else ""))
                if len(recs) > 8:
                    lines.append(f"· 외 {len(recs) - 8}대는 근거 패널에 표시")
            s = prof.get("sales") or {}
            if s.get("total_count"):
                last = s.get("recent") or []
                lines.append(f"매출명세(참고 자료) {s['total_count']}건 — 최근: " + ", ".join(f"{x['sale_date']} {x['product_name']}" for x in last[:3]))
        cb = ev.get("cbr") or {}
        if cb.get("narrative"):
            lines.append(cb["narrative"].replace("[DEMO 모의 응답 · 실제 AI 아님] ", ""))
            lines.append("수치·사례·권장 순서는 우측 '사례 분석' 패널의 SQL 집계와 규칙 정렬 결과 그대로입니다.")
        elif cb.get("status") in ("INSUFFICIENT", "FAILED"):
            lines.append("사례 분석: " + (cb.get("error") or "; ".join(cb.get("limits", [])[:1]) or "근거 부족"))
        hist = ev.get("service_history") or {}
        if hist.get("status") == "OK":
            recs = hist.get("records", [])
            lines.append(f"승인된 서비스 이력 {hist.get('total_count', len(recs))}건 중 최근 기록을 근거 패널에 표시했습니다.")
            for r in recs[:3]:
                lines.append(f"· {r['code']} {r['occurred_at']} — 증상: {r.get('symptom') or '미기재'} / 조치: {r.get('action') or '미기재'} / 결과: {r.get('outcome') or '미기재'}")
            if any((r.get("symptom") or "").find("재발") >= 0 or (r.get("symptom") or "") == (recs[0].get("symptom") or "") for r in recs[1:]):
                lines.append("이전에도 유사한 증상 기록이 있습니다. 근거 카드의 원본을 확인하세요.")
        elif hist.get("status") == "EMPTY":
            lines.append("해당 범위의 승인된 서비스 이력이 없습니다(자료 없음).")
        elif hist.get("status") in ("ERROR", "DENIED"):
            lines.append(f"이력 조회 상태: {hist.get('status')} — 기록 기반 사실을 말할 수 없습니다.")
        for q in ev.get("qc_history") or []:
            if q.get("status") == "OK":
                lines.append(f"QC 원본 {q.get('total_count')}건({q.get('scope', {}).get('label', '')})은 근거 패널 표에서 확인하세요. 수치는 DB 원본을 그대로 표시합니다.")
            elif q.get("status") == "EMPTY":
                lines.append(f"QC 기록 없음({q.get('scope', {}).get('label', '')}).")
        sim = ev.get("similar_cases") or {}
        if sim.get("status") == "OK":
            lines.append(f"권한 범위 내 타 거래처 유사 사례 {len(sim.get('records', []))}건을 별도로 표시했습니다.")
        if ev.get("draft"):
            lines.append("대화에서 업무 기록 초안을 만들었습니다. 원인은 확정되지 않았다면 '미확인'으로, 결과는 '직원 보고'로 구분됩니다. 확인 후 검토 요청을 보내세요.")
        if req.memories:
            lines.append(f"개인 메모 {len(req.memories)}건을 참고했습니다.")
        if len(lines) == 1 or (osum and len(lines) == 2):
            lines.append("특정 병원·장비를 말씀해 주시면 해당 거래처의 장비·이력을 조회합니다.") if osum else lines.append("업무 관련 병원·장비 언급이 없어 자동 조회를 생략했습니다. 병원명과 장비를 말씀해 주시면 승인 이력을 조회합니다.")
        lines.append("※ 기술 조치는 승인 매뉴얼과 담당자 확인이 필요합니다.")
        return ModelResponse(status="COMPLETED", text="\n".join(lines), provider=self.name, model_id="fixture-demo", is_demo=True)
