# Changelog

## 0.17.0

Hardened against bad and unusual input; see [docs/ROBUSTNESS.md](docs/ROBUSTNESS.md).

- PDFs are read in a separate process with a time limit, so a damaged file cannot crash or freeze the program.
- Reads CSV, TIFF, WEBP, BMP, Windows text encodings, sideways and upside-down scans and tagged phone photos.
- Refuses credit notes, quotations and statements; counts a re-uploaded order once.
- Much better on German e-invoices.

## 0.16.0

Interface rebuilt.

- Each item now flows from order to delivery to invoice as one ribbon, so a shortfall or an extra charge breaks the shape.
- Findings are a ledger with one open at a time, in place of a stack of cards. Clicking an item opens its finding.
- A, Q and R approve, query or reject; N and P move between findings.
- A pointer that wraps the control under it and says what a click will do. It is off on touch screens and with reduced motion.
- Motion for order changes, the selected order, stamps, amounts and the source highlight.
- A new colour grade that runs warm while orders have open findings and cool once they are settled, with new typefaces.
- The first screen is three sheets you can drag, with matching lines lit across them.
- Removed the card stack component taken from React Bits.

## 0.15.0

- Documentation: user guide, architecture with diagrams, code walkthrough, readiness check.
- Image uploads are decoded only as PNG or JPEG; CSV export also neutralises leading tabs and returns.

## 0.14.0

- Ledger-book theme: bottle-green side panel, banded green-bar rows, serif headings.
- Light and dark switch, remembered. "/" searches; J and K move between orders.
- Review progress per order, with a button to the next order that has open findings.
- Supplier money bars and price-change sparklines. A drop target appears while dragging files.
- Fixed: reviewing the last finding no longer jumps the screen to another order.

## 0.13.0

- Redesigned screens. Ordered, received and billed quantities show as three bars per item, in the colours of the
  carbonless copies; anything billed without backing is hatched.
- The money in question is split by order; orders can be searched and filtered to those with open findings.
- A first-run screen, a side panel, icons, and layouts for phones and dark mode.
- Design checklists from unslop and ui-ux-pro-max; the sheet stack is a React Bits component.

## 0.12.0

- Optional, off by default: a model on your own machine may point at item rows; the rules read the figures
  and the total must agree. Measured on 12 hard documents it helped on none (docs/RESULTS.md).

## 0.11.0

- Reads German, French and Hindi headings, numbers, totals and column names; OCR languages are selectable.
- A row-number column is no longer read as the quantity, and footer text with numbers is no longer an item.

## 0.10.0

- Optional sign-in with clerk and manager roles; clerks approve only up to a limit.
- A log of changes where each entry is sealed with the one before, so edits and gaps show.
- Intake from a watched folder (`--inbox`) or unread mail (`--fetch-mail`).
- Drafts a note to the supplier from the findings you rejected or queried. It sends nothing.

## 0.9.0

- Learns per supplier from your corrections: confirmed item codes, kinds of line that are not items, and
  the letterhead of a supplier you named. Every rule is listed and can be forgotten.
- New checks: tax against its stated rate, equal CGST and SGST, GSTIN check digit, currency against the
  order, quantities that differ by a pack size.
- Tracks unit prices per supplier across orders and flags rises above 5%.

## 0.8.0

- Click a finding's evidence to see it boxed on the original page (PDF and images) or marked in the text.
- Correct a misread line or dismiss it; matching reruns, the file is never changed, every correction is
  kept and can be undone.
- Sub-rows are no longer reported as unread when the lines already add up to the stated total.

## 0.7.0

- Supplier records: orders are kept apart when two suppliers use the same PO number, an invoice number
  repeated on another order is flagged, and a Suppliers view totals findings and money in question.
- Files are read by a background queue; `opsledger --worker` runs more readers.
- PostgreSQL is supported besides SQLite (`--db postgresql://...`), tested on both.
- A database from 0.6 or earlier is upgraded when opened.

## 0.6.0

- Reads item tables that have no familiar header, accepting a reading only when quantity x price or the
  document's own total proves it, and flagging a total mismatch otherwise.
- Contracts and order confirmations are read as the agreed order; "Contract #" and "Order #" link documents,
  including numbers printed under their label.
- Gross totals and column-total rows are understood; fake-bold PDFs no longer read as doubled letters.
- Accuracy lab on 410 real invoices (`scripts/adbuy.py`, results in docs/RESULTS.md).

## 0.5.0 (2026-12-31)

- New React and TypeScript review screen with drag and drop, comparison table and dark mode.
- Suggests linking items that suppliers word differently; a person confirms.
- Money in question, possible duplicate invoices, decision history, file download and removal.
- A review reopens if new documents change the numbers.
- Local server refuses requests from other websites.

## 0.4.0 (2026-12-31)

- OCR benchmark on FATURA2 images; totals in the middle of a row and "Invoice ID" are read.
- Tesseract is found automatically in its default Windows folder.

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
