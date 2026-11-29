"""Regional review and mock-only road travel validation."""
from datetime import timedelta
import httpx
from app.db import SessionLocal
from app.models import User
from app.harness import practical,schedule_route,distance
from tests.test_h01_s014 import scenario
from tests.test_practical_personal import users
from tests.test_a27_optimize import event,metadata

def test_region_and_route_mock(scenario):
    d,staff,_=scenario
    day=practical.today()+timedelta(days=1)
    a=event(staff,day,customer_id=d["ref"],kind="VISIT",start_time="13:00")
    b=event(staff,day,customer_id=d["other"],kind="VISIT",start_time="14:30")
    c=event(staff,day,kind="CONTACT",start_time="16:00")
    for e in (a,b,c):metadata(staff,e,movable=False,confirmed_appointment=True)
    result=staff.get(f"/api/schedule/route-review?start={day}&end={day}")
    assert result.status_code==200,result.text
    out=result.json()
    assert out["non_visit_event_ids"]==[c["event_id"]]
    assert len(out["region_groups"])==1 and out["region_groups"][0]["basis"]=="CUSTOMER_REGION_ONLY"
    assert out["legs"][0]["status"]=="UNAVAILABLE" and not out["route_provider_enabled"]
    class Locations:
        def locate(self,i):
            return distance.Location(i,0,1 if i==d["ref"] else 2,"synthetic:"+i,True)
    seen=[]
    def handler(r):
        seen.append(r.url.path)
        return httpx.Response(200,json=[{"originIndex":0,"destinationIndex":0,"condition":"ROUTE_EXISTS",
                                        "distanceMeters":12000,"duration":"2400s"}])
    provider=distance.RoutesMatrixProvider(httpx.MockTransport(handler))
    uid,_,_=users(d)
    with SessionLocal() as db:
        u=db.get(User,uid)
        o=schedule_route.review(db,u,day,day,Locations(),provider,buffer_minutes=0)
        leg=o["legs"][0]
        assert leg["status"]=="CONFLICT" and leg["reason"]=="TRAVEL_TIME_INSUFFICIENT"
        assert leg["gap_seconds"]==1800 and leg["drive_seconds"]==2400 and leg["is_mock"]
        assert len(seen)==1
        straight=schedule_route.review(db,u,day,day,Locations(),distance.StraightLineProvider())
        assert straight["legs"][0]["status"]=="UNAVAILABLE"
    assert not out["auto_applied"]

def test_overlapping_work_intervals(scenario):
    d,staff,_=scenario
    day=practical.today()+timedelta(days=1)
    a=event(staff,day,customer_id=d["ref"],kind="VISIT",start_time="13:00")
    b=event(staff,day,customer_id=d["other"],kind="VISIT",start_time="13:30")
    for e in (a,b):metadata(staff,e,movable=False,confirmed_appointment=True)
    out=staff.get(f"/api/schedule/route-review?start={day}&end={day}").json()
    assert out["legs"][0]["status"]=="CONFLICT" and out["legs"][0]["reason"]=="WORK_INTERVAL_OVERLAP"
