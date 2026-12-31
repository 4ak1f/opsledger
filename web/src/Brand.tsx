/** The three copies of a carbonless form: order, delivery, invoice. */
export function Mark() {
  return (
    <span className="mark3" aria-hidden="true">
      <i className="po" /><i className="delivery" /><i className="invoice" />
    </span>
  );
}

const SLIPS = [
  { kind: "po", title: "Purchase order", number: "PO-1001", rows: [["Hex bolt M10", "100 × 2.50"], ["Hex nut M10", "100 × 0.80"]] },
  { kind: "delivery", title: "Delivery note", number: "DN-501", rows: [["Hex bolt M10", "80"], ["Hex nut M10", "100"]] },
  { kind: "invoice", title: "Invoice", number: "INV-9001", rows: [["Hex bolt M10", "100 × 2.50"], ["Hex nut M10", "100 × 0.95"]] },
];

export const slips = SLIPS.map((s) => (
  <div key={s.kind} className={`slip ${s.kind}`}>
    <p><strong>{s.title}</strong><span>{s.number}</span></p>
    <ul>{s.rows.map(([item, figure]) => <li key={item}><span>{item}</span><span>{figure}</span></li>)}</ul>
    <small>Northfield Fasteners Ltd</small>
  </div>
));
