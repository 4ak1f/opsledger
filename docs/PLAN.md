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

## Upgrades (31 Dec 2026)

| Upgrade | State |
|---|---|
| Supplier records | Done, 0.7 |
| Click to see the source line | Done, 0.8 |
| Correct what was misread | Done, 0.8 |
| Learn from corrections | Done, 0.9 (item codes, non-item lines, letterheads; not new column layouts) |
| Local AI reading | Built, 0.12; measured no benefit, off by default |
| Accuracy on real documents | Done, 0.6 (410 real invoices) |
| Tax, currency, units | Done, 0.9 (no currency conversion) |
| Price history | Done, 0.9 |
| Users, approvals, sealed log | Done, 0.10 |
| Queue and PostgreSQL | Done, 0.7 |
| Folder and mail intake | Done, 0.10 (mail tested with a stand-in, not a live mailbox) |
| Supplier view and dispute drafts | Done, 0.7 and 0.10 |
| Other languages | Partly, 0.11 (German and French on 3 real files; Hindi on none) |

Added since: redesigned screens (0.13, 0.14), documentation and readiness check (0.15).

Still open for 1.0: Docker and a public demo on a free host.
