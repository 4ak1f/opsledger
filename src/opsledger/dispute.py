"""A draft note to the supplier, made only from findings a person rejected or queried."""

from typing import Any


def draft(order: dict[str, Any]) -> str:
    points = [
        issue for issue in order["issues"]
        if issue["review"] and issue["review"]["decision"] in ("reject", "query")
    ]
    if not points:
        return ""
    invoices = ", ".join(d["number"] for d in order["documents"] if d["kind"] == "invoice")
    lines = [
        f"Subject: Query on invoice {invoices} (order {order['po']})",
        "",
        f"Dear {order['supplier'] or 'supplier'},",
        "",
        "We checked your invoice against our order and what was delivered. Please look at these points:",
        "",
    ]
    for number, issue in enumerate(points, start=1):
        money = f" (amount concerned: {issue['amount']})" if float(issue["amount"]) else ""
        lines.append(f"{number}. {issue['message']}{money}")
        lines += [f"     {text}" for text in issue["evidence"]]
        if note := issue["review"]["note"]:
            lines.append(f"   Our note: {note}")
    lines += ["", "Please send a corrected invoice or credit note, or tell us what we have missed.", ""]
    return "\n".join(lines)
