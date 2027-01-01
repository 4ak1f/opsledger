# User guide

## Install on Windows

```powershell
git clone https://github.com/4ak1f/opsledger.git
cd opsledger
pip install -e .
python -m opsledger
```

Open http://127.0.0.1:8000. For scans and photos, also install
[Tesseract](https://github.com/tesseract-ocr/tesseract). To update later: `git pull`, then start it again.

## A first run

1. Press **Load sample orders**.
2. Pick **PO-1001**. Three bars per item show ordered, received and billed; anything billed without backing
   is striped red.
3. Under **Findings**, press a source line to see where the figure came from.
4. Add a note if you like, then **Approve**, **Query** or **Reject**.
5. **Draft a note to the supplier** writes text you can copy. Nothing is sent.
6. **Export CSV** saves every finding and decision.

![Source line viewer](source.png)

## Your own documents

Each document needs a heading (purchase order, delivery note or invoice), a number, the order number it
belongs to and item lines. Drop files anywhere on the window. A refused file says why.

If a line was misread, open it from a finding and type what it should be, or press **Not an item**. The file
is not changed, and the correction can be undone.

## What the findings mean

| Finding | Meaning |
|---|---|
| Billed more than arrived | Invoice quantity is above the delivery note |
| Billed more than ordered | Invoice quantity is above the purchase order |
| Price differs from the order | Unit price is not the agreed one |
| Billed but not ordered | Item code is on no purchase order line |
| Extra charge | Shipping or freight on top of the items |
| Invoice uploaded twice | Same number twice on one order |
| Possible duplicate invoice | Different number, identical lines |
| Same invoice on another order | One supplier's number filed under two orders |
| Total does not add up | What was read differs from the stated total |
| Line amount does not add up | Quantity times price is not the line amount |
| Line could not be read | Check that line by hand |
| Document missing | No order, delivery note or invoice yet |
| Price has crept up | Over 5% above an earlier order from this supplier |
| Tax does not follow from its rate | The tax figure does not match its percentage |
| Tax number looks wrong | An Indian GST number fails its check digit |
| Different currency from the order | Nothing is converted |
| Check the units | One side may be counting packs |

## Suppliers tab

Money in question per supplier, price changes, and every rule learned from your corrections, each with
**Forget**.

![Suppliers](suppliers.png)

## Shortcuts

`/` search, `J` and `K` next and previous order, `N` and `P` next and previous finding, `A`, `Q` and `R`
approve, query or reject the open finding. Clicking an item in the match opens its finding. The button beside the logo switches light and dark.

## More than one person

```sh
python -m opsledger --add-user meera --role manager
python -m opsledger --add-user arun --role clerk
```

Signing in is then required. A clerk can approve up to 100 (change with `--approval-limit`) and cannot
remove documents.

## Automatic intake

```sh
python -m opsledger --inbox C:\invoices\in      # read whatever is dropped there
python -m opsledger --fetch-mail               # needs OPSLEDGER_MAIL_HOST, _USER, _PASSWORD
```

Mail intake has only been tested against a stand-in, not a live mailbox.

## Problems

| Problem | Try |
|---|---|
| `opsledger` is not recognised | Use `python -m opsledger` |
| The screen looks old after updating | Press Ctrl+F5 |
| "not a readable PDF or image" on a scan | Check that `tesseract --version` works |
| A Word or Excel file is refused | Save it as PDF or CSV. Read: PDF, PNG, JPEG, TIFF, WEBP, BMP, CSV, text |
| "could not be read, it took longer than" | The PDF is damaged or enormous; print it to a new PDF |
| Port already in use | `python -m opsledger --port 8001` |
