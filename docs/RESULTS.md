# Measured results

## Robustness, 1 Jan 2027, version 0.17.0

Runs on real public files and on inputs built to break things are in [ROBUSTNESS.md](ROBUSTNESS.md).

## Readiness check, 1 Jan 2027, version 0.15.0

| Check | Result |
|---|---|
| Automated tests, SQLite and PostgreSQL | 90 passed |
| Line coverage | 92% |
| Lint and strict type check | clean |
| Browser run: load, link, correct, decide, draft, search, theme, sign in and out | passed |
| Accuracy scripts re-run (VRDU 300, FATURA2 200, invoice2data 11, 500 generated) | same figures as below |
| 12 broken or hostile uploads | each refused with a reason, no crash |
| Cross-origin write, foreign host name | both refused |
| Secrets in git history | none found by pattern search |
| Python dependencies (`pip-audit`) | 1 advisory, see below |
| Web dependencies (`npm audit`) | none reported |

**Open advisory:** CVE-2026-137940 in Pillow 13.0.0, a crash in its `ImageMath` module, with no fixed
release at the time of checking. OpsLedger does not use `ImageMath`.

**Verdict:** ready to show and to try on your own documents with a person checking the readings. Not ready as
the only control before paying: see the accuracy figures and limitations. Not yet done: Docker image,
public demo, a test on a live mailbox, any real Hindi document.

## Real TV advertising invoices, 31 Dec 2026, version 0.6.0

Data: VRDU Ad-buy Forms ([google-research-datasets/vrdu](https://github.com/google-research-datasets/vrdu),
CC BY-SA 4.0), real invoices and order confirmations that US TV stations filed with the FCC, with item
line amounts, order numbers and gross totals labelled by people. The files are not copied here.

The rules were changed while looking at the 110 development documents only. The 300 test documents were
scored after the rules were frozen. Version 0.5.0 was measured on the same 300 with the same script.

| 300 test documents | 0.5.0 | 0.6.0 |
|---|---|---|
| Imported | 0 | 182 |
| Order number right (wrong) | 0 of 288 (64) | 260 of 288 (11) |
| Gross total right (wrong) | 32 of 294 (40) | 260 of 294 (4) |
| Item line amounts found | 0 of 3,234 | 2,348 of 3,234 (73%) |
| Read line amounts that were right | none read | 2,348 of 3,051 (77%) |

Development set (110): 70 imported, 964 of 1,241 line amounts found, 964 of 1,155 right.

**Limits.** This is the dataset's mixed-template split, so test and development documents share station
layouts; unfamiliar layouts will do worse. Only line amounts are labelled and scored, not descriptions,
and a line counts as found when its amount matches. 118 test documents are still refused (no items 49, no
recognised heading 43, no document number 26). Some "wrong" lines are airing records that the dataset does
not label. Roughly one read line in four is wrong, so these readings need a person to check them.

To repeat: clone the dataset and run `python scripts/adbuy.py vrdu/ad-buy-form test`.

## Local AI model, 31 Dec 2026, version 0.12.0: no measured benefit

The idea: where the rules cannot reconcile a document with its total, a model on your own machine picks
which rows are items; the rules still read the figures, and the pick is used only if it adds up.

Sample: 12 of the 63 VRDU test documents whose total the rules could not reconcile (seed 1), CPU only.

| Model | Picks accepted | Lines found | Time per document |
|---|---|---|---|
| Rules alone | - | 55 of 159 | - |
| Qwen2.5 1.5B (4-bit) | 0 | 55 of 159 | about 6 s |
| Qwen2.5 3B (4-bit) | 0 | 55 of 159 | about 10 s |

On development documents the 1.5B model tended to list every line it was shown. The total check rejected
those answers, so nothing got worse, but nothing got better either. The feature stays **off** unless
`OPSLEDGER_MODEL_URL` is set. A larger or vision model might do better; that has not been tried.

To repeat: `python scripts/assist_eval.py vrdu/ad-buy-form model.gguf 12`.

## German and French invoices, 31 Dec 2026, version 0.11.0

The real non-English PDFs available are few: from invoice2data's test files, one German and two French.
The rules were changed while looking at them, so this is not an independent test.

| Real file | Before | After |
|---|---|---|
| German hosting invoice | refused | number, total and all 7 lines right; lines add up to the total |
| French announcement invoice | refused | number, total and all 3 lines right |
| French phone bill | refused | number and total right, lines not read |

Across all 11 invoice2data files: number right 4 to 7, imported with lines 3 to 5.

**Hindi has not been tested on any real document**, only on a small invoice written for the test suite.
Dutch is not supported. Scans in other languages need that Tesseract language installed and
`OPSLEDGER_OCR_LANGUAGES`, for example `eng+hin`.

## Price changes on real purchase orders, 31 Dec 2026

Same California file. A "repeat" is one supplier code and item name appearing on two or more orders.

| Repeats | 25,789 |
|---|---|
| Latest unit price more than 5% above the first | 9,785 (38%) |
| Latest unit price more than 5% below the first | 8,043 (31%) |

Falls are nearly as common as rises, which mostly shows that item names such as "Toner" cover different
products. So OpsLedger follows prices by item code or full description, and its price flag is only a
prompt to look. It has not been measured how often such a flag is justified.

To repeat: `python scripts/price_history.py path/to/the.csv`.

## Supplier names on real purchase orders, 31 Dec 2026, version 0.7.0

Data: California's [Purchase Order Data 2012-2015](https://data.ca.gov/dataset/purchase-order-data)
(public, no restriction on use). The file is not copied here.

OpsLedger treats spellings as one supplier when they differ only in case, punctuation or words such as
"Inc" and "LLC". Across 24,728 written supplier names this gave 23,955 suppliers: 705 groups joined 1,478
spellings. In a random sample of 30 of the groups that differ by more than case and punctuation, each
looked like one business (judged by eye, not verified). It does not catch abbreviations or misspellings.
The data has one spelling per supplier code, so missed joins could not be counted.

To repeat: `python scripts/suppliers.py path/to/the.csv`.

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

## Invoice images (OCR), 31 Dec 2026

Data: test split of [FATURA2](https://huggingface.co/datasets/mathieu1256/FATURA2-invoices) (CC BY 4.0;
Limam, Dhiaf and Kessentini, arXiv 2311.11856). Run: `python scripts/fatura.py test.parquet 3 200`.
The 200 images in this sample were not inspected while changing the code.

| 200 held-out images | Before fix | After fix |
|---|---|---|
| Total correct | 131 of 172 | 171 of 172 |
| Total wrong (not just missing) | 1 | 1 |
| Invoice number correct | 92 of 171 | 144 of 171 |
| Invoice number wrong | 3 | 4 |

Limits: FATURA images are generated from 50 templates, and the images used for fixing share those
templates, so unfamiliar real layouts will do worse. Line items are not labelled and were not measured.
