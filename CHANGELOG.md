# Changelog

## 0.3.0 (2026-12-31)

- Item tables in PDFs are read by column position; SKU is optional.
- Scanned PDFs, PNG and JPEG are read with Tesseract.
- Tax, freight and discounts are read; freight and wrong line amounts are flagged.
- Pro forma invoices are refused. Orders without a PO reference are kept separately.

## 0.2.0 (2026-12-31)

- Unrecognised lines are reported instead of silently skipped.
- Stated totals are checked against the lines read.
- Quantities with thousands separators are read correctly.

## 0.1.0 (2026-12-31)

- First working version. Tested on synthetic examples only.
