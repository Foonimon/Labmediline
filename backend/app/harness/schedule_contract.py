"""Candidate structured schedule request contract (not yet wired into runtime).

An LLM or explicit DEMO/user input selects a period and an event. Server-side
validation resolves the selection from the exact previous response and rejects
stale/inaccessible events. No event mutation or model access in this module.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, time
from typing import Literal
from zoneinfo import ZoneInfo

KST=ZoneInfo('Asia/Seoul')
Period=Literal['TODAY','TOMORROW','THIS_WEEK','NEXT_WEEK','EXPLICIT']

@dataclass(frozen=True)
class ScheduleRange:
    start: date
    end: date
    time_from: time|None=None
    time_to: time|None=None


def period_range(period:Period, *, now:datetime, start:date|None=None, end:date|None=None,
                 daypart:Literal['ALL','MORNING','AFTERNOON']='ALL')->ScheduleRange:
    if now.tzinfo is None or now.utcoffset() is None:raise ValueError('TIMEZONE_REQUIRED')
    today=now.astimezone(KST).date()
    if period=='TODAY':a=b=today
    elif period=='TOMORROW':a=b=today+timedelta(days=1)
    elif period in ('THIS_WEEK','NEXT_WEEK'):
        a=today-timedelta(days=today.weekday())+timedelta(days=7 if period=='NEXT_WEEK' else 0)
        b=a+timedelta(days=6)
    elif period=='EXPLICIT' and start is not None and end is not None:
        a,b=start,end
        if b<a or (b-a).days>366:raise ValueError('DATE_RANGE_INVALID')
    else:raise ValueError('PERIOD_INVALID')
    if daypart=='ALL':lo=hi=None
    elif daypart=='MORNING':lo,hi=time(0,0),time(12,0)
    elif daypart=='AFTERNOON':lo,hi=time(12,0),None
    else:raise ValueError('DAYPART_INVALID')
    return ScheduleRange(a,b,lo,hi)


def exact_time(hour:int,minute:int=0,meridiem:Literal['AM','PM']|None=None)->time:
    if type(hour) is not int or type(minute) is not int or not 0<=minute<60:raise ValueError('TIME_INVALID')
    if meridiem is not None:
        if meridiem not in ('AM','PM') or not 1<=hour<=12:raise ValueError('TIME_INVALID')
        hour=hour%12+(12 if meridiem=='PM' else 0)
    if not 0<=hour<=23:raise ValueError('TIME_INVALID')
    return time(hour,minute)


@dataclass(frozen=True)
class EventRef:
    event_id:str
    fingerprint:str  # server-generated hash of the current editable event fields


def resolve_event(previous:list[EventRef], current:list[EventRef], *, ordinal:int|None=None,
                  event_id:str|None=None)->EventRef:
    """Selection can use only the server's previous ordered list, never an invented ID."""
    if (ordinal is None)==(event_id is None):raise ValueError('EXACTLY_ONE_SELECTOR_REQUIRED')
    if len({r.event_id for r in previous})!=len(previous) or len({r.event_id for r in current})!=len(current):
        raise ValueError('AMBIGUOUS_EVENT_SET')
    if ordinal is not None:
        if type(ordinal) is not int or not 1<=ordinal<=len(previous):raise ValueError('SELECTION_OUT_OF_RANGE')
        selected=previous[ordinal-1]
    else:
        match=[r for r in previous if r.event_id==event_id]
        if len(match)!=1:raise ValueError('SELECTION_OUT_OF_RANGE')
        selected=match[0]
    fresh=next((r for r in current if r.event_id==selected.event_id),None)
    if fresh is None:raise ValueError('EVENT_NOT_VISIBLE')
    if fresh!=selected:raise ValueError('EVENT_CHANGED_REQUERY_REQUIRED')
    return fresh
