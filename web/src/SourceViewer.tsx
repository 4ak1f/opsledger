import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { call, type Correction, type PageLine, type Source } from "./api";

type Run = (action: () => Promise<unknown>) => Promise<void>;
interface Reading { lines: PageLine[]; corrections: Correction[] }

/** The original page with the line marked, and a form to say what that line really is. */
export function SourceViewer({ source, run, close }: { source: Source; run: Run; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const mark = useRef<HTMLSpanElement>(null);
  const [reading, setReading] = useState<Reading | null>(null);
  const [line, setLine] = useState(source.line);
  const [form, setForm] = useState({ sku: "", description: "", quantity: "", unit_price: "" });
  const [problem, setProblem] = useState("");
  const base = `/api/files/${source.file_id}`;

  const load = useCallback(() => call<Reading>(`${base}/lines`).then(setReading, (e: Error) => setProblem(e.message)), [base]);
  useEffect(() => { dialog.current?.showModal(); void load(); }, [load]);

  const rows = (reading?.lines ?? []).filter((r) => r.page === source.page);
  const chosen = rows.find((r) => r.line === line);
  const history = (reading?.corrections ?? []).filter((c) => c.page === source.page && c.line === line);

  async function save(action: "item" | "ignore" | "undo") {
    setProblem("");
    try {
      await call(`${base}/corrections`, "POST", { page: source.page, line, action, ...(action === "item" ? form : {}) });
      await load();
      await run(async () => {});
    } catch (error) {
      setProblem((error as Error).message);
    }
  }
  const field = (name: keyof typeof form, label: string) => (
    <label>
      {label}
      <input value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} />
    </label>
  );

  return (
    <dialog ref={dialog} className="source" onClose={close} aria-label="Original document">
      <div className="head">
        <h3>Page {source.page}, line {line}</h3>
        <button onClick={() => dialog.current?.close()}>Close</button>
      </div>
      {chosen?.box ? (
        <div className="paper">
          <img
            src={`${base}/pages/${source.page}.png`}
            alt={`Page ${source.page} of the original`}
            onLoad={() => mark.current?.scrollIntoView({ block: "center" })}
          />
          <motion.span
            initial={{ scale: 1.6, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ delay: 0.15, type: "spring", stiffness: 300, damping: 24 }}
            ref={mark}
            className="mark"
            style={{
              left: `${chosen.box[0] * 100}%`, top: `${chosen.box[1] * 100}%`,
              width: `${chosen.box[2] * 100}%`, height: `${chosen.box[3] * 100}%`,
            }}
          />
        </div>
      ) : (
        <ol className="paper text">
          {rows.map((r) => (
            <li key={r.line} value={r.line} aria-current={r.line === line}>
              <button onClick={() => setLine(r.line)}>{r.text || " "}</button>
            </li>
          ))}
        </ol>
      )}
      <form onSubmit={(e) => { e.preventDefault(); void save("item"); }}>
        <p>This line was read as: <span className="mono">{chosen?.text}</span></p>
        <div className="fields">
          {field("sku", "Item code")}
          {field("description", "Description")}
          {field("quantity", "Quantity")}
          {field("unit_price", "Unit price")}
        </div>
        <div className="actions">
          <button className="primary">Save as item</button>
          <button type="button" onClick={() => void save("ignore")}>Not an item</button>
          {history.length > 0 && history[history.length - 1].action !== "undo" && (
            <button type="button" onClick={() => void save("undo")}>Undo correction</button>
          )}
        </div>
        {problem && <p className="notice error" role="alert">{problem}</p>}
        {history.map((c) => (
          <small key={c.at + c.action}>{c.at}: {c.action === "item" ? `set to ${c.quantity} x ${c.unit_price || "no price"}` : c.action}</small>
        ))}
      </form>
    </dialog>
  );
}
