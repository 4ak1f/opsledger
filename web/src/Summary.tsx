import type { Order } from "./api";

/** What is at stake, and which orders it sits in. The segments add up to the figure. */
export function Summary({ orders, selected, select }: { orders: Order[]; selected?: string; select: (key: string) => void }) {
  const risk = orders.reduce((sum, o) => sum + Number(o.at_risk), 0);
  const open = orders.reduce((sum, o) => sum + o.open, 0);
  const owing = orders.filter((o) => Number(o.at_risk) > 0);
  return (
    <section className="summary" aria-label="Summary">
      <dl className="totals">
        <div className="risk">
          <dt>Money in question</dt>
          <dd>{risk.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</dd>
        </div>
        <div><dt>Open findings</dt><dd>{open}</dd></div>
        <div><dt>Orders clear</dt><dd>{orders.filter((o) => !o.open).length} of {orders.length}</dd></div>
      </dl>
      {owing.length > 0 && (
        <div className="split">
          {owing.map((o) => (
            <button
              key={o.key}
              aria-current={o.key === selected}
              style={{ flexGrow: Number(o.at_risk) }}
              title={`${o.po}: ${o.at_risk}`}
              aria-label={`Show ${o.po}, ${o.at_risk} in question`}
              onClick={() => select(o.key)}
            >
              <i />
              <span>{o.po} <b>{o.at_risk}</b></span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
