import { Download, FilePlus2, Search } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { call, type Order } from "./api";
import { OrderView } from "./OrderView";
import { SupplierTable } from "./SupplierTable";
import { Mark, slips } from "./Brand";
import { ThemeSwitch } from "./theme";
import { Summary } from "./Summary";
import Stack from "./vendor/Stack";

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
            <div className="views" role="tablist">
              {(["orders", "suppliers"] as const).map((v) => (
                <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)}>
                  {v === "orders" ? "Orders" : "Suppliers"}
                </button>
              ))}
            </div>
            <label className="find">
              <Search size={16} strokeWidth={1.5} aria-hidden="true" />
              <input ref={search} type="search" value={find} placeholder="Order or supplier" aria-label="Find an order or supplier"
                onChange={(e) => { setFind(e.target.value); setView("orders"); }} />
            </label>
            <label className="check">
              <input type="checkbox" checked={attention} onChange={(e) => setAttention(e.target.checked)} />
              Only orders with open findings
            </label>
            <ul className="orders" aria-label="Purchase orders">
              {shown.map((o) => (
                <li key={o.key}>
                  <button
                    aria-current={view === "orders" && o.key === order?.key}
                    onClick={() => { setSelected(o.key); setView("orders"); }}
                  >
                    <span><span className="mono">{o.po}</span>{o.supplier && <small>{o.supplier}</small>}</span>
                    <span className={o.open ? "count open" : "count"}>{o.open ? `${o.open} open` : "clear"}</span>
                  </button>
                </li>
              ))}
              {!shown.length && <li className="none">No order matches</li>}
            </ul>
            <p className="keys"><kbd>/</kbd> search <kbd>J</kbd> <kbd>K</kbd> move between orders</p>
          </>
        )}
        <div className="tools">
          <button className="primary" onClick={add}><FilePlus2 size={16} strokeWidth={1.5} aria-hidden="true" />Add documents</button>
          {!empty && (
            <a className="button" href="/api/export.csv" download="opsledger.csv">
              <Download size={16} strokeWidth={1.5} aria-hidden="true" />Export CSV
            </a>
          )}
        </div>
        <input
          ref={picker} type="file" multiple hidden accept=".pdf,.txt,.png,.jpg,.jpeg"
          onChange={(e) => { void upload([...(e.target.files ?? [])]); e.target.value = ""; }}
        />
      </aside>

      {dragging && <div className="drop" aria-hidden="true"><Mark /><p>Drop to add these documents</p></div>}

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
            <div className="pile">
              <Stack cards={slips} layout="fan" sendToBackOnClick visible={3} spread={0.8} depth={0.3} radius={8} tilt={8} shadow={false} />
              <small>Click the top sheet to leaf through</small>
            </div>
          </section>
        ) : (
          orders && (
            <>
              <Summary orders={list} selected={view === "orders" ? order?.key : undefined}
                select={(key) => { setSelected(key); setView("orders"); }} />
              {view === "suppliers" ? <SupplierTable /> : order && (
                <OrderView key={`${order.key} ${order.supplier}`} order={order} run={run}
                  next={next && { po: next.po, show: () => show(next.key) }} />
              )}
            </>
          )
        )}
      </main>
    </div>
  );
}
