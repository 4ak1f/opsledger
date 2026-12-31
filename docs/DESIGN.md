# Interface design

The rules behind the 0.16.0 interface, written so they can be reused in later projects.

## Rules

- No card grids or boxed panels. Group with space, type and hairlines.
- One element carries the screen and shows what the product does. Here it is the ribbon from order to delivery to invoice.
- Motion answers an action or shows what changed. Use `motion` (formerly Framer Motion).
- Colour means something. The background grade follows the share of orders with open findings.
- Everything works by keyboard. The custom pointer and motion switch off for reduced motion, and the pointer also on touch screens.

## Where to look

| Piece | File |
|---|---|
| Pointer that wraps controls and names the action | `web/src/Cursor.tsx` |
| Ribbon view | `web/src/Match.tsx` |
| Rolling figures | `web/src/Money.tsx` |
| Draggable first screen | `web/src/LightTable.tsx` |
| Colour tokens, grade and grain | `web/src/styles.css` |

## Type

Bricolage Grotesque for headings and figures, Instrument Sans for text, IBM Plex Mono for codes and source lines.
