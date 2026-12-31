from fastapi.testclient import TestClient

from opsledger.app import create_app


def client(tmp_path) -> TestClient:
    api = TestClient(create_app(tmp_path / "t.db"))
    assert api.post("/api/demo").json() == {"loaded": 9}
    return api


def orders(api: TestClient) -> dict:
    return {o["po"]: o for o in api.get("/api/orders").json()}


def by_key(order: dict) -> dict:
    return {i["key"]: i for i in order["issues"]}


def test_demo_covers_problem_and_clean_orders(tmp_path):
    found = orders(client(tmp_path))
    assert found["PO-1003"]["issues"] == []
    assert found["PO-1001"]["at_risk"] == "75.00"  # 50.00 short + 15.00 price + 10.00 never ordered


def test_supplier_wording_is_suggested_then_linked_by_a_person(tmp_path):
    api = client(tmp_path)
    issue = by_key(orders(api)["PO-1002"])["NOT_ORDERED:HOSE25"]
    assert issue["suggestion"]["po_sku"] == "HSE-050"
    body = {"billed_sku": "HOSE25", "po_sku": "HSE-050"}
    linked = api.post("/api/orders/PO-1002/links", json=body).json()
    assert set(by_key(linked)) == {"EXTRA_CHARGE:INV-9002-freight"}
    undone = api.delete("/api/orders/PO-1002/links/HOSE25").json()
    assert "NOT_ORDERED:HOSE25" in by_key(undone)


def test_decision_reopens_when_the_numbers_change(tmp_path):
    api = client(tmp_path)
    body = {"issue": "SHORT_DELIVERY:BLT-010", "decision": "approve"}
    assert api.post("/api/orders/PO-1001/decisions", json=body).json()["open"] == 2
    again = b"INVOICE\nInvoice Number: INV-9100\nPO Reference: PO-1001\nBLT-010 Hex bolt M10 5 2.50\n"
    api.post("/api/files", files={"file": ("more.txt", again)})
    issue = by_key(orders(api)["PO-1001"])["SHORT_DELIVERY:BLT-010"]
    assert issue["stale"] and issue["review"] is None
    assert len(api.get("/api/orders/PO-1001/history").json()) == 1


def test_same_lines_under_a_new_number_are_flagged(tmp_path):
    api = client(tmp_path)
    copy = (b"INVOICE\nInvoice Number: INV-9003-A\nPO Reference: PO-1003\n"
            b"GLV-001 Safety gloves pair 200 1.40\n")
    api.post("/api/files", files={"file": ("copy.txt", copy)})
    assert "POSSIBLE_DUPLICATE:INV-9003-A" in by_key(orders(api)["PO-1003"])


def test_files_can_be_downloaded_and_removed(tmp_path):
    api = client(tmp_path)
    file_id = orders(api)["PO-1003"]["documents"][0]["id"]
    assert "attachment" in api.get(f"/api/files/{file_id}").headers["content-disposition"]
    assert api.delete(f"/api/files/{file_id}").status_code == 200
    assert api.delete(f"/api/files/{file_id}").status_code == 404


def test_other_websites_cannot_change_data(tmp_path):
    api = client(tmp_path)
    assert api.post("/api/demo", headers={"origin": "https://evil.example"}).status_code == 403
    assert api.get("/api/orders", headers={"host": "evil.example"}).status_code == 400
