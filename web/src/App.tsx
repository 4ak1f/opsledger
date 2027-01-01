import { Download, FilePlus2, Search } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { call, type Order } from "./api";
import { OrderView } from "./OrderView";
import { SupplierTable } from "./SupplierTable";
import { Mark } from "./Brand";
import { LightTable } from "./LightTable";
import { Money } from "./Money";
import { ThemeSwitch } from "./theme";

export function App() {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [selected, setSelected] = useState("");
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [dragging, setDragging] = useState(false);
  const [view, setView] = useState<"orders" | "suppliers">("orders");
  const [find, setFind] = useState("");
  const [attention, setAttention] = useState(false);
  const search = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => setOrders(await call<Order[]>("/api/orders")), []);
  const run = useCallback(
    async (action: () => Promise<unknown>) => {
      try {
        setProblems([]);
        await action();
        await refresh();
      } catch (error) {
        setProblems([(error as Error).message]);
      }
    },
    [refresh],
  );
  useEffect(() => void refresh().catch((e: Error) => setProblems([e.message])), [refresh]);

  /** Queue the file, then wait for the worker, so a slow scan never times out. */
  async function read(body: FormData) {
    const { id } = await call<{ id: number }>("/api/jobs", "POST", body);
    for (;;) {
      const job = await call<{ status: string; detail: string }>(`/api/jobs/${id}`);
      if (job.status === "done") return;
      if (job.status === "failed") throw new Error(job.detail);
      await new Promise((resolve) => setTimeout(resolve, 400));
    }
  }

  async function upload(files: File[]) {
    const failed: string[] = [];
    for (const [index, file] of files.entries()) {
      setBusy(`Reading ${file.name} (${index + 1} of ${files.length})`);
      const body = new FormData();
      body.append("file", file);
      await read(body).catch((e: Error) => failed.push(e.message));
      await refresh().catch(() => {});
    }
    setBusy("");
    setProblems(failed);
    await refresh();
  }

  const list = [...(orders ?? [])].sort((a, b) => b.open - a.open || Number(b.at_risk) - Number(a.at_risk));
  const order = list.find((o) => o.key === selected) ?? list[0];
  const shown = list.filter(
    (o) => (!attention || o.open) && `${o.po} ${o.supplier}`.toLowerCase().includes(find.trim().toLowerCase()),
  );
  const empty = orders !== null && !orders.length;
  const add = () => picker.current?.click();
  // Keep the order on screen when reviewing it changes where it sorts.
  const onScreen = order?.key;
  useEffect(() => {
    if (onScreen && onScreen !== selected) setSelected(onScreen);
  }, [onScreen, selected]);
  const risk = list.reduce((sum, o) => sum + Number(o.at_risk), 0);
  const findings = list.reduce((sum, o) => sum + o.open, 0);
  const most = Math.max(...list.map((o) => Number(o.at_risk)), 1);
  // The light in the room follows the work: warm while money is in question, cool once it is settled.
  const heat = list.length ? list.filter((o) => o.open).length / list.length : 0.5;
  useEffect(() => document.documentElement.style.setProperty("--heat", String(heat)), [heat]);
  const next = list.find((o) => o.open && o.key !== order?.key);
  const show = (key: string) => { setSelected(key); setView("orders"); };

  // "/" finds an order; J and K step through the list. Never while typing or in a dialog.
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      const at = e.target as HTMLElement;
      if (e.ctrlKey || e.metaKey || e.altKey || at.closest("input, textarea, dialog")) return;
      if (e.key === "/") {
        e.preventDefault();
        search.current?.focus();
      } else if ((e.key === "j" || e.key === "k") && shown.length) {
        const index = shown.findIndex((o) => o.key === order?.key);
        show(shown[Math.min(shown.length - 1, Math.max(0, index + (e.key === "j" ? 1 : -1)))].key);
      }
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  });

  return (
    <div
      className={["app", dragging && "dragging", empty && "bare"].filter(Boolean).join(" ")}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false); }}
      onDrop={(e) => { e.preventDefault(); setDragging(false); void upload([...e.dataTransfer.files]); }}
    >
      <aside>
        <div className="brand">
          <h1><Mark />OpsLedger</h1>
          <ThemeSwitch />
        </div>
        {!empty && orders && (
          <>
            <section className="totals" aria-label="Summary">
              <p><Money value={risk} /></p>
              <small>in question, across {findings} open {findings === 1 ? "finding" : "findings"}. {list.filter((o) => !o.open).length} of {list.length} orders clear.</small>
            </section>
            <div className="views" role="tablist">
              {(["orders", "suppliers"] as const).map((v) => (
                <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)}>
                  {view === v && <motion.i layoutId="tab" className="glide" />}
                  <span>{v === "orders" ? "Orders" : "Suppliers"}</span>
                </button>
              ))}
            </div>
            <label className="find">
              <Search size={16} strokeWidth={1.75} aria-hidden="true" />
              <input ref={search} type="search" value={find} placeholder="Order or supplier" aria-label="Find an order or supplier"
                onChange={(e) => { setFind(e.target.value); setView("orders"); }} />
            </label>
            <label className="check">
              <input type="checkbox" checked={attention} onChange={(e) => setAttention(e.target.checked)} />
              Only orders with open findings
            </label>
            <ul className="orders" aria-label="Purchase orders">
              {shown.map((o) => (
                <motion.li key={o.key} layout="position" transition={{ type: "spring", stiffness: 400, damping: 36 }}>
                  <button aria-current={view === "orders" && o.key === order?.key} onClick={() => show(o.key)}>
                    {view === "orders" && o.key === order?.key && (
                      <motion.i layoutId="here" className="glide" transition={{ type: "spring", stiffness: 500, damping: 40 }} />
                    )}
                    <span><span className="mono">{o.po}</span>{o.supplier && <small>{o.supplier}</small>}</span>
                    <span className={o.open ? "count open" : "count"}>{o.open ? `${o.open} open` : "clear"}</span>
                    <motion.i className="weight" aria-hidden="true" initial={false} animate={{ scaleX: Number(o.at_risk) / most }} />
                  </button>
                </motion.li>
              ))}
              {!shown.length && <li className="none">No order matches</li>}
            </ul>
            <p className="keys"><kbd>/</kbd> search <kbd>J</kbd><kbd>K</kbd> orders <kbd>N</kbd><kbd>P</kbd> findings <kbd>A</kbd><kbd>Q</kbd><kbd>R</kbd> answer</p>
          </>
        )}
        <div className="tools">
          <button className="primary" onClick={add}><FilePlus2 size={16} strokeWidth={1.75} aria-hidden="true" />Add documents</button>
          {!empty && (
            <a className="button" href="/api/export.csv" download="opsledger.csv">
              <Download size={16} strokeWidth={1.75} aria-hidden="true" />Export CSV
            </a>
          )}
        </div>
        <input
          ref={picker} type="file" multiple hidden accept=".pdf,.txt,.csv,.png,.jpg,.jpeg,.tif,.tiff,.webp,.bmp"
          onChange={(e) => { void upload([...(e.target.files ?? [])]); e.target.value = ""; }}
        />
      </aside>

      <AnimatePresence>
        {dragging && (
          <motion.div className="drop" aria-hidden="true" initial={{ opacity: 0, scale: 1.04 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}>
            <Mark /><p>Drop to add these documents</p>
          </motion.div>
        )}
      </AnimatePresence>

      <main>
        {busy && <p className="notice working" role="status">{busy}</p>}
        {problems.length > 0 && (
          <div className="notice error" role="alert">{problems.map((p) => <p key={p}>{p}</p>)}</div>
        )}
        {empty ? (
          <section className="empty">
            <div>
              <h2>Pay only for what you ordered and received</h2>
              <p>Drop purchase orders, delivery notes and invoices anywhere on this page. OpsLedger lines them up item by item and shows where they disagree.</p>
              <div className="actions">
                <button className="primary" onClick={() => void run(() => call("/api/demo", "POST"))}>Load sample orders</button>
                <button onClick={add}>Add your own</button>
              </div>
              <small>PDF, scan, photo or text. Files stay on this computer.</small>
            </div>
            <LightTable />
          </section>
        ) : (
          orders && (
            <AnimatePresence mode="wait" initial={false}>
              <motion.div key={view === "suppliers" ? "suppliers" : `${order?.key} ${order?.supplier}`}
                initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -16 }}
                transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}>
                {view === "suppliers" ? <SupplierTable /> : order && (
                  <OrderView order={order} run={run} next={next && { po: next.po, show: () => show(next.key) }} />
                )}
              </motion.div>
            </AnimatePresence>
          )
        )}
      </main>
    </div>
  );
}
