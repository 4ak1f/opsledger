import { AnimatePresence, motion, useMotionValue, useSpring } from "motion/react";
import { useEffect, useState } from "react";

interface Box { x: number; y: number; w: number; h: number; r: number }

const TARGETS = "button, a, label, [data-cursor]";
/** Where the system cursor is the better tool: typing, and the dialog that sits above this layer. */
const NATIVE = "input:not([type=checkbox]), textarea, dialog";

/** A dot that is the pointer, and a ring that wraps whatever a click would act on. */
export function Cursor() {
  const [enabled] = useState(() => matchMedia("(pointer: fine) and (prefers-reduced-motion: no-preference)").matches);
  const [state, setState] = useState<{ box: Box | null; word: string; hidden: boolean; down: boolean }>({
    box: null, word: "", hidden: true, down: false,
  });
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const spring = { stiffness: 520, damping: 40, mass: 0.6 };
  const rx = useSpring(x, spring);
  const ry = useSpring(y, spring);

  useEffect(() => {
    if (!enabled) return;
    let at: Element | null = null;
    const read = () => {
      if (at && !at.isConnected) at = null;
      const native = at?.closest(NATIVE);
      const target = native ? null : (at?.closest<HTMLElement>(TARGETS) ?? null);
      const rect = target?.getBoundingClientRect();
      // Wrap controls; a whole row is too big to wrap and gets the ordinary ring.
      const box = target && rect && rect.width <= 340 && rect.height <= 80
        ? { x: rect.x - 4, y: rect.y - 4, w: rect.width + 8, h: rect.height + 8, r: parseFloat(getComputedStyle(target).borderRadius) + 4 || 8 }
        : null;
      const word = at?.closest<HTMLElement>("[data-cursor]")?.dataset.cursor ?? "";
      setState((s) => ({ ...s, box, word: native ? "" : word, hidden: Boolean(native) }));
    };
    const move = (e: PointerEvent) => {
      x.set(e.clientX);
      y.set(e.clientY);
      if (e.target !== at) {
        at = e.target as Element;
        read();
      }
    };
    // The page can move under a still pointer: after a key, a click or a scroll, look again.
    let timer = 0;
    const settle = () => {
      clearTimeout(timer);
      clearInterval(gone);
      timer = window.setTimeout(() => { if (at) { at = document.elementFromPoint(x.get(), y.get()); read(); } }, 320);
    };
    const press = (down: boolean) => () => setState((s) => ({ ...s, down }));
    const down = press(true);
    const up = () => { press(false)(); settle(); };
    const leave = () => { at = null; setState((s) => ({ ...s, hidden: true })); };
    // Whatever was under the pointer can be removed while it rests there.
    const gone = window.setInterval(() => { if (at && !at.isConnected) settle(); }, 400);
    document.documentElement.classList.add("has-cursor");
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerdown", down);
    window.addEventListener("pointerup", up);
    window.addEventListener("keyup", settle);
    window.addEventListener("scroll", settle, true);
    document.documentElement.addEventListener("pointerleave", leave);
    return () => {
      document.documentElement.classList.remove("has-cursor");
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerdown", down);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("keyup", settle);
      window.removeEventListener("scroll", settle, true);
      clearTimeout(timer);
      document.documentElement.removeEventListener("pointerleave", leave);
    };
  }, [enabled, x, y]);

  if (!enabled) return null;
  const { box, word, hidden, down } = state;
  return (
    <div className="cursor" aria-hidden="true" style={{ opacity: hidden ? 0 : 1 }}>
      <motion.i className="dot" style={{ x, y }} animate={{ scale: down ? 2 : box ? 0.6 : 1 }} />
      {box ? (
        <motion.i key="wrap" className="ring wrap" layoutId="ring"
          initial={false} animate={{ x: box.x, y: box.y, width: box.w, height: box.h, borderRadius: box.r, scale: down ? 0.96 : 1 }}
          transition={{ type: "spring", ...spring }} />
      ) : (
        <motion.i className="ring" style={{ x: rx, y: ry }} animate={{ scale: down ? 0.6 : 1 }} />
      )}
      <motion.span style={{ x: rx, y: ry }}>
        <AnimatePresence>
          {word && (
            <motion.b key={word} initial={{ opacity: 0, scale: 0.7 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.7 }}>
              {word}
            </motion.b>
          )}
        </AnimatePresence>
      </motion.span>
    </div>
  );
}
