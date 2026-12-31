"""Ask a model on your own machine which rows are item lines, when the fixed rules cannot tell.

The model only points at rows. Quantities and money are read from those rows by the same rules as
always, and its choice is used only if the rows add up to the total the document states. It cannot
invent a value.
"""

import json
import re
import urllib.request
from collections.abc import Callable
from decimal import Decimal
from urllib.parse import urlsplit

from .lines import _from_amount, adds_up
from .reader import Row
from .records import Item

Ask = Callable[[str], str]
MAX_ROWS = 120


def prompt(rows: list[Row]) -> str:
    listed = "\n".join(f"{n}: {row.text[:120]}" for n, row in enumerate(rows, start=1))
    return (
        "Below are the numbered lines of an invoice. Which lines are the billed items? Leave out "
        "headings, subtotals, totals, taxes, breakdowns of an item and payment text. "
        "Answer with only the line numbers, separated by commas.\n\n" + listed
    )


def choose(rows: list[Row], ask: Ask, total: Decimal | None) -> list[Item]:
    """The model's rows as items, or nothing unless they reconcile with the stated total."""
    money = [r for r in rows if _from_amount(r)][:MAX_ROWS]
    if total is None or not money:
        return []
    picked = {int(n) for n in re.findall(r"\d+", ask(prompt(money)))}
    items = [item for n, row in enumerate(money, start=1) if n in picked and (item := _from_amount(row))]
    return items if adds_up(items, total) else []


def local_model(url: str, model: str) -> Ask:
    """A model served on this machine with an OpenAI-style address, such as Ollama's."""
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("The model must run on this machine; documents are not sent elsewhere")

    def ask(text: str) -> str:
        body = {"model": model, "temperature": 0, "max_tokens": 300,
                "messages": [{"role": "user", "content": text}]}
        request = urllib.request.Request(
            f"{url.rstrip('/')}/v1/chat/completions", json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=300) as response:
            return str(json.load(response)["choices"][0]["message"]["content"])

    return ask
