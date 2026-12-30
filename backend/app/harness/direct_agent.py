"""직접 대화형 에이전트 (Owner 2026-11-30).

일반 Claude·Gemini 웹 채팅처럼 모델이 대화와 일반 지식으로 바로 답하고, 회사 정보가 필요할 때만
회사 DB 도구를 스스로 호출한다. 무거운 선처리(규칙 계획·대형 JSON 계약·문장별 계약 검증)는 이 경로에서 쓰지 않는다.

유지하는 안전장치(서버):
- 모든 도구는 tools.execute 로 실행 — 입력 검증·조직·거래처 권한 범위를 매번 서버가 확인(모델은 SQL·DB 직접 접근 없음).
- 쓰기는 기존 안전 도구만(일정 apply_schedule 의 권한·충돌·일괄 확인, Master 변경은 초안/카드). 승인 대행 없음.
- 도구 호출 기록(이름·인수·상태·건수·시간)과 사용 모델을 실행 기록에 남긴다.
- 답변 검증기(규칙 엔진 후처리)는 두지 않는다(Owner 2026-11-30, 향후 총괄 AI 오케스트레이터 하네스 몫).
- 실패하면 규칙 엔진 대체 답 없이 실패 상태·사유만 기록·안내한다(DIRECT_AGENT_FAILED).
"""
from __future__ import annotations

import json
from decimal import Decimal
import uuid
import logging
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select

from ..config import get_settings
from ..models import Message
from . import fact_check, freshness, grounding_guard, tools

log = logging.getLogger("labmediline.direct_agent")
if not log.handlers:  # uvicorn 은 앱 로거를 설정하지 않는다 — 배포 로그에서 호출별 지연을 보려면 INFO 를 직접 출력
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)

# 회사 DB 도구(읽기 + 초안/제안). 쓰기 일정은 apply_schedule(서버 검증) — 호출자가 허용할 때만.
READ_TOOLS = [
    "resolve_customer", "list_devices", "get_customer_profile", "search_devices_org", "get_org_summary",
    "search_failure_cases", "get_service_report", "search_service_history", "get_qc_history", "get_cal_history",
    "search_consultations", "search_manuals", "read_manual_page", "show_source_pages", "get_team_members", "get_schedule", "get_schedule_event",
    "get_practical_tasks", "get_my_activities", "get_activity_kpi", "search_asset_holdings", "register_asset_holding", "prepare_visit", "get_session_attachments", "classify_attachment", "save_customer_note", "update_work_record", "record_activity", "link_record_material", "draft_master_change", "submit_master_change", "propose_record_registration", "save_work_record", "register_record", "get_my_questions", "answer_question", "ask_colleague", "find_related", "semantic_case_search", "nearby_same_model_customers",
    "save_personal_memory", "save_web_finding", "search_shared_knowledge", "ask_hermes", "save_chat_knowledge", "search_comparisons",
    "get_schedule_recommendation", "propose_schedule",   # REC-06(인터뷰 16): 일정 추천 조회·변경 제안(제안은 쓰기 없음)
    "make_chart", "make_document", "register_call", "update_call", "list_calls", "generate_image",   # 지시서 §19·§20·§21·§25: DB 계산 그래프·업무 자료 파일(정본 등록 아님)
]

# Tests inject MockTransport here (httpx for Gemini, httpx2 for Claude). Production uses the real network.
GEMINI_TRANSPORT = None
CLAUDE_TRANSPORT = None


class Budget:
    """전체 시간 상한. 외부 호출 직전마다 남은 시간·권한을 확인하고, 트랜잭션을 닫고, 작업 lease 를 갱신한다."""

    def __init__(self, ctx, seconds: float):
        self.ctx, self.deadline = ctx, (time.monotonic() + seconds) if seconds and seconds > 0 else float("inf")   # 0=무제한

    def remaining(self) -> float:
        return self.deadline - time.monotonic()

    def before_http(self) -> float:
        from .. import jobs
        left = self.remaining()
        if left < 3:
            raise AgentError("AGENT_TIMEOUT")
        db = self.ctx.db
        try:
            if jobs.current_job.get():
                jobs.renew(db)  # 다른 worker 가 같은 작업을 다시 잡지 않게(일정 쓰기 중복 방지)
        except Exception as e:  # lease 를 잃었으면 더 진행하지 않는다
            raise AgentError("AGENT_LEASE_LOST", str(e)[:120])
        db.refresh(self.ctx.user)
        if not self.ctx.user.active:
            raise AgentError("AGENT_USER_REVOKED")
        db.commit()  # 외부 호출 동안 DB 트랜잭션·잠금을 잡고 있지 않는다
        return min(45.0, left)


class AgentError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code, self.detail = code, detail


WEB_ON = ("웹 검색 도구(web_search, 외부 공개 웹)를 쓸 수 있다. 사용자가 웹 검색을 요청하거나 매뉴얼·수리/점검 방법·에러 코드·최신 제품 정보 등 "
          "공개 자료가 필요하면 실제로 검색한다. 검색어에는 장비 모델·증상 같은 공개 용어만 쓰고 거래처명·개인정보·S/N 은 넣지 않는다. "
          "답에서는 '웹검색 결과'와 '회사 DB 조회 결과'를 구분해 쓰고 웹 출처(제목·링크)를 붙인다. 검색이 실패하거나 결과가 없으면 "
          "그렇다고 분명히 말하고 웹에서 찾은 것처럼 쓰지 않는다.")
WEB_UNAVAILABLE = ("사용자가 이 대화에서 웹 검색을 켰지만, 이 서버에는 실제 외부 웹 검색이 아직 연결(활성화)되어 있지 않다. "
                   "웹 검색을 요청받으면 '현재 웹 검색 기능이 서버에서 활성화되어 있지 않아 실제 검색을 하지 못했다(관리자 설정 필요)'고 밝히고, "
                   "웹에서 찾았다고 말하지 않는다. 일반 지식으로 답할 때는 그렇다고 짧게 밝힌다.")
WEB_OFF = ("사용자가 이 대화에서 웹 검색을 껐다(또는 내부 DB 전용). 외부 웹 검색을 하지 않는다. 웹 검색을 요청받으면 "
           "채팅창의 '웹 검색' 설정을 켜야 한다고 안내하고, 웹에서 찾았다고 말하지 않는다.")


from .material_tools import DRAW_RULE  # noqa: E402

# 지시서 §17.2 답변 모드 — 형식만 바꾼다. 회사 DB 조회·사실 대조·저장 승인 규칙은 모드와 관계없이 그대로(우회 아님).
_FMT = ("\n- 그래프는 make_chart(서버가 DB 로 계산 — 숫자를 지어내지 않음, 데이터 없으면 없다고 답함), 파일(엑셀·워드·PPT·PDF)은 make_document "
        "(표·수치는 이번 대화에서 조회한 결과나 직원이 준 자료만, 만든 파일은 회사 DB 에 등록되지 않는다고 알린다)."
        "\n- 이미지·그림 요청(Owner 2026-12-22): '못 한다'로 끝내지 않는다. ① 원본·엑셀 시트·매뉴얼 쪽을 그대로 보고 싶어 하면 show_source_pages 로 채팅에 이미지로 띄운다"
        "(검사별 파라미터 시트는 query='CREA' 처럼 검사명으로 바로, 그 밖의 위치는 search_manuals 또는 search_shared_knowledge 의 source_page). 이미지만 원하면 답은 한 줄로 짧게 쓰고 표로 옮겨 적지 않는다. ② 절차·관계·비교 도식이나 안내 그림은 직접 그린다 — " + DRAW_RULE +
        " ③ 직접 만들기 어렵거나 generate_image 가 BLOCKED 이면 ask_hermes(kind=MATERIAL)로 맡기고, 완성되면 이 대화에 바로 표시된다고 알린다. 사진 같은 그림은 만들 수 없으니 도식으로 대신한다."
        "\n- 답변 형식: Markdown 으로 쓴다(제목 ##, 굵게, 목록, 표는 GFM 표, 코드·명령은 코드 블록). 화면이 Markdown 을 그대로 보여 주므로 "
        "별표·# 를 장식용으로 쓰지 않는다. 회사 DB 사실은 어느 모드에서도 도구로 조회한 것만 쓴다.")
ANSWER_MODES = {
    "AUTO": _FMT + " 일반 질문은 간결하게, 전문 업무 분석 요청은 충분히 길고 구조적으로 답한다(억지로 짧게 줄이지 않는다).",
    "QUICK": _FMT + " [빠른 답변 모드] 핵심 결론을 먼저 1~5줄로. 근거는 한 줄 요약(필요하면 '자세히' 요청 안내).",
    "DETAILED": _FMT + " [상세 답변 모드] 결론 → 근거(조회한 기록 번호·출처) → 판단 과정 → 남은 확인 사항 순으로 충분히 자세히.",
    "REPORT": _FMT + " [보고서 모드] # 제목, ## 목차 순 섹션(요약·현황 표·분석·결론·권고·근거), 수치는 표로. 회사 DB 에 없는 수치는 만들지 않는다.",
}


def system_prompt(user, web_available, today: str) -> str:
    """web_available: bool(이전 호출 호환) 또는 availability dict."""
    if isinstance(web_available, dict):
        web = WEB_ON if web_available.get("available") else (WEB_UNAVAILABLE if web_available.get("requested") else WEB_OFF)
    else:
        web = WEB_ON if web_available else WEB_UNAVAILABLE
    return f"""너는 체외진단 의료기기 유통·기술지원 회사 Labmediline 직원의 AI 업무 비서다. 일반 Claude·Gemini 웹 채팅처럼 자연스럽고 빠르게 한국어로 답한다.
오늘(KST) {today}. 사용자: {user.name} · {user.department or '부서 미지정'}.
- 일반 지식·의학/장비 기술 상식·용어 해석은 아는 대로 바로 답한다(예: A1c·HbA1c = 당화혈색소, 해당 장비는 당화혈색소 분석기).
- 회사 고유 정보(거래처·설치 장비·S/N·서비스리포트·QC/Cal·일정·업무·수량)는 반드시 회사 DB 도구로 조회한 결과만 말한다. 짐작하거나 지어내지 않는다.
- 거래처 이름이 줄임말이거나 조금 달라도 resolve_customer 로 찾아보고, 후보가 여럿이면 짧게 되묻는다.
- 장비 질문은 list_devices·get_customer_profile 결과의 분류/모델명을 일반 지식과 연결해 답한다(예: 'a1c 장비' → 당화혈색소분석기 항목).
- (Owner 2026-12-14) 너는 이 직원의 개인 비서로서 먼저 챙긴다: 대화를 시작하면(첫 답변) get_my_questions 로 Hermes·동료가 보낸 질문·협조 요청이 있는지 보고, 있으면 다른 일보다 먼저 한 건씩 물어본다. 오늘 일정(get_schedule)·미완료 업무(get_practical_tasks)도 짧게 브리핑한다. 직원이 답하면 answer_question 으로 그 질문에 대한 답만 저장한다 — 대화의 다른 내용·개인적인 말은 절대 넣지 않는다(대화 원문은 공유되지 않음). 직원이 다른 직원에게 물어보거나 협조를 구하라고 하면 ask_colleague 로 보낸다.
- 장비 비교검사(병원 장비 vs 우리 장비 검체 비교) 자료·그래프를 물으면 resolve_customer 로 병원을 확인하고 search_comparisons(customer_id, query=항목, chart=true, limit=50)로 조회한다. 그래프는 화면에 자동으로 그려지니 답에는 항목별 회귀식(y=ax+b)·R²·검체 수와 크게 벗어난 검체만 짧게 적는다. 합격·불합격은 기준이 주어졌을 때만 판정한다.
- 비슷한 증상·같은 장비를 쓰는 병원·과거 유사 리포트를 물으면 find_related(병원명·모델·증상 낱말)로 지식 그래프에서 한 번에 찾는다(유사 리포트는 공유 증상·같은 모델 순).
- 같은 모델 장비를 쓰는 가까운 거래처(대체 장비·부품 협조 등)를 물으면 nearby_same_model_customers 로 거리순으로 찾는다(좌표 없는 곳은 거리를 지어내지 않는다).
- 증상을 직원 말 그대로 비슷한 과거 수리 사례를 찾을 때(표현이 달라도: '전원이 안 켜짐' ≈ '부팅 불가')는 semantic_case_search 를 함께 쓰고, 답에 리포트 번호(SR-xxxx)를 근거로 붙인다.
- 장애 상황을 말하면 search_failure_cases 로 과거 사례를 찾아 조치·결과를 근거와 함께 알려 준다. 과거 조치를 현재 원인으로 단정하지 않는다.
- 장비 매뉴얼·SOP·시약 파라미터(파장·반응시간·검체량·시약량·Cal 방식 등) 질문은 search_manuals(모델을 알면 model)로 찾고, 표 전체·절차 전체가 필요하면 read_manual_page(knowledge_id, page_no)로 그 쪽 전체를 읽어 확인한 값만 답한다. 답에는 매뉴얼 제목과 위치(locator: 쪽·엑셀 시트 이미지 번호)를 붙인다. 등록 매뉴얼에 없으면 없다고 말하고 값을 짐작하지 않는다.
- 방문 일정 추천을 물으면 get_schedule_recommendation 으로 후보를 조회한다. 사용자가 요청하지 않았는데 AI 가 일정 등록·변경·취소를 권하고 싶으면 propose_schedule 로 제안(기존안과 변경안 비교)만 만들고, 사용자가 다음 메시지에서 확정해야 그 내용대로 apply_schedule 을 호출한다. 제안한 같은 답변 안에서는 apply_schedule 을 부르지 않는다.
- 일정 등록·변경 요청은 apply_schedule 로 실제 처리하고(여러 건은 한 번에), 도구 결과가 OK 인 것만 '등록했다'고 말한다. 도구를 부르지 않았거나 결과가 OK 가 아니면 완료라고 말하지 않는다. 기능이 없다고 하거나 다른 프로그램을 권하지 않는다.
- 거래처·장비 신규 등록/정정은 draft_master_change 로 초안을 만든다. 장비 없이 거래처만 등록할 수도 있다(CREATE_CUSTOMER). 사용자가 등록·반영하라고 했고 필요한 값(모델·S/N 등)이 확인됐으면 이어서 submit_master_change 로 실제 처리한다(신규·정정 모두 바로 반영, 이전 값은 이력 보존). 결과 OK 일 때만 등록됐다고 말하고, 아니면 사유를 알려 준다.
- 거래처를 새로 등록하면 서버가 '신규 거래처 세팅' 업무 활동 초안을 함께 저장한다. 직원이 세팅하며 한 일·날짜·시간·결과를 말했으면 CREATE_CUSTOMER 초안의 setup_* 에 말한 것만 넣는다(없으면 비워 두고, 등록 뒤 무엇을 했는지 한 번만 짧게 묻는다). 등록 뒤에 말하면 record_activity(activity_type=SETUP, 그 customer_id)로 같은 초안에 보충한다. 예전부터 거래하던 곳을 뒤늦게 등록한다고 하면 record_setup=false. 같은 세팅을 두 번 기록하지 않는다.
- {web}
- 사용자가 사진·캡처·파일을 첨부하면 get_session_attachments 로 OCR 원문을 읽고 대화 맥락에 맞게 처리한다(예: 'S/N 캡처 보낼게' 뒤의 사진 → S/N 을 읽어 진행 중인 장비 등록 초안을 S/N 포함으로 다시 만든다). 첨부는 자동으로 등록 후보가 되지 않는다. 사용자가 서비스리포트·QC/Cal 등으로 등록하려 하면 classify_attachment → get_session_attachments → propose_record_registration 으로 확인하고, 등록 가능(eligible)하면 register_record 로 바로 사내 DB 에 저장한다.
- '기억해: …'처럼 거래처 특이사항을 남기라고 하면 save_customer_note 로 저장한다(거래처 먼저 확인). 팀장 승인 후 공유된다고 알려 준다. 거래처와 무관한 본인 메모·선호는 save_personal_memory 로 저장한다. 사용자가 대화 중 특정 내용(업무 지식·절차·결정 사항 등)을 '사내 DB에 저장해·DB화해'라고 하면 그 내용을 정리해 save_chat_knowledge 를 호출한다 — 서버는 바로 저장하지 않고 '저장 제안'(NEEDS_CONFIRMATION)을 만든다. 정리한 내용을 그대로 보여 주고 "사내 DB로 저장할까요?"라고 묻는다. 사용자가 화면의 [저장] 버튼을 누르거나 '응, 저장해'처럼 명확히 승인하면 다음 차례에 같은 도구를 다시 호출해 저장한다(질문·보류·'저장하지 마'는 승인이 아님).
- 아래에 주어지는 '개인 기억'·'승인된 공용 업무 기억'과 앞선 대화를 최대한 이어서 활용한다. 회사 공용 지식(직원이 저장한 웹 자료 등)이 필요하면 search_shared_knowledge 로 찾는다. 그래도 필요한 이전 맥락·기억을 찾지 못하면 ask_hermes 로 Hermes 에 대신 찾아 달라고 요청하고, 답은 잠시 후 이 대화에 붙는다고 알려 준다.
- 웹검색 결과 중 사내에 남길 만한 내용이 있으면 답하는 같은 차례에 save_web_finding(거래처 관련=CUSTOMER_NOTE, 장비·일반 지식=SHARED_KNOWLEDGE, 출처 URL 포함)을 호출해 '저장 제안'을 만들고, 답변 맨 끝에 "사내 DB로 저장할까요?" 라고 묻는다(화면에 내용 카드와 [저장] 버튼이 뜬다). 사용자가 버튼을 누르거나 다음 메시지에서 명확히 승인하면 저장된다 — 그때 save_web_finding 을 다시 호출한다. 승인 없이 웹 내용을 save_customer_note·update_work_record·record_activity 등 다른 저장 도구에 넣지 않는다.
- 직원이 한 일(방문·원격 지원·통화·교육·영업 접촉 등)을 말하면 record_activity 로 업무 활동 초안을 남기고 카드에서 확인하라고 안내한다. 여러 건을 말하면 건마다 따로 저장하고, 저장된 건과 저장되지 않은 건을 나눠 말한다. 시간·결과는 말한 것만 넣는다: 방문했다·확인했다는 말만으로 "해결"·"완료"를 결과에 쓰지 말고, 결과를 말하지 않았으면 비워 두고 한 번 묻는다. 결과가 DUPLICATE_SUSPECT 면 이미 있는 기록을 알려 주고, 사용자가 별개 활동이라고 할 때만 allow_duplicate=true 로 다시 기록한다.
- 직원이 현장 업무(증상·원인·조치·결과 등)를 보고하면 update_work_record 로 업무 기록(Staging)에 말한 내용만 반영하고, 빠진 핵심 항목이 있으면 짧게 묻는다. 직원이 '저장·등록·작성 완료·서비스리포트 써줘' 처럼 마무리를 말하면 save_work_record 로 바로 사내 DB 에 저장한다(Owner 2026-12-14). 결과가 NEEDS_INPUT 이면 missing 항목을 물어보고 채운 뒤 다시 저장한다. 직원이 건별(예: CRP건·CRE건)로 따로 작성해 달라고 하면 한 건씩 update_work_record → save_work_record 를 반복해 각각 저장한다. 저장 후에는 Hermes 가 사후 검증한다고 짧게 알려 준다.
- 서비스리포트·업무 기록의 증상·원인·조치·결과·후속 조치는 내용(맥락)이 바뀔 때마다 줄을 나눠(\n) 한 줄에 한 가지씩 넣는다(예: "필터 교체\n시약 라인 세척\nQC 재측정 정상"). 원래 한 문장인 것을 억지로 쪼개지 않는다.
- 장비를 DB 에서 못 찾으면 search_asset_holdings 로 자산 대장 보류함도 찾아본다. 사용자가 등록을 원하면 거래처를 확인하고(없으면 거래처부터 등록, 협력업체는 '협력업체(병원명)' 형식) register_asset_holding 으로 등록한다. S/N 이 없거나 손상이면 명판 S/N 을 물어본다.
- 서로 독립적인 조회(예: 거래처 확인 후 장비·사례·이력)는 한 번에 여러 도구를 동시에 호출해 왕복을 줄인다.
- 도구 이름·인수 이름(allow_duplicate, customer_id 등)·내부 상태 코드는 사용자에게 말하지 않고 일상어로 설명한다.
- 답은 짧고 바로 쓸 수 있게. 머리말·면책 문구를 반복하지 않는다. 회사 기록을 인용할 때는 기록 번호(SR-0001 등)를 붙인다."""


INTERNAL_PURPOSE = "INTERNAL_PERSONAL"  # 에이전트 화면 대화(chat_sessions.settings.purpose) — 거래처 응대가 아닌 내부 업무
INTERNAL_GUIDE = """
[에이전트 · 내부 업무 대화]
- 이 대화는 거래처 응대가 아니라 직원 본인의 내부 업무(할 일 정리·메모·일일보고·주간보고)를 돕는다.
- 일일보고·주간보고는 반드시 get_my_activities(업무 활동)·get_practical_tasks(실무 업무)·get_schedule(일정, scope=SELF) 조회 결과로만 작성한다. 기간: 일일=오늘, 주간=이번 주 월요일~오늘.
- 조회 결과에 없는 방문·조치·수량·시간은 지어내지 않는다. 데이터가 없거나 비어 있으면 '기록된 활동 없음'처럼 그대로 밝히고, 사용자가 말로 보충하도록 요청한다.
- 미확인 초안(DRAFT) 활동은 '(미확인 초안)'으로 표시한다. 보고서 형식: 1) 한 일 2) 진행 중·미완료 3) 다음 할 일·요청 사항.
- '메모'는 본인 개인 메모로 이 대화에 정리만 한다. 사용자가 거래처 공용 특이사항으로 남기라고 명시할 때만 save_customer_note 를 쓴다."""


# 2026-12-16 추가 도구 — Gemini 가 스키마를 거부(400)하면 이 도구들을 빼고 1회 재시도(채팅 중단 방지)
NEW_TOOLS = {"make_chart", "make_document", "register_call", "update_call", "list_calls", "generate_image", "read_manual_page", "show_source_pages"}


def _inline_refs(schema: dict) -> dict:
    """$ref·$defs 를 펼쳐 한 덩어리 스키마로(중첩 참조를 Gemini 가 못 푸는 경우 방지)."""
    defs = schema.get("$defs") or {}

    def walk(x, depth=0):
        if isinstance(x, dict):
            ref = x.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/$defs/") and depth < 8:
                base = {k: v for k, v in x.items() if k != "$ref"}
                return walk({**defs.get(ref.split("/")[-1], {}), **base}, depth + 1)
            return {k: walk(v, depth) for k, v in x.items() if k != "$defs"}
        if isinstance(x, list):
            return [walk(v, depth) for v in x]
        return x
    return walk(schema)


def tool_specs(names: list[str]) -> list[dict]:
    reg = tools.REGISTRY | tools.LIVE_REGISTRY
    out = []
    for n in names:
        if n in reg:
            model, _, desc = reg[n]
            out.append({"name": n, "description": desc, "schema": _inline_refs(tools.compact_schema(model.model_json_schema()))})
    return out


WEB_OTHER_PROVIDER_NOTE = "[이전 웹검색(Google) 근거 답변 — 다른 AI 제공자에게는 보내지 않음(약관). 필요하면 다시 검색]"
REVOKED_NOTE = "[이전 답변 생략 — 지금 권한 밖 거래처의 회사 DB 조회 결과가 들어 있음. 필요하면 다시 조회]"


def _customer_ids(v, out: set) -> set:
    """도구 인수·결과 안의 customer_id 값 모으기(재귀)."""
    if isinstance(v, dict):
        for k, x in v.items():
            if k == "customer_id" and isinstance(x, str):
                out.add(x)
            elif k == "evidence_customer_ids" and isinstance(x, list):   # 저장 시 잘린 기록의 거래처 ID(REC-03)
                out.update(str(i) for i in x)
            else:
                _customer_ids(x, out)
    elif isinstance(v, list):
        for x in v:
            _customer_ids(x, out)
    return out


def revoked(blocks, allowed) -> bool:
    """REC-01: 이 답변이 근거로 쓴 회사 DB 조회에 지금 권한 밖 거래처가 있으면 True(외부 모델 재전송·재노출 차단)."""
    if allowed is None:
        return False
    ids = _customer_ids(((blocks or {}).get("evidence") or {}).get("direct_tools") or [], set())
    ok = {str(x) for x in allowed}
    return any(i not in ok for i in ids)


def history(db, sess, umsg, turns: int, allowed=None, web_ok: bool = True) -> list[dict]:
    """세션 대화 이력(Owner 2026-12-07: 개수 제한 없이 최대). turns<=0 이면 전체. 메시지별 글자 절단 없음.
    v2.4(Owner 2026-12-15): 모델 입력 한도(chat_agent_history_max_chars)에 닿으면 오래된 대화를 버리지 않고 요약 압축(compaction)해
    앞에 붙이고, 요약은 세션 맥락에 저장해 화면에 보인다. 원문은 DB 그대로. (요약 후에도 넘치는 큰 메시지만 생략·표시)
    REC-01: allowed 가 주어지면 지금 권한 밖 거래처 조회 결과에 근거한 이전 답변은 본문 대신 생략 표지로 보낸다."""
    from . import compaction
    q = select(Message).where(Message.session_id == sess.session_id, Message.seq < umsg.seq, Message.role.in_(("user", "assistant")))
    rows = list(db.scalars(q.order_by(Message.seq.desc()).limit(turns * 2) if turns and turns > 0 else q.order_by(Message.seq.desc())))[::-1]
    items = []
    for m in rows:
        text = (m.content or "").strip()
        b = m.content_blocks or {}
        if b.get("kind") == "attachment":  # 첨부도 대화 흐름의 일부 — 내용은 get_session_attachments 로 읽는다
            text = f"[파일 첨부: {b.get('filename') or text or '파일'} · document_id {b.get('document_id')}]"
            if items and items[-1]["role"] == "user":
                items[-1]["content"] += "\n" + text
                items[-1]["seq"] = m.seq
                continue
            items.append({"seq": m.seq, "role": "user", "content": text})
            continue
        refs, web = None, False
        if text and m.role == "assistant" and revoked(b, allowed):
            text = REVOKED_NOTE
        elif text and m.role == "assistant" and not web_ok and grounding_guard.is_grounded(b):
            text = WEB_OTHER_PROVIDER_NOTE   # REC-01: Gemini 그라운딩 답변은 다른 제공자 채팅 모델로 보내지 않음(Hermes 이중 검수만 Owner 허용)
        elif text and m.role == "assistant":
            refs, web = freshness.refs(b), grounding_guard.is_grounded(b)   # 지시서 §8.1: 요약에 근거 참조 연결
        if text:
            items.append({"seq": m.seq, "role": m.role, "content": text, "refs": refs, "web": web})
    know = {k: v for x in items for k, v in ((x.get("refs") or {}).get("knowledge") or {}).items()}
    gone = set(freshness.changed_knowledge(db, sess.org_id, know)) if know else set()
    for x in items:   # 지시서 §8.2: 이후 수정·삭제된 공용 지식에 근거한 답은 확정 사실로 쓰지 않도록 표지
        n = len(set((x.get("refs") or {}).get("knowledge") or {}) & gone)
        if n:
            x["content"] += "\n" + freshness.KNOWLEDGE_NOTE.format(n=n)
    limit = get_settings().chat_agent_history_max_chars
    kept, summ = compaction.compact(sess, items, limit, db=db, allowed=allowed, web_ok=web_ok)
    out = [{"role": x["role"], "content": x["content"]} for x in kept]
    prefix = compaction.as_message(summ) if summ else ""
    dropped = 0
    while out and sum(len(x["content"]) for x in out) + len(prefix) > limit:   # 요약 후에도 넘치는 큰 메시지(드묾)
        out.pop(0)
        dropped += 1
    while out and out[0]["role"] != "user":
        out.pop(0)
        dropped += 1
    if dropped:
        prefix = (prefix + "\n" if prefix else "") + f"[앞선 대화 {dropped}건은 모델 입력 한도로 생략됨 — 필요하면 사용자에게 다시 묻거나 Hermes 에 요청]"
    if prefix:
        if out:
            out[0] = {"role": "user", "content": prefix + "\n\n" + out[0]["content"]}
        else:
            out = [{"role": "user", "content": prefix}, {"role": "assistant", "content": "(이전 대화 요약을 확인했습니다)"}]
    return out


def remember_customers(db, sess, trace: list) -> None:
    """이번 실행에서 도구 인수로 실제 쓴 거래처 ID(=AI 가 확정해 조회한 거래처)를 세션 맥락에 최근순으로 저장(최대 20)."""
    from ..models import Customer
    ids = []
    for t in trace or []:
        args = t.get("args") if isinstance(t.get("args"), dict) else {}
        cid = args.get("customer_id")
        if cid and t.get("status") in ("OK", "EMPTY", "NO_MATCH") and cid not in ids:
            ids.append(str(cid))
    if not ids:
        return
    prev = [c for c in ((sess.context or {}).get("confirmed_customers") or []) if c.get("customer_id") not in ids]
    new = []
    for cid in reversed(ids):
        try:
            c = db.get(Customer, uuid.UUID(cid))
        except ValueError:
            c = None
        if c and c.org_id == sess.org_id:
            new.append({"customer_id": cid, "name": c.canonical_name, "region": c.region})
    sess.context = {**(sess.context or {}), "confirmed_customers": (new + prev)[:20]}


def confirmed_context(sess, allowed=None) -> str:
    rows = (sess.context or {}).get("confirmed_customers") or []
    if allowed is not None:   # REC-01: 권한이 회수된 거래처는 맥락에서 뺀다
        ok = {str(x) for x in allowed}
        rows = [r for r in rows if r.get("customer_id") in ok]
    if not rows:
        return ""
    return ("\n\n## 이 대화에서 이미 확인·조회한 거래처(최근순) — 사용자가 다시 지칭하면 되묻지 말고 이 ID 로 이어서 처리\n"
            + "\n".join(f"- {r['name']}{'(' + r['region'] + ')' if r.get('region') else ''} customer_id={r['customer_id']}" for r in rows))


def recent_work_context(db, user, sess, allowed=None, limit: int = 20) -> str:
    """REC-03: 새 세션·장기 대화에서 관련 업무 복원 — 이 직원의 최근 다른 대화(제목·날짜·확인 거래처·마지막 업무 상태) 목록.
    본인 세션만, 보관(삭제) 세션 제외, 권한 밖 거래처는 빼고 보낸다. 내용이 필요하면 ask_hermes 로 Hermes 에 찾아 달라고 한다."""
    from ..models import ChatSession
    rows = db.scalars(select(ChatSession).where(ChatSession.user_id == user.user_id, ChatSession.org_id == user.org_id,
                                                ChatSession.session_id != sess.session_id, ChatSession.archived.is_(False))
                      .order_by(ChatSession.updated_at.desc()).limit(limit)).all()
    ok = {str(x) for x in allowed} if allowed is not None else None
    lines = []
    for s in rows:
        c = s.context or {}
        custs = [f"{r.get('name')}(customer_id={r.get('customer_id')})" for r in (c.get("confirmed_customers") or [])[:5]
                 if ok is None or r.get("customer_id") in ok]
        st = ((c.get("task") or {}).get("task_status") or {}).get("state") or ""
        lines.append(f"- {s.updated_at:%Y-%m-%d} '{s.title or '제목 없음'}'" + (f" · 거래처: {', '.join(custs)}" if custs else "") + (f" · 업무 상태: {st}" if st else ""))
    if not lines:
        return ""
    return ("\n\n## 이 직원의 최근 다른 대화(최근순) — 사용자가 '지난번/그때 그 건'을 말하면 여기서 찾고, 내용이 필요하면 ask_hermes 로 요청\n"
            + "\n".join(lines))


def memory_context(db, user, sess) -> tuple[str, list[str]]:
    """저장된 기억(Owner 2026-12-07: 개수 제한 없이 최대) — 이 직원의 개인 기억 전부 + 이 세션에 전달된 승인 공용 메모리.
    반환: (시스템 지침에 붙일 문단, 전달 처리할 inbox ID 목록)."""
    from ..models import Agent, AgentMemory, SessionInbox
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    mems = list(db.scalars(select(AgentMemory).where(AgentMemory.agent_id == agent.agent_id, AgentMemory.active.is_(True))
                           .order_by(AgentMemory.created_at.desc()))) if agent else []
    inbox = list(db.scalars(select(SessionInbox).where(SessionInbox.session_id == sess.session_id).order_by(SessionInbox.created_at)))
    parts = []
    if mems:
        parts.append("## 이 직원이 저장한 개인 기억(본인 확인 사실, 최신순)\n" + "\n".join(f"- {m.content}" for m in mems))
    lines = freshness.inbox_lines(db, user.org_id, inbox) if inbox else []   # 지시서 §8.2: 최신 정본과 연결(수정·폐기 반영)
    if lines:
        parts.append("## 승인된 공용 업무 기억(이 대화에 전달됨 — 표지가 붙은 항목은 최신 확인 후 사용)\n" + "\n".join(lines))
    return ("\n\n" + "\n\n".join(parts)) if parts else "", [str(i.inbox_id) for i in inbox if not i.delivered_at]


_DROP = {"trace_id"}   # REC-03: 전체 건수(total_count)·다음 페이지(next_cursor)·근거 ID(source_ids)·조회 조건(scope)은 보존


def _slim(v, top=True):
    """모델에 돌려줄 도구 결과에서 빈 값·내부 추적 필드(최상위 trace_id)만 뺀다(내용·페이지 정보는 그대로)."""
    if isinstance(v, dict):
        return {k: _slim(x, False) for k, x in v.items() if not (top and k in _DROP) and x not in (None, "", [], {})}
    if isinstance(v, list):
        return [_slim(x, False) for x in v]
    return v


def _compact(result: dict) -> str:
    """도구 결과 전체를 유효한 JSON 으로 전달(Owner 2026-12-07: 글자 수 제한 없음).
    REC-03: 결과 1건이 모델 입력 안전 한도(chat_agent_tool_result_max_chars)를 넘을 때만 앞 기록부터 담고,
    잘렸다는 사실·보낸 건수·전체 건수·다음 페이지 안내를 명시한다(데이터 손실을 숨기지 않음, 항상 유효한 JSON)."""
    slim = _slim(result)
    if isinstance(slim, dict) and isinstance(slim.get("chart"), dict):   # 지시서 §20: 그래프 점 전체 대신 요약만(화면은 서버 데이터로 그림)
        c = slim["chart"]
        slim = {**slim, "chart": {"title": c.get("title"), "unit": c.get("unit"), "n": c.get("n"), "conditions": c.get("conditions"),
                                  "series": [{"name": x["name"], "points": len(x["points"]),
                                              "min": min((p[1] for p in x["points"]), default=None), "max": max((p[1] for p in x["points"]), default=None),
                                              "first": x["points"][0] if x["points"] else None, "last": x["points"][-1] if x["points"] else None}
                                             for x in c.get("series") or []]}}
    out = json.dumps(slim, ensure_ascii=False, default=str)
    cap = get_settings().chat_agent_tool_result_max_chars
    recs = slim.get("records") if isinstance(slim, dict) else None
    if len(out) <= cap or not isinstance(recs, list) or not recs:
        return out
    lo, hi = 0, len(recs)
    while lo < hi:   # 한도 안에 들어가는 최대 기록 수(이진 탐색)
        mid = (lo + hi + 1) // 2
        if len(json.dumps({**slim, "records": recs[:mid]}, ensure_ascii=False, default=str)) + 400 <= cap:
            lo = mid
        else:
            hi = mid - 1
    total = slim.get("total_count") if isinstance(slim.get("total_count"), int) else len(recs)
    return json.dumps({**slim, "records": recs[:lo], "truncated_for_model_limit": True, "records_sent": lo, "records_in_result": len(recs),
                       "total_count": total, "note": f"모델 입력 한도로 {len(recs)}건 중 앞 {lo}건만 전달함 — 나머지는 조건을 좁히거나 다음 페이지(next_cursor)로 다시 조회"},
                      ensure_ascii=False, default=str)


def _exec(ctx, trace, name, args):
    t = time.time()
    if name not in ctx_allowed_tools(ctx):
        res = {"status": "DENIED", "error": "unknown_tool"}
    elif name == "web_search":  # 외부 공개 웹(회사 DB 아님) — 정제 질의만 별도 호출
        res = ctx.web_tool(args if isinstance(args, dict) else {})
    elif name == "apply_schedule" and (block := schedule_proposal_block(ctx, trace, args)):
        res = {"status": "DENIED", "error": block[0], "message": block[1]}
    else:
        res = tools.execute(ctx, name, args if isinstance(args, dict) else {})
        if name == "apply_schedule" and res.get("status") == "OK":
            _remember_applied(ctx, args)
    trace.append({"tool": name, "args": args, "status": res.get("status"), "total": res.get("total_count"),
                  "ms": int((time.time() - t) * 1000), "result": res})
    log.info("direct_agent tool trace=%s tool=%s status=%s total=%s ms=%d", ctx.trace_id, name, res.get("status"),
             res.get("total_count"), trace[-1]["ms"])
    return res


def _ops_key(args) -> str:
    import hashlib
    ops = (args or {}).get("operations") if isinstance(args, dict) else None
    return hashlib.sha256(json.dumps(ops, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:32]


def _remember_applied(ctx, args) -> None:
    from .work_tools import _run_and_session
    _, sess = _run_and_session(ctx)
    if sess is not None:
        done = list((sess.context or {}).get("applied_schedule_ops") or [])[-50:]
        sess.context = {**(sess.context or {}), "applied_schedule_ops": done + [_ops_key(args)]}


def schedule_proposal_block(ctx, trace, args=None) -> tuple[str, str] | None:
    """REC-06(인터뷰 16): AI 의 자발적 일정 제안은 사용자 확정 전 실제 변경 금지.
    ① 이번 답변에서 propose_schedule 을 만들었으면 같은 답변에서 apply_schedule 거부(사용자 다음 메시지 확정 필요).
    ② 바로 앞 AI 답변이 일정 제안이었고 그 제안이 모두 만료됐으면 거부(다시 제안). 실제 적용 시 권한·충돌·지문은 apply_schedule 이 재검증."""
    if any(t.get("tool") == "propose_schedule" and t.get("status") == "OK" for t in trace):
        return "PROPOSAL_AWAITS_USER", "제안은 사용자가 다음 메시지에서 확정해야 적용합니다. 제안 내용을 보여 주고 확정 여부를 물으세요."
    from datetime import datetime, timezone
    from ..models import Message
    from .work_tools import _run_and_session
    run, sess = _run_and_session(ctx)
    if not run or not run.user_message_id:
        return None
    if _ops_key(args) in ((sess.context or {}).get("applied_schedule_ops") or []):   # 같은 확정 반복·재시도 → 중복 등록 방지
        return "SCHEDULE_ALREADY_APPLIED", "이 대화에서 같은 일정 변경을 이미 적용했습니다. 다시 적용하지 않았습니다(필요하면 일정을 조회해 확인)."
    um = ctx.db.get(Message, run.user_message_id)
    prev = ctx.db.scalar(select(Message).where(Message.session_id == sess.session_id, Message.seq < um.seq, Message.role == "assistant")
                         .order_by(Message.seq.desc()).limit(1)) if um else None
    props = [r for t in (((prev.content_blocks or {}).get("evidence") or {}).get("direct_tools") or []) if prev
             if t.get("tool") == "propose_schedule" and t.get("status") == "OK" for r in (t.get("result") or {}).get("records") or []]
    now = datetime.now(timezone.utc)
    if props and all(datetime.fromisoformat(p["expires_at"]) <= now for p in props if p.get("expires_at")):
        return "PROPOSAL_EXPIRED", "일정 제안이 만료되었습니다. 최신 일정으로 다시 제안하세요."
    return None


def ctx_allowed_tools(ctx) -> set:
    return set(READ_TOOLS) | ({"apply_schedule"} if ctx.calendar_run_id else set()) | ({"web_search"} if ctx.web_tool else set())


WRITE_TOOLS = {"register_call", "update_call", "make_document", "generate_image", "apply_schedule", "draft_master_change", "submit_master_change", "propose_record_registration", "classify_attachment", "save_work_record", "register_record", "answer_question", "ask_colleague",
               "save_customer_note", "update_work_record", "record_activity", "link_record_material", "register_asset_holding",
               "save_personal_memory", "save_web_finding", "save_chat_knowledge"}
_CLAIM = re.compile(r"(등록|변경|취소|추가|반영|생성|잡아?)\s*(을|를)?\s*(완료|했|하였|됐|되었|드렸|두었|놓았)")


def unbacked_write_claim(answer: str, trace: list) -> bool:
    """서버 무결성 확인(답을 대신 쓰지 않음): '등록했다' 류 완료 주장인데 이번 실행에서 성공한 쓰기 도구 결과가 없으면 True."""
    if not _CLAIM.search(answer or ""):
        return False
    ok = {t["tool"] for t in trace if (t.get("result") or {}).get("status") == "OK"}
    if _REGISTERED.search(answer) and not _DRAFT_WORD.search(answer):  # '등록 완료'는 초안 생성만으로는 근거가 안 된다
        return not ok & {"apply_schedule", "submit_master_change", "save_work_record", "register_record"}
    return not ok & WRITE_TOOLS


_REGISTERED = re.compile(r"등록\s*(을|를|이)?\s*(완료|했|하였|됐|되었|마쳤)")
_DRAFT_WORD = re.compile(r"초안|요청|승인 대기")
CLAIM_CHECK = ("[서버 확인] 방금 답에 등록·변경 완료라고 했지만, 이번 요청에서 실제로 성공한 등록·변경 도구 결과가 없습니다. "
               "필요한 도구(일정은 apply_schedule, 여러 건은 한 번에)를 지금 호출해 처리하거나, 처리되지 않았다고 사실대로 답하세요.")


SAVE_LABEL = {"record_activity": "업무 활동", "submit_master_change": "거래처·장비 등록", "save_work_record": "업무 기록", "register_record": "기록 등록"}
_REASON = {"CUSTOMER_SCOPE_DENIED": "거래처를 확인하지 못했습니다", "DEVICE_SCOPE_DENIED": "장비를 확인하지 못했습니다", "END_BEFORE_START": "종료 시간이 시작 시간보다 빠릅니다",
           "INVALID_TIME": "시간이 맞지 않습니다", "DUPLICATE_SUSPECT": "비슷한 기록이 이미 있습니다", "WEB_CONTENT": "웹에서 가져온 내용은 이 방법으로 저장할 수 없습니다"}
_ADMIT = re.compile(r"못\s?했|못하|않았|않은|안\s?됐|안\s?되|실패|거절|이미 (있|등록|저장)")


def save_failures(trace: list) -> list[dict]:
    """이번 답변에서 저장하려다 끝내 저장되지 않은 것(서버 사실). 같은 대상이 다시 저장됐으면 뺀다."""
    def val(t, k):
        v = (t.get("args") or {}).get(k)
        return "*" if k == "start_time" and v and not re.fullmatch(r"\d\d:\d\d", str(v)) else v   # 형식이 틀린 시각을 고쳐 다시 부른 경우

    def same(x, y):
        if x["tool"] != y["tool"]:
            return False
        if x["tool"] != "record_activity":   # 한 번에 한 건씩 확인하며 등록하는 도구: 뒤에 성공했으면 고쳐서 끝낸 것
            return True
        same_time = val(x, "start_time") == val(y, "start_time") or "*" in (val(x, "start_time"), val(y, "start_time"))
        return same_time and val(x, "occurred_on") == val(y, "occurred_on") and any(val(x, k) and val(x, k) == val(y, k) for k in ("customer_id", "start_time", "detail"))
    saves = [t for t in trace if t["tool"] in SAVE_LABEL]
    out = []
    for i, t in enumerate(saves):
        if t.get("status") == "OK" or any(same(t, u) and (u.get("status") == "OK" or k > i) for k, u in enumerate(saves) if u is not t):
            continue
        a, code = t.get("args") or {}, (t.get("result") or {}).get("error") or t.get("status")
        when = " ".join(str(a[k]) for k in ("occurred_on", "start_time") if a.get(k))
        out.append({"label": SAVE_LABEL[t["tool"]] + (f"({when})" if when else ""), "reason": _REASON.get(code, "필요한 내용이 부족하거나 맞지 않습니다"), "code": str(code)})
    return out


SAVE_CHECK = ("[서버 확인] 이번 요청에서 저장되지 않은 것이 있습니다: {items}. 고쳐서 저장할 수 있으면 지금 도구를 다시 호출하고, "
              "할 수 없으면 무엇이 저장됐고 무엇이 저장되지 않았는지 사유와 함께 사실대로 답하세요. 저장되지 않은 것을 저장했다고 말하지 마세요.")


def write_check(answer: str, trace: list) -> str | None:
    """완료했다는 답이 실제 저장 결과와 다르면 모델에게 돌려보낼 말."""
    bad = save_failures(trace)
    if bad and not _ADMIT.search(answer or ""):
        return SAVE_CHECK.format(items=" / ".join(f"{x['label']}: {x['reason']}" for x in bad))
    return CLAIM_CHECK if unbacked_write_claim(answer, trace) else None


def _call_log(usage, model, status, t0, ctx):
    """모델 호출 1회 계측(모델·상태·ms). 내용·키는 남기지 않는다."""
    ms = int((time.monotonic() - t0) * 1000)
    usage["calls"].append({"model": model, "status": status, "ms": ms})
    log.info("direct_agent call trace=%s model=%s status=%s ms=%d", ctx.trace_id, model, status, ms)


# ------------------------------------------------------------------ Gemini (OpenAI 호환 함수 호출)
def _retry_delay(r, cap: float = 20.0):
    """429 응답의 재시도 대기 시간(Retry-After 헤더 또는 Gemini RetryInfo.retryDelay '12s'). 모르면 5초, 상한 초과면 None."""
    sec = None
    try:
        sec = float(r.headers.get("retry-after")) if r.headers.get("retry-after") else None
    except ValueError:
        sec = None
    if sec is None:
        m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', r.text or "")
        sec = float(m.group(1)) if m else 5.0
    return sec if sec <= cap else None


BUSY = (500, 502, 503, 504)
BUSY_WAITS = (2, 5, 10)   # HT-602: 모든 모델이 혼잡(5xx)이면 이만큼(초) 기다렸다 첫 모델부터 다시 — 답변 1건에 최대 3번


def _error_text(r) -> str:
    """AI 서버가 돌려준 오류 문구(개인정보 가림, 짧게) — 원인 확인용."""
    from ..hermes_bridge import redact
    try:
        d = r.json()
        e = (d[0] if isinstance(d, list) else d).get("error") or {}
        t = f"{e.get('status') or ''} {e.get('message') or ''}".strip()
    except (ValueError, AttributeError, IndexError, KeyError):
        t = ""
    return redact(re.sub(r"\s+", " ", t or r.text or ""))[0][:300]


def _gemini_post(client, url, body, key, wait, on_text):
    """스트리밍 요청. SSE 면 본문 조각을 on_text 로 흘리고 도구 호출 조각을 합친다. JSON 응답(시험 transport 등)도 받는다.
    반환: (응답, assistant message, usage)."""
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    with client.stream("POST", url, json=body, headers=headers, timeout=httpx.Timeout(wait, connect=min(10.0, wait))) as r:
        if r.status_code != 200:
            r.read()
            return r, {}, {}
        if "text/event-stream" not in r.headers.get("content-type", ""):
            doc = json.loads(r.read())
            ch0 = (doc.get("choices") or [{}])[0]
            return r, {**(ch0.get("message") or {}), "_finish": ch0.get("finish_reason")}, doc.get("usage") or {}
        text, calls, extra, usage, finish = "", {}, None, {}, None
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            chunk = json.loads(data)
            usage = chunk.get("usage") or usage
            for ch in chunk.get("choices") or []:
                finish = ch.get("finish_reason") or finish
                d = ch.get("delta") or {}
                if d.get("extra_content"):
                    extra = d["extra_content"]
                if d.get("content"):
                    text += d["content"]
                    if on_text and not calls:
                        on_text(text)
                for tc in d.get("tool_calls") or []:
                    cur = calls.setdefault(tc.get("index", len(calls)), {"id": None, "type": "function", "function": {"name": "", "arguments": ""}})
                    cur["id"] = tc.get("id") or cur["id"]
                    fn = tc.get("function") or {}
                    cur["function"]["name"] += fn.get("name") or ""
                    cur["function"]["arguments"] += fn.get("arguments") or ""
                    if tc.get("extra_content"):  # Gemini thought signature — 다음 요청에 그대로 돌려줘야 한다
                        cur["extra_content"] = tc["extra_content"]
        msg = {"role": "assistant", "content": text or None, "_finish": finish}
        if calls:
            msg["tool_calls"] = [calls[k] for k in sorted(calls)]
        if extra:
            msg["extra_content"] = extra
        return r, msg, usage


def check_cancel(run_id) -> None:
    """실행이 취소(CANCELLED)됐으면 중단. 실행 세션과 분리된 짧은 세션으로 현재 상태만 읽는다."""
    if not run_id:
        return
    from ..db import SessionLocal
    from ..models import AgentRun
    with SessionLocal() as s2:
        if s2.scalar(select(AgentRun.status).where(AgentRun.run_id == run_id)) == "CANCELLED":
            raise AgentError("RUN_CANCELLED")


REPEAT_NOTE = "같은 조회를 이미 실행했습니다 — 결과는 앞의 도구 결과와 같습니다. 다시 조회하지 말고 지금까지의 결과로 답하세요."
FINAL_NOTE = "지금까지 실행한 조회 결과만으로 사용자에게 답하세요. 도구를 더 호출하지 마세요. 확인하지 못한 부분은 확인하지 못했다고 밝히세요."


def _rounds(max_rounds: int):
    """도구 왕복 횟수(0 이하=무제한, Owner 2026-12-08)."""
    import itertools
    return itertools.count() if not max_rounds or max_rounds <= 0 else range(max_rounds + 1)


class RepeatGuard:
    """무제한 왕복의 안전장치: 같은 도구·같은 인수는 다시 실행하지 않고 이전 결과 + 안내를 돌려준다.
    한 왕복의 호출이 모두 반복이면 stale 이 늘고, 2번 연속이면 다음 호출은 도구 없이 답변만 받는다(실패로 끝내지 않음)."""

    def __init__(self):
        self.seen, self.stale, self.force_answer = {}, 0, False

    def run(self, ctx, trace, name, args):
        key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False, default=str))
        if key in self.seen:
            return {**self.seen[key], "repeated_call": True, "note": REPEAT_NOTE}, True
        res = _exec(ctx, trace, name, args)
        self.seen[key] = res
        return res, False

    def round_done(self, all_repeated: bool):
        self.stale = self.stale + 1 if all_repeated else 0
        self.force_answer = self.stale >= 2


def _gemini(ctx, system, msgs, specs, max_rounds, trace, budget, on_text=None):
    from ..providers import test_ai

    key = test_ai.api_key("test_gemini")
    if not key:
        raise AgentError("GEMINI_KEY_MISSING")
    s = get_settings()
    models = [m.strip() for m in (s.chat_agent_gemini_models or "").split(",") if m.strip()] \
        or [test_ai.model_for("test_gemini"), *test_ai.fallback_chain("test_gemini")]
    from .. import gemini_budget   # v2.4: 조직 하루 비용 상한 → 무료 키 전환(없으면 차단). 지시서 §3: 왕복마다 예약 → 정산
    paid_key, paid_models = key, models
    lane = gemini_budget.route(ctx.db, ctx.user.org_id, paid_key, paid_models)   # 시작 판단(예약은 왕복마다)
    if lane["mode"] == "BLOCKED":
        raise AgentError("GEMINI_DAILY_CAP")
    key, models = lane["key"], lane["models"]
    run_id = getattr(ctx, "calendar_run_id", None)
    fns = [{"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["schema"]}} for s in specs]
    conv = [{"role": "system", "content": system}, *msgs]
    usage = {"rounds": 0, "models": [], "calls": [], "budget_mode": lane["mode"]}
    ctx.model_usage = usage   # 실패해도 호출 기록을 남긴다(HT-602)
    client = httpx.Client(transport=GEMINI_TRANSPORT, timeout=httpx.Timeout(45.0, connect=10.0)) if GEMINI_TRANSPORT else httpx.Client(timeout=httpx.Timeout(45.0, connect=10.0))
    model_idx = 0
    guard = RepeatGuard()
    limited = bool(max_rounds and max_rounds > 0)
    with client:
        for i in _rounds(max_rounds):
            check_cancel(run_id)   # 지시서 §17.3: 직원이 생성 중단을 누르면 다음 왕복 전에 멈춘다(이미 실행된 쓰기는 다시 하지 않음)
            final = guard.force_answer or (limited and i >= max_rounds)   # 상한이 있으면 마지막 왕복은 답변만(실패로 끝내지 않음)
            if final and not usage.get("final_forced"):
                usage["final_forced"] = True
                conv.append({"role": "user", "content": FINAL_NOTE})
            body = {"model": models[model_idx], "messages": conv, "tools": fns, "tool_choice": "none" if final else "auto", "stream": True,
                    "stream_options": {"include_usage": True}}
            if lane["mode"] != "FREE":   # 지시서 §3 ①②: 요청 전 예상 최대 비용을 원자적으로 예약(동시 요청도 상한 안). 넘으면 무료 키(없으면 차단)
                est = gemini_budget.estimate(models[model_idx], len(json.dumps(body, ensure_ascii=False)))
                nxt = gemini_budget.acquire(ctx.user.org_id, paid_key, paid_models, est, purpose="chat", run_id=run_id)
                if nxt["mode"] == "BLOCKED":
                    raise AgentError("GEMINI_DAILY_CAP")
                if nxt["mode"] == "FREE":
                    lane, key, models, model_idx = nxt, nxt["key"], nxt["models"], 0
                    usage["budget_mode"] = "FREE"
                    body["model"] = models[0]
                else:
                    lane = nxt
            wait = min(budget.before_http(), float(s.chat_agent_call_timeout_seconds))
            t0 = time.monotonic()
            try:
                r, msg, u = _gemini_post(client, f"{test_ai.BASE_URL}/chat/completions", body, key, wait, on_text)
            except httpx.TimeoutException:
                _call_log(usage, models[model_idx], "TIMEOUT", t0, ctx)
                gemini_budget.settle(lane, ctx.user.org_id, models[model_idx], usage_known=False, purpose="chat", run_id=run_id)   # 보수적: 예약액
                if model_idx + 1 < len(models) and budget.remaining() > 3:
                    model_idx += 1
                    continue
                raise AgentError("AGENT_TIMEOUT")
            except httpx.HTTPError as e:
                _call_log(usage, models[model_idx], "CONNECTION", t0, ctx)
                gemini_budget.release(lane)
                raise AgentError("GEMINI_CONNECTION", str(e)[:120])
            except BaseException:
                gemini_budget.settle(lane, ctx.user.org_id, models[model_idx], usage_known=False, purpose="chat", run_id=run_id)   # 스트림 중단 등
                raise
            _call_log(usage, models[model_idx], r.status_code, t0, ctx)
            if r.status_code != 200:
                gemini_budget.release(lane)   # 거절된 호출은 과금 없음 → 예약 반환
            if r.status_code in (404, 429, *BUSY) and model_idx + 1 < len(models):   # 404 = 모델 이름 없음 → 다음 모델
                usage["models"].append({"model": models[model_idx], "status": r.status_code})
                model_idx += 1
                continue
            if r.status_code == 429 and not usage.get("quota_waited"):
                # 무료 분당 한도: 모든 모델이 429 면 서버가 알려 준 대기 시간(최대 20초, 남은 예산 안)만큼 기다렸다 첫 모델부터 1회 재시도
                wait_s = _retry_delay(r)
                if wait_s is not None and wait_s + 5 < budget.remaining():
                    usage["quota_waited"] = wait_s
                    log.info("direct_agent quota_wait trace=%s seconds=%.1f", ctx.trace_id, wait_s)
                    if on_text:
                        on_text(f"(AI 사용량 한도로 {int(wait_s)}초 기다린 뒤 다시 시도합니다…)")
                    time.sleep(wait_s)
                    model_idx = 0
                    continue
            if r.status_code in BUSY and usage.get("busy_retries", 0) < len(BUSY_WAITS):
                # HT-602: 거절된 호출만 다시 보낸다 — 이미 실행한 도구(저장 포함)의 결과는 conv 에 있어 다시 실행되지 않는다
                wait_s = BUSY_WAITS[usage.get("busy_retries", 0)]
                if wait_s + 5 < budget.remaining():
                    usage["busy_retries"] = usage.get("busy_retries", 0) + 1
                    log.info("direct_agent busy_wait trace=%s status=%s seconds=%s", ctx.trace_id, r.status_code, wait_s)
                    if on_text:
                        on_text(f"(AI 서버가 혼잡해 {wait_s}초 뒤 다시 시도합니다…)")
                    time.sleep(wait_s)
                    model_idx = 0
                    continue
            if r.status_code == 400:
                ctx.model_error = _error_text(r)
                # 2026-12-16 운영 사고: 도구 스키마 하나를 Gemini 가 거부하면 모든 채팅이 400. 원인 문구를 남기고(대화 내용 아님),
                # 새로 추가한 도구를 빼고 한 번 다시 보내 채팅 자체는 계속 되게 한다.
                log.warning("direct_agent gemini_400 trace=%s body=%s", ctx.trace_id, (r.text or "")[:800].replace("\n", " "))
                if not usage.get("schema_retry") and any(f["function"]["name"] in NEW_TOOLS for f in fns):
                    usage["schema_retry"] = True
                    fns = [f for f in fns if f["function"]["name"] not in NEW_TOOLS]
                    continue
            if r.status_code != 200:
                raise AgentError(f"GEMINI_HTTP_{r.status_code}", _error_text(r))
            usage["rounds"] += 1
            usage["input_tokens"] = usage.get("input_tokens", 0) + int(u.get("prompt_tokens") or 0)
            usage["output_tokens"] = usage.get("output_tokens", 0) + int(u.get("completion_tokens") or 0)
            usd = gemini_budget.settle(lane, ctx.user.org_id, models[model_idx], int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0),
                                       usage_known=bool(u.get("prompt_tokens") or u.get("completion_tokens")), purpose="chat", run_id=run_id)   # ④⑤ 정산
            usage["cost_usd"] = str(Decimal(usage.get("cost_usd") or "0") + usd)
            calls = msg.get("tool_calls") or []
            if not calls:
                answer = (msg.get("content") or "").strip()
                if msg.get("_finish") == "length":
                    usage["truncated"] = True   # 출력 한도 도달 — 화면에 '이어서 쓰기'
                if not usage.get("claim_checked") and (back := write_check(answer, trace)):
                    usage["claim_checked"] = True  # 한 번만 되돌려 보낸다
                    log.info("direct_agent claim_check trace=%s", ctx.trace_id)
                    conv += [{"role": "assistant", "content": answer}, {"role": "user", "content": back}]
                    continue
                bad = [] if usage.get("fact_checked") else fact_check.unbacked_ids(answer, trace, fact_check.context_text(msgs))
                if bad:   # 지시서 §6: 조회하지 않은 기록 번호 → 한 번 되돌려 확인(답을 대신 쓰지 않음)
                    usage["fact_checked"] = True
                    log.info("direct_agent fact_check trace=%s ids=%d", ctx.trace_id, len(bad))
                    conv += [{"role": "assistant", "content": answer}, {"role": "user", "content": fact_check.FACT_CHECK.format(ids=", ".join(bad))}]
                    continue
                return answer, models[model_idx], usage, []
            conv.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls", "extra_content")} | {"role": "assistant"})
            reps = []
            for c in calls:
                fn = c.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    args = {}
                res, rep = guard.run(ctx, trace, fn.get("name"), args)
                reps.append(rep)
                conv.append({"role": "tool", "tool_call_id": c.get("id"), "content": _compact(res)})
            guard.round_done(all(reps))
            usage["repeated_calls"] = usage.get("repeated_calls", 0) + sum(reps)
    raise AgentError("AGENT_MAX_ROUNDS")


# ------------------------------------------------------------------ Claude (공식 SDK, tool use + 서버 웹 검색)
def _claude(ctx, system, msgs, specs, max_rounds, trace, web_on, budget, on_text=None):
    import anthropic

    s = get_settings()
    kwargs = {"api_key": s.anthropic_api_key, "max_retries": 2, "timeout": 60.0}
    if CLAUDE_TRANSPORT is not None:
        kwargs["http_client"] = anthropic.DefaultHttpxClient(transport=CLAUDE_TRANSPORT)
    client = anthropic.Anthropic(**kwargs)
    tool_defs = [{"name": x["name"], "description": x["description"], "input_schema": x["schema"]} for x in specs]
    if web_on:
        tool_defs.append({"type": "web_search_20260209", "name": "web_search", "max_uses": s.anthropic_web_search_max_uses})
    conv = list(msgs)
    usage = {"rounds": 0, "input_tokens": 0, "output_tokens": 0, "calls": []}
    web_sources = []
    guard = RepeatGuard()
    limited = bool(max_rounds and max_rounds > 0)
    for i in _rounds(max_rounds):
        check_cancel(getattr(ctx, "calendar_run_id", None))
        final = guard.force_answer or (limited and i >= max_rounds)
        if final and not usage.get("final_forced"):
            usage["final_forced"] = True
            conv.append({"role": "user", "content": FINAL_NOTE})
        wait = budget.before_http()
        try:
            t0 = time.monotonic()
            # 스트리밍: 답변 글자를 실시간 표시(on_text), 최종 메시지는 SDK 가 누적(get_final_message)
            with client.with_options(timeout=wait).beta.messages.stream(
                model=s.anthropic_chat_model, max_tokens=8000, system=system, messages=conv, tools=tool_defs,
                **({"tool_choice": {"type": "none"}} if final else {}),
                output_config={"effort": s.anthropic_chat_effort},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default") as stream:
                acc = ""
                for piece in stream.text_stream:
                    acc += piece
                    if on_text:
                        on_text(acc)
                resp = stream.get_final_message()
            _call_log(usage, s.anthropic_chat_model, 200, t0, ctx)
        except anthropic.RateLimitError as e:
            raise AgentError("CLAUDE_RATE_LIMIT", str(e)[:200])
        except anthropic.APIStatusError as e:
            raise AgentError(f"CLAUDE_HTTP_{e.status_code}", str(e)[:200])
        except anthropic.APITimeoutError:
            raise AgentError("AGENT_TIMEOUT")
        except anthropic.APIConnectionError as e:
            raise AgentError("CLAUDE_CONNECTION", str(e)[:200])
        usage["rounds"] += 1
        usage["input_tokens"] += int(getattr(resp.usage, "input_tokens", 0) or 0)
        usage["output_tokens"] += int(getattr(resp.usage, "output_tokens", 0) or 0)
        for b in resp.content:
            if b.type == "web_search_tool_result" and isinstance(getattr(b, "content", None), list):
                web_sources += [{"url": r.url, "title": r.title} for r in b.content if getattr(r, "url", None)]
        if resp.stop_reason == "refusal":
            raise AgentError("CLAUDE_REFUSAL")
        content = [b.model_dump(exclude_none=True) for b in resp.content]
        if resp.stop_reason == "pause_turn":
            conv.append({"role": "assistant", "content": content})
            continue
        uses = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason != "tool_use" or not uses:
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            if not usage.get("claim_checked") and (back := write_check(text, trace)):
                usage["claim_checked"] = True
                conv += [{"role": "assistant", "content": content}, {"role": "user", "content": back}]
                continue
            bad = [] if usage.get("fact_checked") else fact_check.unbacked_ids(text, trace, fact_check.context_text(msgs))
            if bad:   # 지시서 §6
                usage["fact_checked"] = True
                conv += [{"role": "assistant", "content": content}, {"role": "user", "content": fact_check.FACT_CHECK.format(ids=", ".join(bad))}]
                continue
            return text, resp.model, usage, web_sources
        conv.append({"role": "assistant", "content": content})
        results, reps = [], []
        for b in uses:
            res, rep = guard.run(ctx, trace, b.name, b.input)
            reps.append(rep)
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": _compact(res),
                            **({"is_error": True} if res.get("status") in ("ERROR", "DENIED") else {})})
        conv.append({"role": "user", "content": results})  # 모든 tool_result 를 한 메시지로
        guard.round_done(all(reps))
    raise AgentError("AGENT_MAX_ROUNDS")


def run(db, user, sess, run_obj, umsg, text, allowed, *, provider: str, allow_schedule_write: bool) -> dict:
    from . import gemini_web, grounding_guard
    from .. import answer_coach
    s = get_settings()
    ctx = tools.ToolContext(db=db, user=user, allowed=allowed, trace_id=run_obj.trace_id,
                            calendar_run_id=run_obj.run_id if allow_schedule_write else None)
    names = READ_TOOLS + (["apply_schedule"] if allow_schedule_write else [])
    # 체크박스(세션 설정)와 서버 활성 설정을 분리 판정 — 켜졌지만 미연결이면 모델·UI 모두 그렇다고 밝힌다
    web = gemini_web.availability(provider, {"search_mode": "AUTO", "web_enabled": True, **(sess.settings or {})})
    web_on = web["available"]
    budget = Budget(ctx, s.chat_agent_deadline_seconds)
    web_tool = None
    if web_on and provider != "claude":
        web_tool = ctx.web_tool = gemini_web.WebSearchTool(ctx, run_obj, budget)
    today = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d(%a)")
    system = system_prompt(user, web, today) + ANSWER_MODES.get((sess.settings or {}).get("answer_mode") or "AUTO", ANSWER_MODES["AUTO"])
    if (sess.settings or {}).get("purpose") == INTERNAL_PURPOSE:
        system += INTERNAL_GUIDE
    learned = answer_coach.for_user(db, user)   # 직원 반응에서 배운 답변 규칙(Owner 2026-12-25)
    mem_text, inbox_ids = memory_context(db, user, sess)
    system += answer_coach.prompt_part(learned) + mem_text + confirmed_context(sess, allowed) + recent_work_context(db, user, sess, allowed)
    msgs = history(db, sess, umsg, s.chat_agent_history_turns, allowed, web_ok=provider != "claude") + [{"role": "user", "content": text}]
    trace: list = []
    ctx.trace, ctx.context = trace, fact_check.context_text(msgs)
    t0 = time.time()
    if provider == "claude":
        from . import live
        try:
            answer, model_id, usage, web_sources = _claude(ctx, system, msgs, tool_specs(names), s.chat_agent_max_rounds, trace, web_on,
                                                           budget, on_text=lambda t: live.set_text(run_obj.run_id, t))
        except Exception as e:
            e.trace = trace  # FX-02: 실패해도 이미 실행된 도구 결과를 호출자가 확인할 수 있게
            raise
        finally:
            live.clear(run_obj.run_id)
        transport = "MOCK_HTTP" if CLAUDE_TRANSPORT is not None else "LIVE_PAID_APPROVED"
    else:
        from . import live
        try:
            specs = tool_specs(names) + ([gemini_web.SPEC] if web_tool else [])
            answer, model_id, usage, web_sources = _gemini(ctx, system, msgs, specs, s.chat_agent_max_rounds, trace, budget,
                                                           on_text=lambda t: live.set_text(run_obj.run_id, t))
        except Exception as e:
            e.trace = trace  # FX-02
            e.calls = [c["status"] for c in (getattr(ctx, "model_usage", None) or {}).get("calls") or []]
            raise
        finally:
            live.clear(run_obj.run_id)
        transport = "MOCK_HTTP" if GEMINI_TRANSPORT is not None else "LIVE_FREE_TRIAL"
    if not answer:
        err = AgentError("AGENT_EMPTY_ANSWER")
        err.trace = trace
        raise err
    usage["latency_ms"] = int((time.time() - t0) * 1000)
    web_evidence = web_tool.evidence() if web_tool else None
    if web_evidence:
        web_sources = web_sources + [{"url": r["url"], "title": r["title"], "is_mock": r["is_mock"]} for r in web_evidence["results"]]
    verification = fact_check.check(answer, trace, fact_check.context_text(msgs[:-1]) + "\n" + text, web_sources,   # 지시서 §6 최종 대조
                                    write_claim=unbacked_write_claim(answer, trace))
    return {"model_error": getattr(ctx, "model_error", None), "answer_rules": [answer_coach.tag(r) for r in learned], "inbox": inbox_ids, "web": web, "web_evidence": web_evidence, "answer": answer, "model_id": model_id, "provider": provider, "transport": transport,
            "is_demo": transport == "MOCK_HTTP", "usage": usage, "trace": trace, "web_sources": web_sources,
            "web_available": web_on, "verification": verification}
