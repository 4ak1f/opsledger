import sqlite3
import time

from fastapi.testclient import TestClient

from opsledger.app import create_app
from opsledger.store import Store, supplier_key


def document(kind: str, supplier: str, number: str, po: str, price: str = "2.00") -> bytes:
    head = {"po": "PURCHASE ORDER", "invoice": "INVOICE"}[kind]
    label = "PO Number" if kind == "po" else "Invoice Number"
    lines = [head, f"Supplier: {supplier}", f"{label}: {number}"]
    if kind != "po":
        lines.append(f"PO Reference: {po}")
    return "\n".join([*lines, f"BLT-010 Hex bolt 10 {price}", ""]).encode()


def send(api: TestClient, name: str, data: bytes) -> None:
    assert api.post("/api/files", files={"file": (name, data)}).status_code == 200


def test_one_supplier_written_two_ways():
    assert supplier_key("Acme Traders Pvt. Ltd.") == supplier_key("ACME  TRADERS")
    assert supplier_key("Acme Traders") != supplier_key("Apex Traders")


def test_two_suppliers_with_the_same_po_number_stay_apart(database):
    api = TestClient(create_app(database))
    send(api, "a-po", document("po", "Acme Ltd", "PO-7", "PO-7"))
    send(api, "b-po", document("po", "Zenith Supplies", "PO-7", "PO-7", "5.00"))
    send(api, "a-inv", document("invoice", "ACME", "INV-1", "PO-7"))
    orders = {o["key"]: o for o in api.get("/api/orders").json()}
    assert set(orders) == {"PO-7~acme", "PO-7~zenith-supplies"}
    codes = [i["code"] for i in orders["PO-7~acme"]["issues"]]
    assert "PRICE_MISMATCH" not in codes and len(orders["PO-7~acme"]["documents"]) == 2


def test_an_invoice_number_repeated_on_another_order_is_flagged(database):
    api = TestClient(create_app(database))
    for po in ("PO-1", "PO-2"):
        send(api, f"{po}-order", document("po", "Acme", po, po))
        send(api, f"{po}-bill", document("invoice", "Acme", "INV-9", po))
    orders = {o["key"]: o for o in api.get("/api/orders").json()}
    for key in ("PO-1", "PO-2"):
        assert "REPEATED_INVOICE" in [i["code"] for i in orders[key]["issues"]]
    assert orders["PO-2"]["at_risk"] == "20.00"
    supplier = api.get("/api/suppliers").json()[0]
    assert (supplier["orders"], supplier["findings"]["REPEATED_INVOICE"]) == (2, 2)


def test_a_person_can_name_the_supplier(database):
    api = TestClient(create_app(database))
    send(api, "po", b"PURCHASE ORDER\nPO Number: PO-3\nBLT-010 Hex bolt 10 2.00\n")
    file_id = api.get("/api/orders").json()[0]["documents"][0]["id"]
    assert api.patch(f"/api/files/{file_id}", json={"supplier": "Acme"}).status_code == 200
    assert api.get("/api/orders").json()[0]["supplier"] == "Acme"


def test_files_are_read_in_the_background(database):
    with TestClient(create_app(database)) as api:
        good = api.post("/api/jobs", files={"file": ("po", document("po", "A", "PO-4", "PO-4"))})
        bad = api.post("/api/jobs", files={"file": ("junk.txt", b"hello")})
        assert good.status_code == 202
        for response, expected in ((good, "done"), (bad, "failed")):
            for _ in range(100):
                job = api.get(f"/api/jobs/{response.json()['id']}").json()
                if job["status"] in ("done", "failed"):
                    break
                time.sleep(0.05)
            assert job["status"] == expected
        assert [o["po"] for o in api.get("/api/orders").json()] == ["PO-4"]


def test_two_workers_never_read_the_same_job(database):
    first, second = Store(database), Store(database)
    first.enqueue("po", document("po", "A", "PO-5", "PO-5"))
    assert [first.work_one(), second.work_one()] == [True, False]


def test_a_database_from_the_previous_version_still_opens(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as old:
        old.executescript(
            "CREATE TABLE files (id INTEGER PRIMARY KEY AUTOINCREMENT, po TEXT, name TEXT, data BLOB);"
            "CREATE TABLE decisions (po TEXT, issue TEXT, decision TEXT, note TEXT,"
            " at TEXT DEFAULT CURRENT_TIMESTAMP, seen TEXT DEFAULT '');"
            "CREATE TABLE links (po TEXT, billed_sku TEXT, po_sku TEXT, PRIMARY KEY (po, billed_sku));"
            "INSERT INTO decisions (po, issue, decision, note) VALUES ('PO-1', 'X', 'approve', 'old');"
        )
    store = Store(path)
    store.decide("PO-1", "X", "reject", "new", "seen")
    assert [entry["note"] for entry in store.history("PO-1")] == ["old", "new"]
