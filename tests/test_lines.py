from decimal import Decimal

from opsledger.extract import extract, from_rows, order_number
from opsledger.match import match
from opsledger.reader import Row, Word


def read(text: str):
    return extract("x.txt", text.encode())


def test_a_line_without_a_known_header_counts_when_the_arithmetic_holds():
    doc = read("INVOICE\nInvoice 7001\nOrder # 5501\nMorning news 06/01/20 2 $50.00 $100.00\n"
               "Gross Total $100.00 Total Spots 2\n")
    assert (doc.po_number, doc.total) == ("5501", Decimal("100.00"))
    assert [(i.quantity, i.unit_price) for i in doc.items] == [(2, Decimal("50.00"))]


def test_line_amounts_are_accepted_when_they_add_up_to_the_stated_total():
    doc = read("INVOICE\nInvoice 7002\nContract 8800\n1 Evening news :30 NM $40.00\n"
               "2 Late show :30 NM $60.00\nWeek: 06/01/20 1 $60.00\nTotals 2 $100.00 ($15.00) $85.00\n")
    assert doc.total == Decimal("100.00")
    assert [i.amount for i in doc.items] == [Decimal("40.00"), Decimal("60.00")]


def test_an_unexplained_extra_is_not_turned_into_goods():
    def page(*rows: list[tuple[str, float]]) -> list[Row]:
        out = []
        for line, cells in enumerate(rows, start=1):
            words = tuple(Word(t, x, x + 5 * len(t)) for t, x in cells)
            out.append(Row(1, line, " ".join(w.text for w in words), words))
        return out

    rows = page(
        [("INVOICE", 0)],
        [("Invoice", 0), ("No:", 50), ("7003", 80)],
        [("Levy", 0), ("20.00", 340)],
        [("Description", 0), ("Qty", 200), ("Price", 260), ("Amount", 340)],
        [("Widgets", 0), ("2", 200), ("50.00", 260), ("100.00", 340)],
        [("Total", 0), ("120.00", 340)],
    )
    doc = from_rows("x.pdf", rows)
    assert [i.amount for i in doc.items] == [Decimal("100.00")]


def test_a_contract_is_what_was_agreed():
    doc = read("CONTRACT\nContract 44110\nBilling calendar: invoice monthly\nNews 2 $5.00 $10.00\n")
    assert (doc.kind, doc.number, doc.po_number) == ("po", "44110", "44110")


def test_missing_lines_are_reported_not_hidden():
    doc = read("INVOICE\nInvoice 7004\nContract 9\n1 News 2 $50.00 $100.00\nGross Total $175.00\n")
    assert "TOTAL_MISMATCH" in [i.code for i in match([doc])]


def test_order_number_printed_under_its_label():
    def row(line: int, *words: tuple[str, float]) -> Row:
        made = tuple(Word(t, x, x + 5 * len(t)) for t, x in words)
        return Row(1, line, " ".join(w.text for w in made), made)

    rows = [
        row(1, ("Contract", 400), ("/", 442), ("Revision", 450), ("Alt", 500), ("Order", 520), ("#", 548)),
        row(2, ("Street", 100), ("668864", 405), ("/", 450), ("09767608", 505)),
    ]
    assert order_number(rows) == "668864"
