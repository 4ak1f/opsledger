import { animate, useReducedMotion } from "motion/react";
import { useEffect, useRef } from "react";

const format = (n: number) => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** A figure that rolls from its last value to its new one, and always lands on the exact amount. */
export function Money({ value }: { value: number }) {
  const node = useRef<HTMLSpanElement>(null);
  const last = useRef(0);
  const still = useReducedMotion();
  useEffect(() => {
    const element = node.current!;
    const controls = animate(last.current, value, {
      duration: still ? 0 : 0.8,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (n) => { element.textContent = format(n); last.current = n; },
      onComplete: () => { element.textContent = format(value); last.current = value; },
    });
    return () => controls.stop();
  }, [value, still]);
  return <span ref={node} className="figure">{format(last.current)}</span>;
}
