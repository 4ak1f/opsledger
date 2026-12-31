# OpsLedger

**Status:** v0.2.0. Tested on synthetic documents only.

Matches purchase orders, delivery notes and invoices, and shows the exact source line behind every exception.
It never pays anything, writes to accounting software or sends messages.

```bash
pip install -e ".[dev]"
opsledger            # open http://127.0.0.1:8000 and upload the files in examples/
```

The example set produces three exceptions: a short delivery, a price mismatch and an item never ordered.

![Review screen](docs/review.png)

```mermaid
flowchart LR
  U[PDF or text upload] --> E[Extract lines with page and line numbers]
  E --> M[Deterministic matching in Decimal]
  M --> R[Human review] --> X[CSV export]
```

## Design

- Money uses `Decimal`, never floats. No language model takes part in matching.
- A document that cannot be read completely enough is rejected, not guessed.
- Review decisions are appended, so earlier ones remain as history.

## Limitations

- Expects one simple layout: heading, numbers, then `SKU description quantity [unit price]` per line.
  A line in another format is reported as `UNREAD_LINE` for a person to check. See [the plan](docs/PLAN.md).
- Scanned documents are not supported yet (no OCR). No currencies, tax or units of measure.
- No login. It listens on your own computer only; do not expose it to a network.
