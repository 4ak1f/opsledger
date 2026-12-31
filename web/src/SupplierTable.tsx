import { useEffect, useState } from "react";
import { call, type Supplier } from "./api";

export function SupplierTable() {
  const [rows, setRows] = useState<Supplier[] | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => void call<Supplier[]>("/api/suppliers").then(setRows, (e: Error) => setProblem(e.message)), []);
  if (problem) return <p className="notice error" role="alert">{problem}</p>;
  if (!rows) return null;
  return (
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
              <td className={Number(r.at_risk) > 0 ? "bad" : ""}>{Number(r.at_risk).toFixed(2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
