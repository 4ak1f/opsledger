from decimal import Decimal

from fastapi.testclient import TestClient

from opsledger.app import create_app
from opsledger.checks import currency, gstin_is_valid
from opsledger.extract import extract
from opsledger.match import match


def doc(*lines: str):
    return extract("d.txt", "\n".join(lines).encode())


def codes(*documents) -> list[str]:
    return [i.code for i in match(list(documents))]


def test_gst_number_check_digit():
    assert gstin_is_valid("27AAPFU0939F1ZV")
    assert not gstin_is_valid("27AAPFU0939F1ZW")
    bill = doc("INVOICE", "Invoice Number: I-1", "GSTIN: 27AAPFU0939F1ZW", "A-1 Bolt 1 2.00")
    assert "BAD_TAX_NUMBER" in codes(bill)


def test_tax_must_follow_from_its_rate():
    good = doc("INVOICE", "Invoice Number: I-2", "A-100 Bolt 10 10.00", "CGST 9% 9.00", "SGST 9% 9.00",
               "Total 118.00")
    bad = doc("INVOICE", "Invoice Number: I-3", "A-100 Bolt 10 10.00", "VAT 20% 25.00", "Total 125.00")
    assert "TAX_MISMATCH" not in codes(good)
    issue = next(i for i in match([bad]) if i.code == "TAX_MISMATCH")
    assert issue.amount == Decimal("5.00")


def test_currency_and_pack_size():
    assert currency(["Total ₹ 500"]) == "INR" and currency(["$5 or €4"]) == ""
    order = doc("PURCHASE ORDER", "PO Number: P-1", "Prices in USD", "A-100 Pens box of 12 5 4.00")
    bill = doc("INVOICE", "Invoice Number: I-4", "PO Reference: P-1", "Prices in EUR",
               "A-100 Pens box of 12 60 4.00")
    assert {"CURRENCY_MISMATCH", "UNIT_CHECK"} <= set(codes(order, bill))


def order_and_bill(api: TestClient, po: str, price: str, supplier: str = "Acme", code: str = "A-100"):
    for name, lines in (
        ("po", ["PURCHASE ORDER", f"PO Number: {po}", "A-100 Hex bolt 10 2.00"]),
        ("inv", ["INVOICE", f"Invoice Number: I-{po}", f"PO Reference: {po}", f"{code} Bolt hex 10 {price}"]),
    ):
        data = "\n".join([lines[0], f"Supplier: {supplier}", *lines[1:]]).encode()
        assert api.post("/api/files", files={"file": (f"{po}-{name}", data)}).status_code == 200


def by_po(api: TestClient) -> dict:
    return {o["po"]: o for o in api.get("/api/orders").json()}


def test_a_price_that_creeps_up_across_orders_is_flagged(database):
    api = TestClient(create_app(database))
    order_and_bill(api, "P-1", "2.00")
    order_and_bill(api, "P-2", "2.30")
    assert "PRICE_CREEP" in [i["code"] for i in by_po(api)["P-2"]["issues"]]
    assert [p["price"] for p in api.get("/api/prices").json()] == ["2.00", "2.30"]


def test_a_confirmed_item_code_is_remembered_for_the_supplier(database):
    api = TestClient(create_app(database))
    order_and_bill(api, "P-1", "2.00", code="ACME-9")
    key = by_po(api)["P-1"]["key"]
    link = {"billed_sku": "ACME-9", "po_sku": "A-100"}
    assert api.post(f"/api/orders/{key}/links", json=link).status_code == 200
    order_and_bill(api, "P-2", "2.00", code="ACME-9")
    assert "NOT_ORDERED" not in [i["code"] for i in by_po(api)["P-2"]["issues"]]
    rule = api.get("/api/learned").json()[0]
    api.delete("/api/learned", params={k: rule[k] for k in ("supplier", "kind", "key")})
    assert "NOT_ORDERED" in [i["code"] for i in by_po(api)["P-2"]["issues"]]


def test_a_dismissed_kind_of_line_and_a_named_letterhead_are_remembered(database):
    api = TestClient(create_app(database))

    def bill(number: str, week: str) -> None:
        data = (f"INVOICE\nNorthfield Fasteners Works\nInvoice Number: {number}\nPO Reference: {number}\n"
                f"A-100 Bolt 1 2.00\nDispatch slot {week} of 52\n").encode()
        assert api.post("/api/files", files={"file": (number, data)}).status_code == 200

    bill("N-1", "14")
    first = by_po(api)["N-1"]["documents"][0]["id"]
    api.patch(f"/api/files/{first}", json={"supplier": "Northfield"})
    for line in (2, 6):
        body = {"page": 1, "line": line, "action": "ignore"}
        assert api.post(f"/api/files/{first}/corrections", json=body).status_code == 200
    bill("N-2", "15")
    second = by_po(api)["N-2"]
    assert second["supplier"] == "Northfield"
    assert "UNREAD_LINE" not in [i["code"] for i in second["issues"]]
