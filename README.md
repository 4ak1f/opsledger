# OpsLedger

**Status:** v0.11.0. Early: on 300 real advertising invoices it had not been tuned on, it found 73% of item lines and got 77% of what it read right. See [measured results](docs/RESULTS.md) before relying on it.

Matches purchase orders, delivery notes and invoices, and shows the exact source line behind every exception.
It never pays anything, writes to accounting software or sends messages.

```bash
pip install -e ".[dev]"
python -m opsledger   # open http://127.0.0.1:8000 and upload the files in examples/
```

The example set produces three exceptions: a short delivery, a price mismatch and an item never ordered.
Or press **Load sample orders** for three orders, including a supplier using different item wording.

![Review screen](docs/review.png)

The interface source is in `web/` (React, TypeScript, Vite). `npm ci && npm run build` rebuilds it; the
built files are committed, so running the app needs only Python.

```mermaid
flowchart LR
  U[PDF or text upload] --> E[Extract lines with page and line numbers]
  E --> M[Deterministic matching in Decimal]
  M --> R[Human review] --> X[CSV export]
```

## Bigger setups

```sh
pip install -e ".[postgres]"
python -m opsledger --db postgresql://user:password@localhost/opsledger   # instead of the SQLite file
python -m opsledger --worker --db postgresql://user:password@localhost/opsledger   # an extra reader
```

The address can also come from `OPSLEDGER_DATABASE_URL`. 

```sh
python -m opsledger --add-user meera --role manager       # asks for a password; sign-in is then required
python -m opsledger --inbox path/to/folder                # read whatever is dropped there
python -m opsledger --fetch-mail                          # queue attachments of unread mail
```

The server listens on your own machine only. Sign-in has not been hardened for use over a network.

## Design

- Money uses `Decimal`, never floats. No language model takes part in matching.
- A document that cannot be read completely enough is rejected, not guessed.
- Review decisions are appended, so earlier ones remain as history.

## Limitations

- English only. Dutch, German and French invoices in our test set were not imported.
- Item tables need a header row naming the description and a quantity, price or amount column.
  Without one, only `SKU description quantity price` lines are read and the rest are reported.
- OCR has only been tested on a clean generated image, not on real scans or photographs.
- Items without a SKU are matched by identical description.
- No currency conversion or units of measure. No login: it listens on your own computer only.

Scanned files need [Tesseract](https://github.com/tesseract-ocr/tesseract) installed.
