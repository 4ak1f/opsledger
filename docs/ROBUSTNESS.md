# Robustness

What happens when OpsLedger is given things it was not written for. Run on 1 Jan 2027, version 0.17.0,
Linux, Tesseract 5.3.4.

## Real public files

| Set | Size | Before 0.17.0 | 0.17.0 |
|---|---|---|---|
| [Mozilla pdf.js](https://github.com/mozilla/pdf.js) test PDFs, many from bug reports (Apache-2.0, commit b6729ec) | 1,136 | 1 killed the process, 2 never finished | 0 crashes, 0 hangs (1 read, 1,135 refused with a reason) |
| Real scanned receipts, [ICDAR 2019 SROIE](https://github.com/zzzDavid/ICDAR-2019-SROIE) (MIT, commit 27be427) | 626 | not run | 0 crashes, 0 hangs (117 read, 509 refused) |
| Published e-invoice samples with answers inside, [ZUGFeRD/corpus](https://github.com/ZUGFeRD/corpus) (Apache-2.0, commit 031269e) | 148 | 16 imported; number right 9; total right 4 | 90 imported; number right 87; total right 87 |
| Real US TV advertising invoices, held-out set, [VRDU](https://github.com/google-research-datasets/vrdu) (CC BY-SA 4.0, commit 04a4df7) | 300 | 182 imported; 2,348 of 3,051 read lines right | 182 imported; 2,359 of 3,064 right |
| [invoice2data](https://github.com/invoice-x/invoice2data) sample invoices (MIT, commit f1c517e) | 11 | number 7, total 7 of 10, imported 5 | unchanged |

**Read these with care.**

- The ZUGFeRD files are the format's published examples, not bills from real sales, and the reading rules
  were changed while looking at them. The gain shows what was fixed, not how an unseen German invoice will do.
- The three "wrong" numbers and totals left on that set include files whose attached XML does not match what
  is printed on the page.
- The receipts are not invoices. They are here to show that a few hundred real scans cause no failure.
- VRDU figures were not tuned on; they check that the changes broke nothing.

### Pages fed in the wrong way round

Every sixteenth SROIE receipt (40 scans) was turned 0, 90, 180 and 270 degrees: 160 of 160 came out the
right way up. An earlier attempt using Tesseract's orientation check alone wrongly turned 33 of the 626
upright receipts, which is why OpsLedger now reads a small copy all four ways and compares.

## Constructed cases

89 inputs built to break things: empty, truncated and password-protected files, memory bombs, odd
encodings, huge figures, misuse of the API, forty uploads at once. They are **not real data**; they exist to
hit one weakness each. Before 0.17.0, 64 behaved as they should; now all 89 do. The full table is in
[ROBUSTNESS-CASES.md](ROBUSTNESS-CASES.md).

## Fixed because of these runs

- A very long, thin picture exhausted memory. Two real PDFs hung the reader and one crashed it; PDFs are now
  read in a separate process with a time limit (`OPSLEDGER_READ_SECONDS`, 180 by default).
- Windows text encodings, CSV, TIFF, WEBP, BMP, phone photos with an orientation tag, transparent images and
  rotated scans were refused. They are read.
- A price written with its currency made the line vanish. A 13-digit barcode could be read as money.
- Credit notes, quotations and statements were counted as bills. They are refused, with the reason.
- The same purchase order uploaded twice doubled the ordered quantity and hid over-billing.
- One file uploaded many times at the same moment could be saved more than once (caught by CI).
- Very large ids and figures gave server errors.
- German invoices: number, total and line wording; a delivery note number taken as the invoice number.

## What still does not work

- Most of the 626 receipts are refused: mainly no document number or no recognised heading.
- Word and Excel files are not read. Save them as PDF or CSV.
- Credit notes are not matched against the bill they change.
- Handwriting, and Hindi on real documents, have not been tested.
- A scan takes about 2 seconds longer than before, to find which way up it is.
- A damaged PDF can hold one request for up to the time limit.
- No reader can be right on every layout. When it cannot reconcile a document, check it by hand.

## How to repeat

```sh
git clone https://github.com/mozilla/pdf.js && python scripts/corpus.py pdf.js/test/pdfs
git clone https://github.com/zzzDavid/ICDAR-2019-SROIE && python scripts/corpus.py ICDAR-2019-SROIE/data/img
git clone https://github.com/ZUGFeRD/corpus && python scripts/zugferd.py corpus
git clone https://github.com/google-research-datasets/vrdu && python scripts/adbuy.py vrdu/ad-buy-form test
python scripts/stress.py
```

`corpus.py` runs on Linux and macOS.
