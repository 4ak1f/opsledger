# Code walkthrough and interview questions

## Where things are

| File in `src/opsledger/` | Job | Read it for |
|---|---|---|
| `reader.py` | Turn a file into rows with page and position | PDF words, OCR, row grouping |
| `table.py` | Read tables by column position | Header names in several languages |
| `lines.py` | Read lines that have no table header | Arithmetic as proof |
| `extract.py` | Turn rows into a typed document | Order of attempts, refusal |
| `records.py` | The typed records | Frozen dataclasses, `Decimal` |
| `match.py` | All findings | Three-way matching |
| `checks.py` | Tax, currency, GST check digit, pack size | Small pure functions |
| `corrections.py` | What a person says a line is | Layering without editing the file |
| `store.py` | Database, queue, learned rules, log | One table set for two databases |
| `app.py` | HTTP endpoints and permissions | Middleware |
| `intake.py`, `auth.py`, `dispute.py`, `assist.py` | Folder and mail, passwords, note drafting, optional model | |

Read them in this order: `records.py`, `match.py`, `extract.py`, `store.py`, `app.py`. The screen is in
`web/src/`: `App.tsx` holds the layout, `OrderView.tsx` one order, `Comparison.tsx` the bars.

## One finding, end to end

The sample invoice bills 100 bolts and the delivery note shows 80.

1. `reader.read_rows` gives each line a page and line number.
2. `extract.from_rows` finds the heading, `INV-9001`, `PO-1001` and the items.
3. `store.add` saves the original file under `PO-1001`.
4. `match.match` groups items by code: ordered 100, received 80, billed 100.
5. It creates `SHORT_DELIVERY` worth 20 x 2.50 = 50.00, with three source lines.
6. `app.review` attaches any decision, and the screen draws the hatched part of the bar.

## Questions you may be asked

**Why not use a language model to read the invoices?**
Money must be reproducible and explainable. Rules give the same answer each time and point to a source
line. I did try two small local models as a helper for hard documents; on 12 of them they added nothing, so
it stays off.

**How accurate is it?**
On 300 real advertising invoices it had not been tuned on: 182 imported, order number right on 260 of 288,
total right on 260 of 294, 73% of item lines found, 77% of read lines right. The test files share layouts
with the development set, so new layouts will do worse.

**What did you do about overfitting?**
Rules were changed only while looking at 110 development documents; the 300 were scored after freezing. The
German and French results are not independent, and the README says so.

**Why `Decimal`?**
Binary floating point cannot hold 0.1 exactly, and small errors would create false mismatches.

**Why recompute findings instead of storing them?**
A rule fix or a correction then applies to old documents. The cost is recalculating on every load, which is
fine for hundreds of documents and would need caching for far more.

**How do two workers avoid reading the same file?**
Each claims a job with `UPDATE ... WHERE status='queued'` and only the one whose update changed a row
proceeds.

**Is the audit log tamper-proof?**
No, tamper-evident. Each entry hashes the previous one, so edits in the middle show. Removing the newest
entries or rewriting the whole chain would not show without a copy of the latest hash kept elsewhere.

**What would you do next for production?**
HTTPS and hardened sign-in, pagination and cached matching, labelled tests on a company's own documents,
currency conversion, backups, and a Docker image.

**What went wrong while building it?**
The first version imported none of the 300 real invoices. It also read a row-number column as the quantity on
a German invoice, and later the screen jumped to another order after the last approval. Each has a fix, and
the first two have tests.

**Did you use AI tools?**
Yes, Claude was used heavily to write the code. Be ready to explain any file above in your own words.
