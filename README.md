# OpsLedger

**Status:** v0.12.0, in active development. On 300 real advertising invoices it had not been tuned on, it
found 73% of item lines, and 77% of the lines it read were right. Check its readings before you rely on
them. All measurements, including what did not work, are in [docs/RESULTS.md](docs/RESULTS.md).

OpsLedger checks what was billed against what was ordered and what arrived, and shows the source line
behind every finding. It never pays anything, writes to accounting software or sends messages.

![Review screen](docs/review.png)

## Run it

```sh
pip install -e .
python -m opsledger      # open http://127.0.0.1:8000 and press "Load sample orders"
```

Scans and photos need [Tesseract](https://github.com/tesseract-ocr/tesseract).

## What it does

- **Reads** PDF, scan, photo or text: purchase orders, contracts, delivery notes and invoices, in English,
  German, French and Hindi (Hindi is untested on real documents).
- **Matches** short delivery, price changes, items never ordered, over-billing, duplicates, extra charges,
  totals and tax that do not add up, currency and pack-size differences, price creep across orders.
- **Shows the evidence:** click a finding to see the line boxed on the original page.
- **Learns from corrections:** fix a line or confirm an item code and it is applied to that supplier's next
  documents. Every rule is listed and can be forgotten.
- **Keeps records:** suppliers, decisions, a sealed change log, optional sign-in with approval limits.
- **Takes files in** by upload, watched folder or unread mail, and drafts a note to the supplier.

```mermaid
flowchart LR
  I[Upload, folder or mail] --> Q[Queue] --> E[Read rows with page and position]
  E --> C[Corrections and learned rules] --> M[Fixed matching rules in Decimal]
  M --> R[Person reviews] --> O[CSV export or draft note]
```

## Options

```sh
pip install -e ".[postgres]"
python -m opsledger --db postgresql://user:password@localhost/opsledger   # instead of the SQLite file
python -m opsledger --worker --db postgresql://...                        # an extra reader
python -m opsledger --add-user meera --role manager       # asks for a password; sign-in is then required
python -m opsledger --inbox path/to/folder                # read whatever is dropped there
python -m opsledger --fetch-mail                          # queue attachments of unread mail
```

| Variable | Use |
|---|---|
| `OPSLEDGER_DATABASE_URL` | Database address, instead of `--db` |
| `OPSLEDGER_OCR_LANGUAGES` | Tesseract languages for scans, for example `eng+hin` |
| `OPSLEDGER_MODEL_URL`, `OPSLEDGER_MODEL` | Optional model on this machine (off by default; no measured benefit yet) |

## Design

- Money uses `Decimal`. No model decides a figure or a match.
- A reading is accepted only when the arithmetic supports it; otherwise it is reported or refused.
- Original files are never changed. Decisions and corrections are added, not overwritten.

## Limitations

- Roughly one line in four read from unfamiliar layouts is wrong, and about a third of the test documents
  are refused.
- German and French were checked on three real files only, Hindi on none, Dutch not supported.
- OCR has had little testing on photographs.
- No currency conversion.
- It listens on your own machine only; sign-in is not hardened for a network.
- The approval limit covers approving and removing documents. A clerk can still correct lines or link item
  codes, which changes the findings; those changes are logged, not blocked.

## Develop

`pip install -e ".[dev]"`, then `ruff check .`, `mypy`, `pytest`. The screen's source is in `web/`
(`npm ci && npm run build`; built files are committed, so running needs only Python).
MIT licence; the vendored counter component has its own notice in `web/src/vendor/`.
