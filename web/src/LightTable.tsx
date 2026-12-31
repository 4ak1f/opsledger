import { motion } from "motion/react";
import { useRef, useState } from "react";

const SHEETS = [
  { kind: "po", title: "Purchase order", number: "PO-1001", rows: [["Hex bolt M10", "100 × 2.50", ""], ["Hex nut M10", "100 × 0.80", ""]] },
  { kind: "delivery", title: "Delivery note", number: "DN-501", rows: [["Hex bolt M10", "80", "bad"], ["Hex nut M10", "100", ""]] },
  { kind: "invoice", title: "Invoice", number: "INV-9001", rows: [["Hex bolt M10", "100 × 2.50", "bad"], ["Hex nut M10", "100 × 0.95", "bad"]] },
];

/** Three sheets you can move about. Point at a line and the same item lights up on all three. */
export function LightTable() {
  const table = useRef<HTMLDivElement>(null);
  const [item, setItem] = useState("");
  return (
    <div className="pile">
      <div className="light-table" ref={table}>
        {SHEETS.map((s, i) => (
          <motion.div key={s.kind} className={`slip ${s.kind}`} data-cursor={item ? undefined : "Drag"}
            drag dragConstraints={table} dragElastic={0.12}
            style={{ left: `${i * 18}%`, top: i * 56 }}
            initial={{ y: -40, rotate: 0, opacity: 0 }} animate={{ y: 0, rotate: (i - 1) * 4, opacity: 1 }}
            transition={{ delay: i * 0.12, type: "spring", stiffness: 220, damping: 20 }}
            whileHover={{ scale: 1.03 }} whileDrag={{ scale: 1.08, rotate: 0, zIndex: 3 }}>
            <p><strong>{s.title}</strong><span>{s.number}</span></p>
            <ul>
              {s.rows.map(([name, figure, state]) => (
                <li key={name} data-cursor="Compare" className={item === name ? `lit ${state}` : ""}
                  onPointerEnter={() => setItem(name)} onPointerLeave={() => setItem("")}>
                  <span>{name}</span><span>{figure}</span>
                </li>
              ))}
            </ul>
            <small>Northfield Fasteners Ltd</small>
          </motion.div>
        ))}
      </div>
      <small>Point at a line to compare it. Drag the sheets.</small>
    </div>
  );
}
