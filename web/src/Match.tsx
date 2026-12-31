import { motion } from "motion/react";
import type { Issue, Line } from "./api";

const trim = (n: string) => String(Number(n));
const H = 56;

/** A ribbon from one quantity to the next: its thickness is the amount of goods. */
function ribbon(x1: number, a: number, x2: number, b: number) {
  const mid = (x1 + x2) / 2;
  const [t1, t2] = [(H - a) / 2, (H - b) / 2];
  return `M${x1} ${t1} C${mid} ${t1} ${mid} ${t2} ${x2} ${t2} L${x2} ${t2 + b} C${mid} ${t2 + b} ${mid} ${t1 + a} ${x1} ${t1 + a} Z`;
}

/** Each item flows from order to delivery to invoice. Where the three disagree, the shape breaks. */
export function Match({ lines, issues, active, pick }: {
  lines: Line[]; issues: Issue[]; active?: string; pick: (sku: string) => void;
}) {
  const flagged = (sku: string, ...codes: string[]) => issues.some((i) => i.sku === sku && codes.includes(i.code));
  return (
    <div className="match" role="table" aria-label="Ordered, received and billed">
      <div className="match-head" role="row">
        <span role="columnheader">Item</span>
        <span role="columnheader" className="stations">
          <span className="key po">Ordered</span><span className="key delivery">Received</span><span className="key invoice">Billed</span>
        </span>
        <span role="columnheader">Unit price</span>
      </div>
      {lines.map((l, index) => {
        const [ordered, received, billed] = [Number(l.ordered), Number(l.received), Number(l.billed)];
        const max = Math.max(ordered, received, billed, 1);
        const size = (n: number) => Math.max((n / max) * (H - 8), 2);
        const short = flagged(l.sku, "SHORT_DELIVERY");
        const unordered = flagged(l.sku, "NOT_ORDERED");
        const over = short || unordered || flagged(l.sku, "OVER_ORDER");
        const backed = short ? received : unordered ? 0 : ordered;
        const excess = over ? Math.max(billed - backed, 0) : 0;
        const dearer = flagged(l.sku, "PRICE_MISMATCH");
        const draw = {
          initial: { clipPath: "inset(0 100% 0 0)" },
          animate: { clipPath: "inset(0 0% 0 0)" },
          transition: { duration: 0.7, delay: index * 0.07, ease: [0.16, 1, 0.3, 1] as const },
        };
        const has = issues.some((i) => i.sku === l.sku);
        return (
          <div key={l.sku} role="row" className={active === l.sku ? "item-row on" : "item-row"}
            data-cursor={has ? "See finding" : undefined} onClick={() => has && pick(l.sku)}>
            <div role="cell" className="item"><b className="mono">{l.sku}</b><small>{l.description}</small></div>
            <div role="cell" className="flow">
              <motion.svg viewBox={`0 0 300 ${H}`} preserveAspectRatio="none" aria-hidden="true" {...draw}>
                <defs>
                  <linearGradient id={`go-${index}`} x1="0" x2="300" gradientUnits="userSpaceOnUse">
                    <stop offset="0" stopColor="var(--po)" />
                    <stop offset="0.5" stopColor="var(--delivery)" />
                    <stop offset="1" stopColor={over ? "var(--bad)" : "var(--invoice)"} />
                  </linearGradient>
                  <pattern id={`hatch-${index}`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                    <rect width="3" height="6" fill="var(--bad)" />
                  </pattern>
                </defs>
                <path d={ribbon(3, size(ordered), 150, size(received))} fill={`url(#go-${index})`} />
                <path d={ribbon(150, size(received), 297, size(billed - excess))} fill={`url(#go-${index})`} />
                {excess > 0 && (
                  <rect x="240" width="57" y={(H - size(billed)) / 2} height={(excess / max) * (H - 8)} fill={`url(#hatch-${index})`} />
                )}
              </motion.svg>
              <span className="qty"><span className="hidden">Ordered </span>{trim(l.ordered)}</span>
              <span className={short ? "qty bad" : "qty"}><span className="hidden">Received </span>{trim(l.received)}</span>
              <span className={over ? "qty bad" : "qty"}><span className="hidden">Billed </span>{trim(l.billed)}</span>
            </div>
            <div role="cell" className="price">
              <span className={dearer ? "bad" : ""}>{l.billed_price ?? "–"}</span>
              <small>agreed {l.agreed_price ?? "–"}</small>
            </div>
          </div>
        );
      })}
    </div>
  );
}
