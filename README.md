# OpsLedger

**Check what you are asked to pay against what you ordered and what arrived.**

**Status:** v0.16.0, in active development. On 300 real advertising invoices it had not been tuned on, it
found 73% of item lines, and 77% of the lines it read were right. Check its readings before you rely on
them. All measurements, including what did not work, are in [docs/RESULTS.md](docs/RESULTS.md).

![Review screen](docs/review.png)

![The same order in the dark theme](docs/dark.png)

## The problem

A supplier bills for 100 bolts. The delivery note says 80 arrived. Unless someone lays the order, the delivery
and the invoice side by side, the difference gets paid. OpsLedger does that side-by-side check and shows the
source line behind every finding. It never pays anything, writes to accounting software or sends messages.

## Run it

```sh
git clone https://github.com/4ak1f/opsledger.git && cd opsledger
pip install -e .
python -m opsledger      # open http://127.0.0.1:8000 and press "Load sample orders"
```

Needs Python 3.11 or newer. Scans and photos need [Tesseract](https://github.com/tesseract-ocr/tesseract).

## What it does

- **Reads** PDF, scan, photo or text in English, German, French and Hindi (Hindi untested on real documents).
- **Finds** 17 kinds of problem: short delivery, price changes, items never ordered, duplicates, extra
  charges, sums and tax that do not add up, and more.
- **Shows the evidence** boxed on the original page.
- **Learns** from your corrections, per supplier, with every rule listed and removable.
- **Records** decisions and a sealed change log, with optional sign-in and approval limits.
- **Takes files in** by upload, watched folder or unread mail.

```mermaid
flowchart LR
  I[Upload, folder or mail] --> Q[Queue] --> E[Read rows with page and position]
  E --> C[Corrections and learned rules] --> M[Fixed matching rules in Decimal]
  M --> R[Person reviews] --> O[CSV export or draft note]
```

## Results on real data

| Test | Result |
|---|---|
| 300 real TV advertising invoices, held out: imported | 182 (0 before the rework) |
| Order number right / gross total right | 260 of 288 / 260 of 294 |
| Item line amounts found / read lines right | 73% / 77% |
| 200 template-generated invoice images (FATURA2, not real bills): total right | 171 of 172 |
| Supplier names from California purchase orders | 1,478 spellings joined into 705 groups |
| Local AI model on 12 hard documents | no gain, so off by default |
| 1,136 real PDFs from pdf.js and 626 real scanned receipts | no crashes or hangs |
| 148 sample German e-invoices (rules tuned on them): total right | 87 of 90 imported |

## Documentation

| Document | For |
|---|---|
| [User guide](docs/GUIDE.md) | Installing, using, what each finding means, problems |
| [Architecture](docs/ARCHITECTURE.md) | How it works, with diagrams, data model and security |
| [Code walkthrough](docs/WALKTHROUGH.md) | Where things are and the reasons behind them |
| [Results](docs/RESULTS.md) | Every measurement, data source and failure |
| [Robustness](docs/ROBUSTNESS.md) | Bad, unusual and large input, with datasets and what still fails |
| [Plan](docs/PLAN.md) and [changelog](CHANGELOG.md) | What was done when |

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

## Design choices

- Money uses `Decimal`. No model decides a figure or a match.
- A reading is accepted only when the arithmetic supports it; otherwise it is reported or refused.
- Original files are never changed. Decisions and corrections are added, not overwritten.

## Limitations

- Roughly one line in four read from unfamiliar layouts is wrong, and about a third of the test documents
  are refused.
- German was tuned on published sample e-invoices and French on very few files; Hindi has not been tried on
  a real document; Dutch is not supported.
- OCR has had little testing on photographs, and none on handwriting.
- No currency conversion.
- It listens on your own machine only; sign-in is not hardened for a network.
- The approval limit covers approving and removing documents. A clerk can still correct lines or link item
  codes, which changes the findings; those changes are logged, not blocked.

## Develop

`pip install -e ".[dev]"`, then `ruff check .`, `mypy`, `pytest`. The screen's source is in `web/`
(`npm ci && npm run build`; built files are committed, so running needs only Python).
MIT licence.
