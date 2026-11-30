"""C09 (A33 §15): 거래처·장비 검색형 선택 API — 서버 검색, 권한 범위, 개수 제한."""


def test_customer_partial_alias_and_limit(staff_a, staff_b):
    r = staff_a.get("/api/lookup/customers", params={"q": "다온"}).json()
    assert [x["canonical_name"] for x in r["items"]] == ["다온의원"]
    assert staff_a.get("/api/lookup/customers", params={"limit": 2}).json()["truncated"] is True
    names = {x["canonical_name"] for x in staff_b.get("/api/lookup/customers").json()["items"]}
    assert names == {"가람내과의원", "다온의원"}  # 권한 범위만
    assert staff_b.get("/api/lookup/customers", params={"q": "미르"}).json()["items"] == []


def test_device_search_model_serial_and_customer_priority(staff_a):
    cid = staff_a.get("/api/lookup/customers", params={"q": "다온"}).json()["items"][0]["customer_id"]
    r = staff_a.get("/api/lookup/devices", params={"q": "7180", "customer_id": cid}).json()
    assert r["items"] and r["items"][0]["in_selected_customer"] is True
    assert all("7180" in (x["model"] + x["serial_no"]) for x in r["items"])
    assert all(x["model"] != "LX-7810" for x in r["items"])  # 부분 문자열이 다른 모델 미포함
    serial = r["items"][0]["serial_no"]
    assert staff_a.get("/api/lookup/devices", params={"q": serial}).json()["items"][0]["serial_no"] == serial
    only = staff_a.get("/api/lookup/devices", params={"customer_id": cid}).json()["items"]
    assert only and all(x["customer_id"] == cid for x in only)


def test_device_scope_limited(staff_b):
    items = staff_b.get("/api/lookup/devices", params={"q": "LX", "limit": 50}).json()["items"]
    assert {x["customer_name"] for x in items} <= {"가람내과의원", "다온의원"}
