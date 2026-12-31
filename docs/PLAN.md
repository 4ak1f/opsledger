# OpsLedger plan

Rule: free and open-source tools only. A stage is done when its tests pass and its result is written down.

## What research showed (31 Dec 2026)
- Common real problems: partial deliveries, missing receipts, price changes, extra charges such as freight,
  duplicate invoices and differing units.
- Several open-source three-way matchers already exist on GitHub, including one with line citations
  (cdtalley/invoice-intel). Matching alone is not a differentiator. Ours must be **measured**: real public data
  where it exists, and published failures.
- Public data: FATURA (CC BY 4.0, invoice images, header fields but no line-item text) and CORD (CC BY 4.0,
  receipts with line items). No labelled public purchase order or delivery note set was found, so matching
  must be tested on generated document sets with known injected errors.

## Stages
| Version | Work | Proof |
|---|---|---|
| 0.2 | Never skip a line silently; check invoice totals | Tests for each case |
| 0.3 | Layout-aware reading (pdfplumber) and OCR (Tesseract) | Same documents as text PDF and scan |
| 0.4 | Benchmark: generated sets, FATURA header fields, CORD line items, run in GitHub Actions | Results table with failures |
| 0.5 | Suggest matches when supplier wording differs (RapidFuzz); a person confirms | Precision and recall before and after |
| 0.6 | Freight and tax lines, multiple invoices and deliveries per order | Scenario tests |
| 0.7 | React and TypeScript review screen | Playwright test |
| 1.0 | Docker, public demo on a free host (terms checked at the time), documentation | Demo link and screenshots |

## Tools
Python, FastAPI, SQLite, pdfplumber, Tesseract, RapidFuzz, React, Vite, pytest, Playwright, Docker,
GitHub Actions. PyMuPDF is left out because its open-source licence is AGPL.
