"""Pure contract tests; no DB, API, or external model."""
from datetime import date,datetime,timezone,time
import pytest
from app.harness.schedule_contract import period_range,exact_time,EventRef,resolve_event
NOW=datetime(2026,11,29,15,5,tzinfo=timezone.utc) # Mon Nov 30 in Seoul

def test_kst_relative_and_week():
    assert period_range('TODAY',now=NOW).start==date(2026,11,30)
    assert period_range('TOMORROW',now=NOW).start==date(2026,12,1)
    assert period_range('THIS_WEEK',now=NOW).end==date(2026,12,6)
    assert period_range('NEXT_WEEK',now=NOW).start==date(2026,12,7)

def test_afternoon():
    assert period_range('TODAY',now=NOW,daypart='AFTERNOON').time_from==time(12)
    assert period_range('TODAY',now=NOW,daypart='MORNING').time_to==time(12)

def test_noon_midnight():
    assert exact_time(12,0,'AM')==time(0)
    assert exact_time(12,30,'PM')==time(12,30)
    assert exact_time(3,5,'PM')==time(15,5)

@pytest.mark.parametrize('a,b',[(date(2026,12,2),date(2026,12,1)),(date(2026,1,1),date(2028,1,1))])
def test_invalid_dates(a,b):
    with pytest.raises(ValueError,match='DATE_RANGE_INVALID'):period_range('EXPLICIT',now=NOW,start=a,end=b)

def test_follows_prior_order_not_new_order():
    a,b=EventRef('A','1'),EventRef('B','2')
    assert resolve_event([a,b],[b,a],ordinal=1)==a

@pytest.mark.parametrize('current,code',[([EventRef('B','2')],'EVENT_NOT_VISIBLE'),([EventRef('A','2')],'EVENT_CHANGED_REQUERY_REQUIRED')])
def test_no_stale_or_revoked(current,code):
    with pytest.raises(ValueError,match=code):resolve_event([EventRef('A','1')],current,ordinal=1)

def test_no_fabricated_id():
    with pytest.raises(ValueError,match='SELECTION_OUT_OF_RANGE'):resolve_event([EventRef('A','1')],[EventRef('A','1')],event_id='B')
