from decimal import Decimal

import pytest

from opsledger.assist import local_model
from opsledger.extract import from_rows
from opsledger.reader import ExtractError, Row

PAGE = [
    Row(1, n, text)
    for n, text in enumerate(
        ["INVOICE", "Invoice Number: I-1", "Morning slot $40.00", "Studio note $15.00",
         "Evening slot $60.00", "Grand Total $100.00"], start=1,
    )
]


def test_the_models_rows_are_used_only_when_they_add_up():
    items = from_rows("x.pdf", PAGE, lambda _: "1, 3").items
    assert [i.amount for i in items] == [Decimal("40.00"), Decimal("60.00")]
    with pytest.raises(ExtractError):
        from_rows("x.pdf", PAGE, lambda _: "1, 2")


def test_a_silent_model_changes_nothing():
    def down(_: str) -> str:
        raise OSError("refused")

    with pytest.raises(ExtractError):
        from_rows("x.pdf", PAGE, down)


def test_documents_are_not_sent_to_another_machine():
    with pytest.raises(ValueError):
        local_model("https://models.example.com", "any")
