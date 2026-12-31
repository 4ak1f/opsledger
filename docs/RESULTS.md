# Measured results

## Real invoice PDFs, 31 Dec 2026, version 0.3.0

Source: the 11 PDFs with expected values in `tests/compare` of
[invoice2data](https://github.com/invoice-x/invoice2data) (MIT). The files are not copied here.

| Measure | Result |
|---|---|
| Invoice number matches the expected value | 4 of 11 |
| Total matches the expected value | 7 of the 10 that have one in the expected data |
| Imported with line items | 3 of 11 |

**This is not an independent test:** the reader was adjusted while looking at these files.

Why the others fail:
- Dutch, German and French layouts: headings and column names are not recognised.
- Amazon Web Services: charges are listed without a header row.
- A hotel payment receipt is not an invoice and has no invoice number.

In the three imported files, the four Azure Interior items and two Sammy Maystone items were read with
correct quantities and prices (checked by eye). Leftover note lines are reported as unread.

## How to repeat

Clone invoice2data, then run `python scripts/benchmark.py path/to/invoice2data/tests/compare`.

## Generated document sets, 31 Dec 2026, version 0.3.0

`python scripts/synthetic.py` builds 500 sets (purchase order, delivery note, invoice) as PDFs in three
column namings, 400 of them with one planted error (short delivery, price change, item not ordered,
over-billing) and 100 clean.

Result: all 500 reported exactly as planted, with no false alarms and no misses.

**Read this carefully:** these are clean digital PDFs written by the same project that reads them, with
matching item codes and fixed positions. It shows the matching logic is consistent. It says little about
real supplier documents; the table above is the better guide.
