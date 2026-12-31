import { useState } from "react";
import { call, type Issue, type Line, type Order, type Source, type Verdict } from "./api";
import { SourceViewer } from "./SourceViewer";

type Run = (action: () => Promise<unknown>) => Promise<void>;

const TITLES: Record<string, string> = {
  SHORT_DELIVERY: "Billed more than arrived",
  PRICE_MISMATCH: "Price differs from the order",
  NOT_ORDERED: "Billed but not ordered",
  OVER_ORDER: "Billed more than ordered",
  EXTRA_CHARGE: "Extra charge",
  DUPLICATE_INVOICE: "Invoice uploaded twice",
  POSSIBLE_DUPLICATE: "Possible duplicate invoice",
  TOTAL_MISMATCH: "Total does not add up",
  LINE_TOTAL: "Line amount does not add up",
  UNREAD_LINE: "Line could not be read",
  MISSING_DOCUMENT: "Document missing",
  PRICE_CREEP: "Price has crept up",
  TAX_MISMATCH: "Tax does not follow from its rate",
  BAD_TAX_NUMBER: "Tax number looks wrong",
  CURRENCY_MISMATCH: "Different currency from the order",
  UNIT_CHECK: "Check the units",
  REPEATED_INVOICE: "Same invoice on another order",
};
const KINDS = { po: "Purchase order", delivery: "Delivery note", invoice: "Invoice" };
const STAMPS: Record<Verdict, string> = { approve: "Approved", reject: "Rejected", query: "Queried" };

const trim = (n: string) => String(Number(n));

export function OrderView({ order, run }: { order: Order; run: Run }) {
  const [open, setOpen] = useState<Source | null>(null);
  const base = `/api/orders/${encodeURIComponent(order.key)}`;
  return (
    <article>
      <h2 className="mono">{order.po}</h2>
      <SupplierName order={order} run={run} />
      <Comparison lines={order.lines} issues={order.issues} />
      {Object.entries(order.links).map(([billed, ordered]) => (
        <p className="linked" key={billed}>
          <span className="mono">{billed}</span> is treated as <span className="mono">{ordered}</span>.{" "}
          <button className="quiet" onClick={() => void run(() => call(`${base}/links/${encodeURIComponent(billed)}`, "DELETE"))}>
            Undo
          </button>
        </p>
      ))}

      <h3>Findings</h3>
      {!order.issues.length && <p className="clear">Everything on this order matches.</p>}
      {order.issues.map((issue) => <Finding key={issue.key} issue={issue} base={base} run={run} show={setOpen} />)}
      {open && <SourceViewer key={`${open.file_id}:${open.page}:${open.line}`} source={open} run={run} close={() => setOpen(null)} />}

      <Dispute base={base} issues={order.issues} />

      <h3>Documents</h3>
      <ul className="documents">
        {order.documents.map((d) => (
          <li key={d.id}>
            <span>{KINDS[d.kind]} <span className="mono">{d.number}</span></span>
            <a href={`/api/files/${d.id}`} download>{d.name}</a>
            <button
              className="quiet"
              onClick={() => { if (confirm(`Remove ${d.name}?`)) void run(() => call(`/api/files/${d.id}`, "DELETE")); }}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
    </article>
  );
}

function SupplierName({ order, run }: { order: Order; run: Run }) {
  const [name, setName] = useState(order.supplier);
  const save = () =>
    run(async () => {
      for (const d of order.documents) await call(`/api/files/${d.id}`, "PATCH", { supplier: name });
    });
  return (
    <form className="supplier" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label htmlFor="supplier">Supplier</label>
      <input id="supplier" value={name} maxLength={200} placeholder="Not stated on the documents" onChange={(e) => setName(e.target.value)} />
      {name.trim() !== order.supplier && <button>Save</button>}
    </form>
  );
}

function Dispute({ base, issues }: { base: string; issues: Issue[] }) {
  const [text, setText] = useState("");
  const [copied, setCopied] = useState(false);
  if (!issues.some((i) => i.review && i.review.decision !== "approve")) return null;
  const write = async () => {
    setCopied(false);
    setText(await (await fetch(`${base}/dispute`)).text());
  };
  return (
    <div className="dispute">
      <button onClick={() => void write()}>Draft a note to the supplier</button>
      {text && (
        <>
          <textarea aria-label="Draft note" rows={14} value={text} onChange={(e) => setText(e.target.value)} />
          <button onClick={() => void navigator.clipboard.writeText(text).then(() => setCopied(true))}>
            {copied ? "Copied" : "Copy"}
          </button>
          <small> Nothing is sent from here.</small>
        </>
      )}
    </div>
  );
}

function Comparison({ lines, issues }: { lines: Line[]; issues: Issue[] }) {
  const flagged = (sku: string, ...codes: string[]) => issues.some((i) => i.sku === sku && codes.includes(i.code));
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr><th>Item</th><th>Ordered</th><th>Received</th><th>Billed</th><th>Agreed price</th><th>Billed price</th></tr>
        </thead>
        <tbody>
          {lines.map((l) => (
            <tr key={l.sku}>
              <td><span className="mono">{l.sku}</span><small>{l.description}</small></td>
              <td>{trim(l.ordered)}</td>
              <td className={flagged(l.sku, "SHORT_DELIVERY") ? "bad" : ""}>{trim(l.received)}</td>
              <td className={flagged(l.sku, "SHORT_DELIVERY", "OVER_ORDER", "NOT_ORDERED") ? "bad" : ""}>{trim(l.billed)}</td>
              <td>{l.agreed_price ?? "–"}</td>
              <td className={flagged(l.sku, "PRICE_MISMATCH") ? "bad" : ""}>{l.billed_price ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Finding({ issue, base, run, show }: { issue: Issue; base: string; run: Run; show: (s: Source) => void }) {
  const [note, setNote] = useState("");
  const [changing, setChanging] = useState(false);
  const review = issue.review;
  const decide = (decision: Verdict) => {
    setChanging(false);
    void run(() => call(`${base}/decisions`, "POST", { issue: issue.key, decision, note }));
  };
  const link = issue.suggestion;
  return (
    <section className={review ? "finding done" : "finding"}>
      <div className="head">
        <h4>{TITLES[issue.code] ?? issue.code}</h4>
        {Number(issue.amount) > 0 && <strong className="money">{issue.amount}</strong>}
      </div>
      <p>{issue.message}</p>
      {issue.stale && <p className="stale">The numbers changed since this was reviewed. Please look again.</p>}
      {issue.evidence.length > 0 && (
        <ul className="evidence">
          {issue.evidence.map((text, i) => {
            const source = issue.sources[i];
            return (
              <li key={text}>
                {source ? <button title="Show on the original" onClick={() => show(source)}>{text}</button> : text}
              </li>
            );
          })}
        </ul>
      )}
      {link && (
        <p className="suggestion">
          Same goods as <span className="mono">{link.po_sku}</span> ({link.po_description})? {link.score}% similar wording.{" "}
          <button onClick={() => void run(() => call(`${base}/links`, "POST", { billed_sku: link.billed_sku, po_sku: link.po_sku }))}>
            Yes, link them
          </button>
        </p>
      )}
      {review && !changing ? (
        <div className="reviewed">
          <span className={`stamp ${review.decision}`}>{STAMPS[review.decision]}</span>
          <span>{review.note}</span>
          <button className="quiet" onClick={() => setChanging(true)}>Change</button>
        </div>
      ) : (
        <div className="actions">
          <input value={note} maxLength={500} placeholder="Note (optional)" aria-label="Note" onChange={(e) => setNote(e.target.value)} />
          <button onClick={() => decide("approve")}>Approve</button>
          <button onClick={() => decide("query")}>Query</button>
          <button onClick={() => decide("reject")}>Reject</button>
        </div>
      )}
    </section>
  );
}
