/** The three copies of a carbonless form: order, delivery, invoice. */
export function Mark() {
  return (
    <span className="mark3" aria-hidden="true">
      <i className="po" /><i className="delivery" /><i className="invoice" />
    </span>
  );
}
