import io

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from opsledger.app import create_app


def pdf(*lines: str) -> bytes:
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(595, 842))
    for index, line in enumerate(lines):
        page.drawString(60, 780 - 24 * index, line)
    page.save()
    return out.getvalue()


def setup(database) -> TestClient:
    api = TestClient(create_app(database))
    order = pdf("PURCHASE ORDER", "PO Number: PO-9", "BLT-010 Hex bolt 100 2.50")
    bill = pdf("INVOICE", "Invoice Number: INV-1", "PO Reference: PO-9", "BLT-010 Hex bolt 900 2.50",
               "Carriage as agreed 5 pallets")
    for name, data in (("po.pdf", order), ("inv.pdf", bill)):
        assert api.post("/api/files", files={"file": (name, data)}).status_code == 200
    return api


def only(api: TestClient) -> dict:
    return api.get("/api/orders").json()[0]


def test_every_finding_points_at_a_place_on_the_page(database):
    api = setup(database)
    issue = next(i for i in only(api)["issues"] if i["code"] == "OVER_ORDER")
    source = issue["sources"][-1]
    lines = api.get(f"/api/files/{source['file_id']}/lines").json()["lines"]
    line = next(r for r in lines if (r["page"], r["line"]) == (source["page"], source["line"]))
    assert "900" in line["text"] and all(0 <= v <= 1 for v in line["box"])
    picture = api.get(f"/api/files/{source['file_id']}/pages/1.png")
    assert picture.content.startswith(b"\x89PNG")
    assert api.get(f"/api/files/{source['file_id']}/pages/2.png").status_code == 404


def test_a_correction_reruns_matching_and_can_be_undone(database):
    api = setup(database)
    source = next(i for i in only(api)["issues"] if i["code"] == "OVER_ORDER")["sources"][-1]
    where = {"page": source["page"], "line": source["line"]}
    url = f"/api/files/{source['file_id']}/corrections"
    fixed = where | {"action": "item", "sku": "BLT-010", "description": "Hex bolt",
                     "quantity": "90", "unit_price": "2.50"}
    assert api.post(url, json=fixed).status_code == 200
    assert "OVER_ORDER" not in [i["code"] for i in only(api)["issues"]]
    assert api.post(url, json=where | {"action": "undo"}).status_code == 200
    assert "OVER_ORDER" in [i["code"] for i in only(api)["issues"]]
    log = api.get(f"/api/files/{source['file_id']}/lines").json()["corrections"]
    assert [c["action"] for c in log] == ["item", "undo"]


def test_an_unread_line_can_be_dismissed_and_bad_values_are_refused(database):
    api = setup(database)
    unread = next(i for i in only(api)["issues"] if i["code"] == "UNREAD_LINE")
    source = unread["sources"][0]
    where = {"page": source["page"], "line": source["line"]}
    url = f"/api/files/{source['file_id']}/corrections"
    bad = where | {"action": "item", "description": "x", "quantity": "many"}
    assert api.post(url, json=bad).status_code == 422
    assert api.post(url, json={"page": 1, "line": 99, "action": "ignore"}).status_code == 422
    assert api.post(url, json=where | {"action": "ignore"}).status_code == 200
    assert "UNREAD_LINE" not in [i["code"] for i in only(api)["issues"]]
