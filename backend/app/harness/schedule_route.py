"""Read-only regional schedule review with optional verified route provider.

No coordinates inferred from region or current user location. Road duration is
used only when the provider supplies an explicit DRIVE result and evidence.
"""
from collections import defaultdict
from datetime import datetime,timedelta,time
import math
import httpx
from ..models import Customer,EventPlanning
from . import practical,schedule_optimize as opt
from .schedule_batch import interval,overlaps

def review(db,user,start,end,locations=None,provider=None,*,buffer_minutes=None):
    if end<start or (end-start).days>30:raise ValueError("DATE_RANGE_INVALID")
    if buffer_minutes is not None and (type(buffer_minutes) is not int or not 0<=buffer_minutes<=120):
        raise ValueError("INVALID_BUFFER")
    rows=practical.own_events(db,user,start,end)
    rows=[e for e in rows if e.status!="DONE"]
    visible={e.event_id for e in rows}
    all_owned=opt.all_owned_events(db,user,start,end)
    groups=defaultdict(list);by_customer=defaultdict(list)
    visits=[];non_visit=[]
    for e in rows:
        if e.kind!="VISIT":
            non_visit.append(str(e.event_id));continue
        if not e.customer_id:continue
        c=db.get(Customer,e.customer_id,populate_existing=True)
        if not c or not c.active or c.org_id!=user.org_id:continue
        item={"event_id":str(e.event_id),"customer_id":str(c.customer_id),"date":e.start_date.isoformat() if e.start_date else None}
        if c.region and c.region.strip():groups[c.region.strip()].append(item)
        by_customer[str(c.customer_id)].append(item)
        if e.start_date:visits.append(e)
    legs=[]
    visits.sort(key=lambda e:(e.start_date,e.start_time or "",str(e.event_id)))
    for a,b in zip(visits,visits[1:]):
        if a.start_date!=b.start_date:continue
        leg={"from_event_id":str(a.event_id),"to_event_id":str(b.event_id),
             "status":"UNAVAILABLE","reason":"ROUTE_PROVIDER_UNAVAILABLE","auto_applied":False}
        ma,mb=[db.get(EventPlanning,e.event_id,populate_existing=True) for e in (a,b)]
        if not ma or not mb or not a.start_time or not b.start_time:
            leg["reason"]="DURATION_OR_TIME_UNKNOWN"
        else:
            try:
                x=interval(a.start_date,a.start_time,ma.duration_minutes)
                y=interval(b.start_date,b.start_time,mb.duration_minutes)
                gap=(y[0]-x[1]).total_seconds()
                if gap<0:
                    leg.update(status="CONFLICT",reason="WORK_INTERVAL_OVERLAP",gap_seconds=gap)
                else:
                    # Conservative: other work or hidden occupancy between visits
                    # makes available travel time unverified, not a guessed gap.
                    intervening=False
                    for e in all_owned:
                        if e.event_id in (a.event_id,b.event_id) or not e.start_date<=a.start_date<=(e.end_date or e.start_date):continue
                        m=db.get(EventPlanning,e.event_id,populate_existing=True)
                        if e.event_id not in visible or not m or not e.start_time or (e.end_date and e.end_date!=e.start_date):
                            intervening=True;break
                        z=interval(e.start_date,e.start_time,m.duration_minutes)
                        if overlaps(z,(x[1],y[0])):
                            intervening=True;break
                    if intervening:leg["reason"]="INTERVENING_WORK_UNVERIFIED"
                    elif not locations or not provider:pass
                    elif a.customer_id==b.customer_id:leg["reason"]="SAME_CUSTOMER_GROUP_REVIEW"
                    else:
                        origin=locations.locate(str(a.customer_id));dest=locations.locate(str(b.customer_id))
                        if not origin or not dest or origin.customer_id!=str(a.customer_id) or dest.customer_id!=str(b.customer_id):
                            raise ValueError("LOCATION_MISSING")
                        origin.validate();dest.validate()
                        rs=provider.distances(origin,[dest],"DRIVE")
                        if len(rs)!=1:raise ValueError("ROUTE_INCOMPLETE")
                        r=rs[0]
                        if (r["customer_id"]!=dest.customer_id or r["kind"]!="DRIVE" or
                            not isinstance(r.get("seconds"),(int,float)) or isinstance(r["seconds"],bool)
                            or not math.isfinite(r["seconds"]) or r["seconds"]<0 or not r.get("source_refs") or type(r.get("is_mock")) is not bool):
                            raise ValueError("ROUTE_INVALID")
                        if buffer_minutes is None:
                            status,reason=("CONFLICT","TRAVEL_TIME_INSUFFICIENT") if r["seconds"]>gap else ("REVIEW_REQUIRED","BUFFER_UNCONFIRMED")
                        else:
                            status,reason=("CONFLICT","TRAVEL_TIME_INSUFFICIENT") if r["seconds"]+60*buffer_minutes>gap else ("REVIEW_REQUIRED","ROUTE_GAP_SUFFICIENT_REVIEW")
                        leg.update(status=status,reason=reason,gap_seconds=gap,drive_seconds=r["seconds"],
                                   source_refs=r["source_refs"],is_mock=r["is_mock"] or origin.is_mock or dest.is_mock,buffer_minutes=buffer_minutes)
            except (ValueError,TypeError,KeyError,httpx.HTTPError):
                leg["reason"]="ROUTE_OR_INTERVAL_UNVERIFIED"
        legs.append(leg)
    return {"status":"REVIEW_REQUIRED","source":"INTERNAL_REGION_AND_OPTIONAL_ROUTE_PROVIDER",
            "region_groups":[{"region":k,"events":v,"basis":"CUSTOMER_REGION_ONLY"} for k,v in sorted(groups.items()) if len(v)>1],
            "same_customer_groups":[{"customer_id":k,"events":v} for k,v in sorted(by_customer.items()) if len(v)>1],
            "non_visit_event_ids":non_visit,"legs":legs,"route_provider_enabled":bool(locations and provider),
            "auto_applied":False}
