# Architecture

OpsLedger is one Python program with a React screen built into it. It runs on your own machine, keeps
everything in one database, and calls no outside service.

## The parts

```mermaid
flowchart TB
  subgraph In[Ways in]
    UP[Upload in browser]
    FD[Watched folder]
    ML[Unread mail]
  end
  subgraph App[OpsLedger process]
    API[FastAPI endpoints]
    Q[Job queue worker]
    RD[Reader: PDF, OCR, text]
    EX[Extractor: rows to typed records]
    MT[Matcher: fixed rules in Decimal]
  end
  DB[(SQLite or PostgreSQL)]
  UI[React screen]
  UP --> API --> Q
  FD --> Q
  ML --> Q
  Q --> RD --> EX --> DB
  DB --> MT --> API --> UI
  UI -- decisions, corrections, links --> API --> DB
```

The important choice: **the database keeps the original files and what people decided, not the findings.**
Findings are recomputed from the files each time, so a better rule or a new correction takes effect on
documents already uploaded.

## What happens to an upload

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant D as Database
  participant W as Worker
  B->>A: POST /api/jobs (file, up to 5 MB)
  A->>D: add job, status "queued"
  A-->>B: 202 with job id
  W->>D: claim the job with one conditional update
  W->>W: read rows, extract records
  alt readable
    W->>D: store the file under its order number, job "done"
  else refused
    W->>D: job "failed" with the reason
  end
  loop every 400 ms
    B->>A: GET /api/jobs/{id}
  end
  B->>A: GET /api/orders
  A->>D: load files, corrections, rules, decisions
  A-->>B: comparison and findings
```

A job claimed by a worker that died is offered again after ten minutes. Because the claim is a single
`UPDATE ... WHERE status = 'queued'`, several workers can share one database without a message broker.

## Reading a document

```mermaid
flowchart TD
  F[File] --> T{Type}
  T -- PDF with text --> P[pdfplumber words with positions]
  T -- scan or photo --> O[Tesseract words with positions]
  T -- text --> L[lines]
  P --> R[Rows with page and line number]
  O --> R
  L --> R
  R --> H[Heading, number, order number, total, supplier]
  H --> C[Read items by table columns or line pattern]
  C --> S{Do the lines add up to the stated total?}
  S -- yes --> OK[Accept]
  S -- no --> A[Try other readings, keep one only if it adds up]
  A -- found --> OK
  A -- none --> W[Keep the first reading and report what was not understood]
  W --> E{Any items with prices?}
  E -- no --> X[Refuse the document with a reason]
  E -- yes --> OK2[Accept with warnings]
```

Arithmetic is the judge: a different reading replaces the first one only when it reconciles exactly. A
delivery note needs no prices.

## Matching

Documents are grouped by purchase order number, and also by supplier when two suppliers use the same
number. Item codes are then compared across the three kinds.

```mermaid
flowchart LR
  PO[Ordered] --> C((Per item code))
  DN[Received] --> C
  INV[Billed] --> C
  C --> Q[Quantity: billed against ordered and received]
  C --> PR[Price: billed against agreed, 0.01 tolerance]
  C --> NO[Billed but never ordered, with a similar-wording suggestion]
  INV --> D[Totals, tax, charges, currency, pack size, duplicates]
  INV --> H[Across orders: repeated invoice numbers, prices up more than 5%]
```

"Money in question" counts each item once, using its largest finding, so overlapping reasons are not added
twice.

## A finding's life

```mermaid
stateDiagram-v2
  [*] --> Open
  Open --> Approved: approve
  Open --> Queried: query
  Open --> Rejected: reject
  Approved --> Open: the figures change
  Queried --> Open: the figures change
  Rejected --> Open: the figures change
  Approved --> Rejected: change
  Rejected --> Approved: change
```

A decision stores the message the person saw. If the figures later change, the decision no longer applies
and the finding opens again. Earlier decisions stay in the history.

## Data

```mermaid
erDiagram
  FILES ||--o{ CORRECTIONS : "has"
  FILES }o--|| ORDER : "grouped by number and supplier"
  ORDER ||--o{ DECISIONS : "reviewed by"
  ORDER ||--o{ LINKS : "same goods"
  USERS ||--o{ SESSIONS : "signs in"
  LEARNED }o--o{ FILES : "rules applied per supplier"
  FILES {
    int id
    string po
    string name
    bytes data
    string supplier
  }
  DECISIONS {
    string po
    string issue
    string decision
    string seen
  }
  CORRECTIONS {
    int file_id
    int page
    int line
    string action
  }
  AUDIT {
    int number
    string who
    string action
    string hash
  }
```

`ORDER` is not a table; it is worked out from the files.

## The sealed log

```mermaid
flowchart LR
  E1["entry 1<br/>hash(entry)"] --> E2["entry 2<br/>hash(previous + entry)"] --> E3["entry 3<br/>hash(previous + entry)"]
```

Editing or removing an entry in the middle breaks the chain, and `/api/audit` reports the first bad number.
It does **not** detect removal of the newest entries, or a rewrite of the whole chain by someone with
database access.

## Security

| Risk | What is done |
|---|---|
| Another website in the same browser acting on your ledger | Cross-origin writes are refused |
| DNS rebinding to read your data | Only `127.0.0.1` and `localhost` are answered |
| Hostile uploads | 5 MB and 20 page limits; only PNG and JPEG decoders for images; failures are reported, not crashes |
| Spreadsheet formula injection from document text | Risky cells are prefixed in the CSV export |
| Passwords | scrypt with a random salt; 5 wrong tries lock a name for 5 minutes; 8 hour sessions |

It is built for one machine. It has no HTTPS and should not be exposed to a network.
