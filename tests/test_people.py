import secrets
import time
from email.message import EmailMessage

from fastapi.testclient import TestClient
from sqlalchemy import text

from opsledger import intake
from opsledger.app import create_app
from opsledger.store import Store

PASSWORD = secrets.token_urlsafe(12)  # made up for each test run


def signed_in(database, name: str) -> TestClient:
    api = TestClient(create_app(database))
    assert api.post("/api/login", json={"name": name, "password": PASSWORD}).status_code == 200
    return api


def test_signing_in_is_needed_once_a_user_exists(database):
    api = TestClient(create_app(database))
    assert api.get("/api/orders").status_code == 200
    Store(database).add_user("asha", "clerk", PASSWORD)
    assert api.get("/api/orders").status_code == 401
    assert api.post("/api/login", json={"name": "asha", "password": "wrong-guess"}).status_code == 401
    assert signed_in(database, "asha").get("/api/orders").status_code == 200


def test_repeated_wrong_passwords_are_slowed(database):
    Store(database).add_user("asha", "clerk", PASSWORD)
    api = TestClient(create_app(database))
    codes = [api.post("/api/login", json={"name": "asha", "password": "no"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_a_clerk_cannot_approve_above_the_limit_and_a_manager_can(database):
    store = Store(database)
    TestClient(create_app(database)).post("/api/demo")
    store.add_user("asha", "clerk", PASSWORD)
    store.add_user("meera", "manager", PASSWORD)
    body = {"issue": "EXTRA_CHARGE:INV-9002-freight", "decision": "approve"}
    clerk = TestClient(create_app(database, approval_limit=10))
    clerk.post("/api/login", json={"name": "asha", "password": PASSWORD})
    assert clerk.post("/api/orders/PO-1002/decisions", json=body).status_code == 403
    file_id = clerk.get("/api/orders").json()[0]["documents"][0]["id"]
    assert clerk.delete(f"/api/files/{file_id}").status_code == 403
    manager = signed_in(database, "meera")
    assert manager.post("/api/orders/PO-1002/decisions", json=body).status_code == 200
    assert manager.delete(f"/api/files/{file_id}").status_code == 200


def test_the_log_shows_if_someone_edits_it(database):
    store = Store(database)
    for word in ("one", "two", "three"):
        store.record("asha", "did", word)
    assert store.audit()[1] == 0
    with store.engine.begin() as db:
        db.execute(text("UPDATE audit SET detail = 'changed' WHERE number = 2"))
    assert store.audit()[1] == 2


def test_a_dispute_note_holds_only_what_was_rejected(database):
    api = TestClient(create_app(database))
    api.post("/api/demo")
    assert api.get("/api/orders/PO-1001/dispute").text == ""
    body = {"issue": "SHORT_DELIVERY:BLT-010", "decision": "reject", "note": "Only 80 arrived"}
    api.post("/api/orders/PO-1001/decisions", json=body)
    note = api.get("/api/orders/PO-1001/dispute").text
    assert "Only 80 arrived" in note and "Billed 100, received 80" in note and "WSH-010" not in note


def test_files_dropped_in_a_folder_are_read_once(database, tmp_path):
    store, folder = Store(database), tmp_path / "in"
    folder.mkdir()
    (folder / "po.txt").write_bytes(b"PURCHASE ORDER\nPO Number: PO-8\nA-100 Bolt 1 2.00\n")
    (folder / "notes.docx").write_bytes(b"ignored")
    assert intake.from_folder(store, folder) == 0  # still fresh, may be half written
    assert intake.from_folder(store, folder, now=time.time() + 60) == 1
    assert intake.from_folder(store, folder, now=time.time() + 60) == 0
    assert store.work_one() and [o.po for o in store.orders()] == ["PO-8"]


def test_mail_attachments_are_queued_with_safe_names(database):
    message = EmailMessage()
    message["From"] = "billing@example.com"
    message.set_content("Invoice attached")
    data = b"PURCHASE ORDER\nPO Number: PO-6\nA-100 Bolt 1 2.00\n"
    message.add_attachment(data, maintype="text", subtype="plain", filename="../../po.txt")

    class Box:
        def search(self, *_):
            return "OK", [b"1"]

        def fetch(self, *_):
            return "OK", [(b"1", message.as_bytes())]

    store = Store(database)
    assert intake.from_mailbox(store, Box()) == 1
    assert store.job(1)["name"] == "po.txt"
