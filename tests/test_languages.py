from decimal import Decimal

import pytest

from opsledger.extract import extract, from_rows
from opsledger.reader import Row, Word

# Small made-up invoices, one per language.
SAMPLES = {
    "German": "Rechnung\nRechnungsnr. 7001\nBestellnummer: PO-1\nA-100 Schraube 10 2,50\n"
              "Gesamtbetrag 25,00\n",
    "French": "Facture\nFacture n° 7002\nBon de commande n° PO-1\nA-100 Boulon 10 2,50\n"
              "Total TTC : 25,00 €\n",
    "Hindi": "कर चालान\nबीजक संख्या: 7003\nक्रय आदेश संख्या: PO-1\nA-100 बोल्ट 10 2.50\nकुल राशि: ₹25.00\n",
}


@pytest.mark.parametrize("language", SAMPLES)
def test_an_invoice_in_another_language(language):
    doc = extract("x.txt", SAMPLES[language].encode())
    assert (doc.kind, doc.po_number, doc.total) == ("invoice", "PO-1", Decimal("25.00"))
    assert [(i.quantity, i.unit_price) for i in doc.items] == [(10, Decimal("2.50"))]


def test_a_row_number_is_not_read_as_the_quantity():
    def row(line: int, *cells: tuple[str, float]) -> Row:
        words = tuple(Word(t, x, x + 5 * len(t)) for t, x in cells)
        return Row(1, line, " ".join(w.text for w in words), words)

    rows = [
        row(1, ("Rechnung", 0)),
        row(2, ("Rechnungsnr.", 0), ("9", 90)),
        row(3, ("Pos.", 80), ("Menge", 116), ("Beschreibung", 150), ("VK-Preis", 474), ("Betrag", 530)),
        row(4, ("7", 85), ("1", 130), ("Hosting", 150), ("3,89", 480), ("3,89", 545)),
    ]
    assert [(i.quantity, i.amount) for i in from_rows("x.pdf", rows).items] == [(1, Decimal("3.89"))]
