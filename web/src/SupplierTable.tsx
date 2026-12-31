import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { call, type Supplier } from "./api";

interface Rule { supplier: string; kind: "alias" | "ignore" | "letterhead"; key: string; value: string }
interface Price { supplier: string; sku: string; price: string; order: string; invoice: string }

const describe = (r: Rule) =>
  r.kind === "alias" ? `${r.key} means ${r.value}`
  : r.kind === "ignore" ? `Lines like "${r.value}" are not items`
  : `A page headed "${r.key}" is from ${r.value}`;

export function SupplierTable() {
  const [rows, setRows] = useState<Supplier[] | null>(null);
  const [problem, setProblem] = useState("");
  const [rules, setRules] = useState<Rule[]>([]);
  const [prices, setPrices] = useState<Price[]>([]);
  const loadRules = () => call<Rule[]>("/api/learned").then(setRules, (e: Error) => setProblem(e.message));
  useEffect(() => {
    void loadRules();
    void call<Price[]>("/api/prices").then(setPrices, (e: Error) => setProblem(e.message));
  }, []);
  const forget = (r: Rule) =>
    call(`/api/learned?${new URLSearchParams({ supplier: r.supplier, kind: r.kind, key: r.key })}`, "DELETE")
      .then(loadRules, (e: Error) => setProblem(e.message));
  const tracked = new Map<string, Price[]>();
  for (const p of prices) tracked.set(`${p.supplier}|${p.sku}`, [...(tracked.get(`${p.supplier}|${p.sku}`) ?? []), p]);
  const changed = [...tracked.values()].filter((list) => new Set(list.map((p) => Number(p.price))).size > 1);
  useEffect(() => void call<Supplier[]>("/api/suppliers").then(setRows, (e: Error) => setProblem(e.message)), []);
  // Rules are stored under a simplified name; show the one printed on the documents.
  const printed = (slug: string) =>
    rows?.find((r) => r.supplier.toLowerCase().replace(/[^a-z0-9]+/g, "-") === slug)?.supplier ?? slug;
  if (problem) return <p className="notice error" role="alert">{problem}</p>;
  if (!rows) return null;
  const most = Math.max(...rows.map((r) => Number(r.at_risk)), 1);
  return (
    <div>
    <h2>Suppliers</h2>
    <div className="scroll">
      <table aria-label="Suppliers">
        <thead>
          <tr><th>Supplier</th><th>Orders</th><th>With findings</th><th>Open findings</th><th>Money in question</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.supplier}>
              <td>{r.supplier || "Not named"}</td>
              <td>{r.orders}</td>
              <td>{r.orders_with_findings}</td>
              <td>{r.open}</td>
              <td className={Number(r.at_risk) > 0 ? "amount bad" : "amount"}>
                <motion.i initial={{ width: 0 }} animate={{ width: (Number(r.at_risk) / most) * 120 }} transition={{ duration: 0.7 }} />
                {Number(r.at_risk).toFixed(2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    {changed.length > 0 && (
      <>
        <h3>Prices that changed</h3>
        <ul className="documents">
          {changed.map((list) => (
            <li key={`${list[0].supplier}|${list[0].sku}`}>
              <span>{list[0].supplier}</span>
              <span className="mono">{list[0].sku}: {list.map((p) => p.price).join(" → ")}</span>
              <Trend prices={list.map((p) => Number(p.price))} />
            </li>
          ))}
        </ul>
      </>
    )}
    {rules.length > 0 && (
      <>
        <h3>Learned from your corrections</h3>
        <ul className="documents">
          {rules.map((r) => (
            <li key={`${r.supplier}|${r.kind}|${r.key}`}>
              <span>{printed(r.supplier)}</span><span>{describe(r)}</span>
              <button className="quiet" onClick={() => void forget(r)}>Forget</button>
            </li>
          ))}
        </ul>
      </>
    )}
    </div>
  );
}

/** The price over successive orders, and how far the latest is from the first. */
function Trend({ prices }: { prices: number[] }) {
  const [low, high] = [Math.min(...prices), Math.max(...prices)];
  const at = prices.map((p, i) => `${(i / (prices.length - 1)) * 76 + 2},${22 - ((p - low) / (high - low)) * 18}`);
  const change = ((prices[prices.length - 1] - prices[0]) / prices[0]) * 100;
  return (
    <span className={change > 0 ? "trend up" : "trend"}>
      <svg width="80" height="24" aria-hidden="true"><polyline points={at.join(" ")} /></svg>
      {change > 0 ? "+" : ""}{change.toFixed(1)}%
    </span>
  );
}
