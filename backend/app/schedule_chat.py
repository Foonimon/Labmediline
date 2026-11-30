"""채팅 → 팀 일정 자동 등록 (Owner 2026-11-29: “일정 잡아줘” 하면 대시보드에 바로 공유).

규칙 기반(유료 모델 없이): 날짜·시간·유형·담당자·거래처를 문장과 대화 맥락에서 뽑아 team_events 에 바로 저장.
날짜를 못 정하면 '날짜 미정'으로 저장(대시보드에서 끌어다 놓기). 잘못 잡히면 대시보드에서 수정·삭제.
"""
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import TeamMember, User

INTENT_RE = re.compile(
    r"(?:일정|스케[줄쥴]|약속|예약|방문|통화|연락|미팅|회의|점검|교체|설치|출장)\s*(?:을|를|좀|으로|로)?\s*(?:하나\s*)?"
    r"(?:잡아|잡을|잡자|등록|추가|넣어|만들어|올려|생성|예약해|예약\s*잡|걸어)"
    r"|(?:캘린더|대시보드|달력)\s*(?:에|에다)?\s*(?:넣어|등록|추가|올려|표시)"
    # '내 일정에 A, B, C 등록해줘' 처럼 대상이 사이에 오는 형태(Owner 실사이트 실패 사례 2026-11-30)
    r"|(?:일정|스케[줄쥴]|캘린더|대시보드|달력)\s*(?:에|에다|으로|로)\s+[^?？\n]{1,120}?(?:등록|추가|넣어|잡아|올려)(?:해|줘|주|하|$)")
WD = "월화수목금토일"


def detect(text: str) -> bool:
    return bool(INTENT_RE.search(text))


def _today() -> date:
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


def parse_date(text: str, today: date | None = None) -> date | None:
    t = today or _today()
    if "모레" in text:
        return t + timedelta(days=2)
    if "내일" in text:
        return t + timedelta(days=1)
    if "오늘" in text:
        return t
    m = re.search(r"(?:(\d{4})\s*[년./-]\s*)?(\d{1,2})\s*(?:월|/|\.|-)\s*(\d{1,2})\s*일?", text)
    if m:
        y = int(m.group(1)) if m.group(1) else t.year
        try:
            d = date(y, int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
        if not m.group(1) and d < t - timedelta(days=30):  # 연도 생략 + 한참 지난 날짜 → 내년
            d = date(y + 1, d.month, d.day)
        return d
    m = re.search(r"(이번\s*주|다음\s*주|담주|다다음\s*주)?\s*([월화수목금토일])요일", text)
    if m:
        wd = WD.index(m.group(2))
        base = t - timedelta(days=t.weekday())  # 이번 주 월요일
        add = {"다음": 7, "담": 7, "다다음": 14}.get(re.sub(r"\s|주", "", m.group(1) or "") or "", 0)
        d = base + timedelta(days=add + wd)
        if not m.group(1) and d < t:
            d += timedelta(days=7)
        return d
    m = re.search(r"(?<![\d/.월])(\d{1,2})\s*일(?!\s*(?:간|동안|정도))", text)
    if m:
        day = int(m.group(1))
        for k in (0, 1):
            y, mo = (t.year, t.month + k) if t.month + k <= 12 else (t.year + 1, 1)
            try:
                d = date(y, mo, day)
            except ValueError:
                continue
            if d >= t:
                return d
    return None


def parse_time(text: str) -> str:
    from .harness.schedule_contract import exact_time
    m = re.search(r"(오전|오후|아침|저녁|밤)?\s*(\d{1,2})\s*:\s*(\d{2})", text)
    if m:
        marker,h,mi=m.group(1),int(m.group(2)),int(m.group(3))
    else:
        m = re.search(r"(오전|오후|아침|저녁|밤)?\s*(\d{1,2})\s*시\s*(반|(\d{1,2})\s*분)?", text)
        if not m:return ""
        marker,h,mi=m.group(1),int(m.group(2)),30 if m.group(3)=="반" else int(m.group(4) or 0)
        if not marker and 1<=h<=6:h+=12  # existing shorthand, preserved
    try:
        t=exact_time(h,mi,"AM" if marker in ("오전","아침") else "PM" if marker else None)
        return t.strftime("%H:%M")
    except ValueError:return ""


def invalid_explicit_time(text):
    return bool(re.search(r"\d{1,2}\s*(?::\s*\d{2}|시)",text) and not parse_time(text))


def parse_kind(text: str) -> str:
    if re.search(r"연락|전화|통화|문자|메일", text) and not re.search(r"방문|교체|점검|설치|수리|출장", text):
        return "CONTACT"
    if re.search(r"방문|교체|점검|설치|수리|출장|회수|교육|납품", text):
        return "VISIT"
    return "ETC"


def assignees(db: Session, user: User, text: str) -> tuple[list[str], list[str]]:
    """문장의 팀원 이름 + '내가/제가' → 본인(계정 연결 또는 같은 이름). 반환: (member_id 목록, 메모)"""
    members = list(db.scalars(select(TeamMember).where(TeamMember.org_id == user.org_id, TeamMember.active.is_(True))))
    ids, notes = [], []
    for m in members:
        if m.name and m.name in text:
            ids.append(str(m.member_id))
    if re.search(r"내가|제가|나\s|본인|저\s|내\s*(?:일정|스케[줄쥴]|캘린더|달력)|나의\s*일정", text):
        me = next((m for m in members if m.user_id == user.user_id), None) or next((m for m in members if m.name == user.name), None)
        if me:
            ids.append(str(me.member_id))
        else:
            notes.append(f"'{user.name}' 계정이 팀원 명단과 연결되지 않아 담당자를 비워 두었습니다(관리자: 캘린더 팀원에 계정 연결)")
    return list(dict.fromkeys(ids)), notes
