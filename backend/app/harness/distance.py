"""Read-only distance interfaces; no address inference or LLM-generated coordinates.

Coordinates must be obtained independently of restricted grounding output.
Never rank an incomplete candidate set or silently substitute straight-line distance.
"""
import math
import re
from dataclasses import dataclass
from typing import Protocol
from datetime import datetime, timezone
import httpx

@dataclass(frozen=True)
class Location:
    customer_id: str
    latitude: float
    longitude: float
    source_ref: str
    is_mock: bool

    def validate(self):
        if (not self.customer_id or not self.source_ref or not isinstance(self.is_mock,bool)
                or isinstance(self.latitude,bool) or isinstance(self.longitude,bool)
                or not math.isfinite(self.latitude) or not math.isfinite(self.longitude)
                or not -90<=self.latitude<=90 or not -180<=self.longitude<=180):
            raise ValueError("INVALID_LOCATION")
        if self.source_ref.startswith(("gemini_grounding:","google_maps_grounding:")):
            raise ValueError("RESTRICTED_GROUNDING_SOURCE")

class LocationProvider(Protocol):
    def locate(self,customer_id:str)->Location|None: ...

class DistanceProvider(Protocol):
    def distances(self,origin:Location,destinations:list[Location],kind:str)->list[dict]: ...

def straight_line(origin, dest):
    origin.validate();dest.validate()
    lat1,lat2=math.radians(origin.latitude),math.radians(dest.latitude)
    dlat=lat2-lat1;dlon=math.radians(dest.longitude-origin.longitude)
    a=math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 6371008.8*2*math.asin(math.sqrt(min(1,max(0,a))))

class StraightLineProvider:
    def distances(self,origin,destinations,kind):
        if kind!="STRAIGHT_LINE":raise ValueError("DISTANCE_KIND_UNAVAILABLE")
        return [{"customer_id":d.customer_id,"kind":kind,"meters":straight_line(origin,d),
                 "seconds":None,"source_refs":[origin.source_ref,d.source_ref],
                 "method":"HAVERSINE","is_mock":origin.is_mock or d.is_mock} for d in destinations]

class RoutesMatrixProvider:
    """Google Routes REST contract, mock-only until separate billing approval."""
    URL="https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
    def __init__(self,transport=None):
        self.transport=transport
    def distances(self,origin,destinations,kind):
        if not isinstance(self.transport,httpx.MockTransport):
            raise ValueError("ROUTES_DISABLED_PAID_GATE")
        if kind not in ("DRIVE","TRANSIT"):raise ValueError("DISTANCE_KIND_UNAVAILABLE")
        if not destinations or len(destinations)>100:raise ValueError("ROUTES_BATCH_LIMIT")
        for l in [origin,*destinations]:
            l.validate()
            if not l.is_mock:raise ValueError("SYNTHETIC_LOCATION_REQUIRED")
        def waypoint(l):
            return {"waypoint":{"location":{"latLng":{"latitude":l.latitude,"longitude":l.longitude}}}}
        body={"origins":[waypoint(origin)],"destinations":[waypoint(d) for d in destinations],"travelMode":kind}
        with httpx.Client(transport=self.transport,trust_env=False,follow_redirects=False,timeout=10) as c:
            r=c.post(self.URL,json=body,headers={"X-Goog-Api-Key":"synthetic-routes-key",
                "X-Goog-FieldMask":"originIndex,destinationIndex,status,condition,distanceMeters,duration"})
            r.raise_for_status()
            result=r.json()
        if not isinstance(result,list):raise ValueError("ROUTES_INVALID_RESPONSE")
        rows={};stamp=datetime.now(timezone.utc).isoformat()
        for x in result:
            idx=x.get("destinationIndex")
            if (x.get("originIndex")!=0 or type(idx) is not int or not 0<=idx<len(destinations)
                    or idx in rows):raise ValueError("ROUTES_INDEX_INVALID")
            distance=x.get("distanceMeters");duration=x.get("duration")
            if (x.get("condition")!="ROUTE_EXISTS" or (x.get("status") or {}).get("code",0)!=0
                    or type(distance) is not int or distance<0 or not isinstance(duration,str)
                    or not re.fullmatch(r"\d+(?:\.\d+)?s",duration)):
                raise ValueError("ROUTES_INCOMPLETE")
            d=destinations[idx]
            rows[idx]={"customer_id":d.customer_id,"kind":kind,"meters":distance,
                       "seconds":float(duration[:-1]),"source_refs":[origin.source_ref,d.source_ref,self.URL],
                       "method":"ROUTES_MATRIX","retrieved_at":stamp,"is_mock":True}
        if set(rows)!=set(range(len(destinations))):raise ValueError("ROUTES_INCOMPLETE")
        return list(rows.values())

def rank_candidates(*,origin_id,candidates,total_count,allowed_ids,locations,provider,kind,limit=5):
    """Input rows must be the entire exact-model SQL candidate result, not an arbitrary top 5."""
    if type(total_count) is not int or total_count!=len(candidates) or not 1<=limit<=200:
        return {"status":"INCOMPLETE","reason":"CANDIDATE_SET_INCOMPLETE","records":[]}
    ids=[r["customer_id"] for r in candidates]
    if origin_id not in allowed_ids or origin_id in ids or len(set(ids))!=len(ids) or not set(ids)<=set(allowed_ids):
        return {"status":"DENIED","reason":"CANDIDATE_SCOPE_INVALID","records":[]}
    if not ids:return {"status":"NO_MATCH","records":[],"total_count":0}
    try:
        origin=locations.locate(origin_id);dest=[locations.locate(i) for i in ids]
        if not origin or any(d is None for d in dest):raise ValueError("LOCATION_MISSING")
        if origin.customer_id!=origin_id or any(d.customer_id!=i for d,i in zip(dest,ids)):
            raise ValueError("LOCATION_ID_MISMATCH")
        for l in [origin,*dest]:l.validate()
        rows=provider.distances(origin,dest,kind)
        if len(rows)!=len(ids) or {r["customer_id"] for r in rows}!=set(ids):raise ValueError("DISTANCE_SET_INCOMPLETE")
        if any(r["kind"]!=kind or not math.isfinite(r["meters"]) or r["meters"]<0 or not r.get("source_refs") for r in rows):
            raise ValueError("DISTANCE_INVALID")
    except (ValueError,TypeError,KeyError,httpx.HTTPError) as e:
        return {"status":"UNAVAILABLE","reason":str(e) if isinstance(e,ValueError) else "DISTANCE_FAILED","records":[]}
    ranked=sorted(rows,key=lambda r:(r["meters"],r["customer_id"]))
    by={r["customer_id"]:r for r in candidates}
    return {"status":"OK","kind":kind,"total_count":len(ranked),
            "records":[{"candidate":by[r["customer_id"]],"distance":r} for r in ranked[:limit]],
            "is_mock":any(r["is_mock"] for r in ranked)}
