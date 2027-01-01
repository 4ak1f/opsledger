import { ArrowRight, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { call, type Doc, type Issue, type Order, type Source, type Verdict } from "./api";
import { Match } from "./Match";
import { Money } from "./Money";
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
  DUPLICATE_COPY: "Same document uploaded twice",
  CHANGED_COPY: "Two versions of one document",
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

interface Next { po: string; show: () => void }

export function OrderView({ order, run, next }: { order: Order; run: Run; next?: Next }) {
  const reviewed = order.issues.length - order.open;
  const [open, setOpen] = useState<Source | null>(null);
  const [chosen, setChosen] = useState("");
  const base = `/api/orders/${encodeURIComponent(order.key)}`;
  const waiting = (i: Issue) => !i.review || i.stale;
  // One finding is in hand at a time: the chosen one, else the first that still needs an answer.
  const active = order.issues.find((i) => i.key === chosen)
    ?? order.issues.find((i) => waiting(i) && i.suggestion)
    ?? order.issues.find(waiting)
    ?? order.issues[0];

  const decide = (issue: Issue, decision: Verdict, note: string) => {
    const after = order.issues.find((i) => i.key !== issue.key && waiting(i));
    void run(async () => {
      await call(`${base}/decisions`, "POST", { issue: issue.key, decision, note });
      setChosen(after?.key ?? issue.key);
    });
  };

  // A, Q and R answer the finding in hand; N and P move between findings.
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (!active || e.repeat || e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).closest("input, textarea, dialog")) return;
      const verdict = ({ a: "approve", q: "query", r: "reject" } as const)[e.key as "a" | "q" | "r"];
      if (verdict && waiting(active)) decide(active, verdict, "");
      else if (e.key === "n" || e.key === "p") {
        const index = order.issues.indexOf(active) + (e.key === "n" ? 1 : -1);
        setChosen(order.issues[(index + order.issues.length) % order.issues.length].key);
      }
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  });

  return (
    <article>
      <header className="title">
        <div>
          <h2>{order.po}</h2>
          <SupplierName order={order} run={run} />
        </div>
        <p className={Number(order.at_risk) > 0 ? "stake" : "stake calm"}>
          <Money value={Number(order.at_risk)} />
          <small>in question on this order</small>
        </p>
      </header>

      <Match lines={order.lines} issues={order.issues} active={active?.sku}
        pick={(sku) => setChosen(order.issues.find((i) => i.sku === sku)?.key ?? "")} />
      {Object.entries(order.links).map(([billed, ordered]) => (
        <p className="linked" key={billed}>
          <span className="mono">{billed}</span> is treated as <span className="mono">{ordered}</span>.{" "}
          <button className="quiet" onClick={() => void run(() => call(`${base}/links/${encodeURIComponent(billed)}`, "DELETE"))}>
            Undo
          </button>
        </p>
      ))}

      <div className="section">
        <h3>Findings</h3>
        {order.issues.length > 0 && (
          <div className="progress">
            <span>{reviewed} of {order.issues.length} reviewed</span>
            <span className="pips" aria-hidden="true">
              {order.issues.map((i) => <i key={i.key} className={waiting(i) ? "" : i.review!.decision} />)}
            </span>
          </div>
        )}
        {!order.open && next && (
          <button className="primary" onClick={next.show}>
            Next: {next.po}<ArrowRight size={16} strokeWidth={1.75} aria-hidden="true" />
          </button>
        )}
      </div>
      {!order.issues.length && <p className="clear">Everything on this order matches.</p>}
      <div className="findings">
        {order.issues.map((issue) => (
          <Finding key={issue.key} issue={issue} open={issue === active} choose={() => setChosen(issue.key)}
            documents={order.documents} base={base} run={run} show={setOpen} decide={decide} />
        ))}
      </div>
      {open && <SourceViewer key={`${open.file_id}:${open.page}:${open.line}`} source={open} run={run} close={() => setOpen(null)} />}

      <Dispute base={base} issues={order.issues} />

      <h3>Documents</h3>
      <ul className="documents">
        {order.documents.map((d) => (
          <li key={d.id}>
            <span className={`key ${d.kind}`}>{KINDS[d.kind]} <span className="mono">{d.number}</span></span>
            <a href={`/api/files/${d.id}`} download data-cursor="Download">{d.name}</a>
            <button
              className="icon"
              aria-label={`Remove ${d.name}`}
              data-cursor="Remove"
              onClick={() => { if (confirm(`Remove ${d.name}?`)) void run(() => call(`/api/files/${d.id}`, "DELETE")); }}
            >
              <Trash2 size={16} strokeWidth={1.75} aria-hidden="true" />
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

function Finding({ issue, open, choose, documents, base, run, show, decide }: {
  issue: Issue; open: boolean; choose: () => void; documents: Doc[]; base: string; run: Run;
  show: (s: Source) => void; decide: (issue: Issue, decision: Verdict, note: string) => void;
}) {
  const kindOf = (file: number) => documents.find((d) => d.id === file)?.kind ?? "";
  const [note, setNote] = useState("");
  const [changing, setChanging] = useState(false);
  const review = issue.review;
  const answer = (decision: Verdict) => { setChanging(false); decide(issue, decision, note); };
  const link = issue.suggestion;
  return (
    <motion.section layout="position" className={["finding", open && "open", review && "done"].filter(Boolean).join(" ")}>
      {open && <motion.i layoutId="marker" className="marker" transition={{ type: "spring", stiffness: 500, damping: 40 }} />}
      <h4>
        <button className="head" aria-expanded={open} onClick={choose}>
          <span className="what">{TITLES[issue.code] ?? issue.code}</span>
          {review && (
            <motion.span key={review.decision} className={`stamp ${review.decision}`}
              initial={{ scale: 2.4, opacity: 0, rotate: -18 }} animate={{ scale: 1, opacity: 1, rotate: -5 }}
              transition={{ type: "spring", stiffness: 600, damping: 22 }}>
              {STAMPS[review.decision]}
            </motion.span>
          )}
          <span className="money">{Number(issue.amount) > 0 ? issue.amount : ""}</span>
        </button>
      </h4>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div className="body" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}>
            <p>{issue.message}</p>
            {issue.stale && <p className="stale">The numbers changed since this was reviewed. Please look again.</p>}
            {issue.evidence.length > 0 && (
              <ul className="evidence">
                {issue.evidence.map((text, i) => {
                  const source = issue.sources[i];
                  return (
                    <motion.li key={text} initial={{ x: -16, opacity: 0 }} animate={{ x: 0, opacity: 1 }} transition={{ delay: i * 0.05 }}>
                      {source ? (
                        <button className={`strip ${kindOf(source.file_id)}`} data-cursor="Open original" onClick={() => show(source)}>{text}</button>
                      ) : text}
                    </motion.li>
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
            {review && !changing && !issue.stale ? (
              <div className="reviewed">
                <span>{review.note}</span>
                <button className="quiet" onClick={() => setChanging(true)}>Change</button>
              </div>
            ) : (
              <div className="actions">
                <input value={note} maxLength={500} placeholder="Note (optional)" aria-label="Note" onChange={(e) => setNote(e.target.value)} />
                <button className="verdict approve" data-cursor="Press A" onClick={() => answer("approve")}>Approve</button>
                <button className="verdict query" data-cursor="Press Q" onClick={() => answer("query")}>Query</button>
                <button className="verdict reject" data-cursor="Press R" onClick={() => answer("reject")}>Reject</button>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </motion.section>
  );
}
