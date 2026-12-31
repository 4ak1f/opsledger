import { useCallback, useEffect, useRef, useState } from "react";
import { call, type Order } from "./api";
import { OrderView } from "./OrderView";
import { SupplierTable } from "./SupplierTable";
import CountUp from "./vendor/CountUp";

export function App() {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [selected, setSelected] = useState("");
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [dragging, setDragging] = useState(false);
  const [view, setView] = useState<"orders" | "suppliers">("orders");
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
  const risk = list.reduce((sum, o) => sum + Number(o.at_risk), 0);

  return (
    <div
      className={dragging ? "app dragging" : "app"}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false); }}
      onDrop={(e) => { e.preventDefault(); setDragging(false); void upload([...e.dataTransfer.files]); }}
    >
      <header>
        <div>
          <h1>OpsLedger</h1>
          <p>Check what was billed against what was ordered and what arrived.</p>
        </div>
        <nav>
          <a className="button" href="/api/export.csv" download="opsledger.csv">Export CSV</a>
          <button className="primary" onClick={() => picker.current?.click()}>Add documents</button>
          <input
            ref={picker} type="file" multiple hidden accept=".pdf,.txt,.png,.jpg,.jpeg"
            onChange={(e) => { void upload([...(e.target.files ?? [])]); e.target.value = ""; }}
          />
        </nav>
      </header>

      {busy && <p className="notice" role="status">{busy}</p>}
      {problems.length > 0 && (
        <div className="notice error" role="alert">{problems.map((p) => <p key={p}>{p}</p>)}</div>
      )}

      {orders && !orders.length ? (
        <section className="empty">
          <h2>No documents yet</h2>
          <p>Drop purchase orders, delivery notes and invoices anywhere on this page: PDF, scan, photo or text.</p>
          <button className="primary" onClick={() => picker.current?.click()}>Add documents</button>
          <button onClick={() => void run(() => call("/api/demo", "POST"))}>Load sample orders</button>
        </section>
      ) : (
        orders && (
          <>
            <dl className="totals">
              <div className="risk">
                <dt>Money in question</dt>
                <dd><CountUp to={risk} decimals={2} duration={0.9} separator="," /></dd>
              </div>
              <div><dt>Open findings</dt><dd>{list.reduce((s, o) => s + o.open, 0)}</dd></div>
              <div><dt>Orders clear</dt><dd>{list.filter((o) => !o.open).length} of {list.length}</dd></div>
            </dl>
            <div className="views" role="tablist">
              {(["orders", "suppliers"] as const).map((v) => (
                <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)}>
                  {v === "orders" ? "Orders" : "Suppliers"}
                </button>
              ))}
            </div>
            {view === "suppliers" ? <SupplierTable /> : <main>
              <ul className="orders" aria-label="Purchase orders">
                {list.map((o) => (
                  <li key={o.key}>
                    <button aria-current={o.key === order?.key} onClick={() => setSelected(o.key)}>
                      <span><span className="mono">{o.po}</span>{o.supplier && <small>{o.supplier}</small>}</span>
                      <span className={o.open ? "count open" : "count"}>{o.open ? `${o.open} open` : "clear"}</span>
                    </button>
                  </li>
                ))}
              </ul>
              {order && <OrderView key={`${order.key} ${order.supplier}`} order={order} run={run} />}
            </main>}
          </>
        )
      )}
    </div>
  );
}
