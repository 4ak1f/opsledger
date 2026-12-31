import type { Issue, Line } from "./api";

const trim = (n: string) => String(Number(n));
const share = (value: number, of: number) => `${of ? (Math.max(value, 0) / of) * 100 : 0}%`;

/** Each item as three bars, one per document, so a gap between them is visible before it is read. */
export function Comparison({ lines, issues }: { lines: Line[]; issues: Issue[] }) {
  const flagged = (sku: string, ...codes: string[]) => issues.some((i) => i.sku === sku && codes.includes(i.code));
  return (
    <div className="scroll panel compare">
      <table className="match">
        <thead>
          <tr>
            <th>Item</th>
            <th className="quantities">
              <span className="key po">Ordered</span><span className="key delivery">Received</span><span className="key invoice">Billed</span>
            </th>
            <th className="num">Agreed price</th>
            <th className="num">Billed price</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l) => {
            const [ordered, received, billed] = [Number(l.ordered), Number(l.received), Number(l.billed)];
            const max = Math.max(ordered, received, billed);
            const short = flagged(l.sku, "SHORT_DELIVERY");
            const over = short || flagged(l.sku, "OVER_ORDER", "NOT_ORDERED");
            const backed = short ? received : flagged(l.sku, "NOT_ORDERED") ? 0 : ordered;
            const dearer = flagged(l.sku, "PRICE_MISMATCH");
            return (
              <tr key={l.sku}>
                <td className="item"><span className="mono">{l.sku}</span><small>{l.description}</small></td>
                <td className="quantities">
                  <div className="bars">
                    <Bar kind="po" label="Ordered" value={l.ordered} width={share(ordered, max)} />
                    <Bar kind="delivery" label="Received" value={l.received} width={share(received, max)} bad={short} />
                    <Bar kind="invoice" label="Billed" value={l.billed} width={share(billed, max)} bad={over}>
                      {over && billed > backed && (
                        <i className="excess" style={{ left: share(backed, max), width: share(billed - backed, max) }} />
                      )}
                    </Bar>
                  </div>
                </td>
                <td className="num" data-label="Agreed">{l.agreed_price ?? "–"}</td>
                <td className={dearer ? "num bad" : "num"} data-label="Billed at">{l.billed_price ?? "–"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Bar({ kind, label, value, width, bad, children }: {
  kind: string; label: string; value: string; width: string; bad?: boolean; children?: React.ReactNode;
}) {
  return (
    <div className={bad ? "bar bad" : "bar"} title={`${label} ${trim(value)}`}>
      <span className="track"><i className={`fill ${kind}`} style={{ width }} />{children}</span>
      <span className="value"><span className="hidden">{label} </span>{trim(value)}</span>
    </div>
  );
}
