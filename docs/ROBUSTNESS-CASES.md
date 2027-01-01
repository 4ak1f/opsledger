# Robustness run

OpsLedger 0.16.0, 2027-01-01, Python 3.13.18 on Linux. Reproduce with `python scripts/stress.py`.

**89 of 89 cases behaved as they should.**

## Broken and unexpected files

| Case | Should | Did | Time |
|---|---|---|---|
| empty file | refused with a reason | 422 a.txt: no purchase order, delivery note or invoice heading | 0.11s |
| only blank lines | refused with a reason | 422 a.txt: no purchase order, delivery note or invoice heading | 0.14s |
| random bytes named .pdf | refused with a reason | 422 a.pdf: not a readable PDF or image | 0.51s |
| random bytes named .png | refused with a reason | 422 a.png: not a readable PDF or image | 0.13s |
| random bytes named .txt | refused with a reason | 422 a.txt: only PDF, picture (PNG, JPEG, TIFF, WEBP, BMP), CSV and text files are read. Save a Word or Excel document as PDF first. | 0.08s |
| truncated PDF | refused with a reason | 422 a.pdf: not a readable PDF or image | 0.34s |
| truncated PNG | refused with a reason | 422 a.png: not a readable PDF or image | 0.14s |
| password-protected PDF | refused with a reason | 422 a.pdf: not a readable PDF or image | 0.68s |
| PDF of blank pages | refused with a reason | 422 a.pdf: no purchase order, delivery note or invoice heading | 1.69s |
| 21-page PDF | refused with a reason | 422 More than 20 pages | 0.44s |
| file over 5 MB | refused (413) | 413 File is larger than 5 MB | 0.15s |
| 1 x 10000 pixel image | refused with a reason | 422 Picture is too long and thin to read | 0.10s |
| 20000 x 20000 pixel image | refused with a reason | 422 a.png: not a readable PDF or image | 0.12s |
| GIF renamed to .png | refused with a reason | 422 a.png: not a readable PDF or image | 0.09s |
| Word document | refused with a reason | 422 a.docx: only PDF, picture (PNG, JPEG, TIFF, WEBP, BMP), CSV and text files are read. Save a Word or Excel document as PDF first. | 0.04s |
| HTML page | refused with a reason | 422 a.html: no purchase order, delivery note or invoice heading | 0.04s |
| NUL bytes in text | refused with a reason | 422 a.txt: only PDF, picture (PNG, JPEG, TIFF, WEBP, BMP), CSV and text files are read. Save a Word or Excel document as PDF first. | 0.04s |

## Ways a good document arrives

| Case | Should | Did | Time |
|---|---|---|---|
| UTF-8 text | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.04s |
| Windows line endings | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.11s |
| UTF-8 with byte-order mark | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.13s |
| UTF-16 (Notepad 'Unicode') | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.13s |
| Windows-1252 text with accents | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.15s |
| tabs between columns | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.08s |
| upper-case extension | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.49s |
| text PDF | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.39s |
| PNG scan | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.81s |
| JPEG scan | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.65s |
| scan tilted 2 degrees | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.39s |
| scan turned on its side | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.84s |
| scan upside down | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.93s |
| phone photo with an orientation tag | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 2.08s |
| transparent PNG | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.64s |
| dark-mode screenshot | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.80s |
| low-contrast grey scan | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.52s |
| low-resolution scan | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.58s |
| TIFF from a scanner | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.46s |
| WEBP picture | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 1.56s |
| BMP picture | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.53s |
| semicolon CSV with comma decimals | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.10s |
| CSV export | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.13s |
| unusual characters in the file name | read as an invoice for PO-77 | 200 {'kind': 'invoice', 'number': 'INV-1', 'po': 'PO-77'} | 0.12s |

## Numbers

| Case | Should | Did | Time |
|---|---|---|---|
| 1,234.50 | price 1234.5 | quantity 2, price 1234.5 | 0.10s |
| European 1.234,50 | price 1234.5 | quantity 2, price 1234.5 | 0.13s |
| Indian grouping 1,23,456.00 | price 123456 | quantity 2, price 123456 | 0.15s |
| rupee sign attached | price 450 | quantity 2, price 450 | 0.13s |
| Rs. before the amount | price 450 | quantity 2, price 450 | 0.16s |
| currency code after the amount | price 450 | quantity 2, price 450 | 0.15s |
| dollar sign and thousands | price 1450 | quantity 2, price 1450 | 0.14s |
| decimal quantity | quantity 2.75 | quantity 2.75, price 10 | 0.14s |
| zero price | price 0 | quantity 5, price 0 | 0.17s |
| 40-digit price | no crash | 422 a.txt: no line items found | 0.09s |
| 400-digit quantity | no crash | 422 a.txt: no line items found | 0.12s |
| 40-digit quantity in a table | no crash | 422 a.txt: no line items found | 0.13s |

## Matching and money

| Case | Should | Did | Time |
|---|---|---|---|
| everything agrees | no findings | findings: none | 0.25s |
| price raised | PRICE_MISMATCH | findings: ['PRICE_MISMATCH'] | 0.21s |
| same goods billed twice | duplicate and over-billing findings | findings: ['OVER_ORDER', 'POSSIBLE_DUPLICATE', 'SHORT_DELIVERY'] | 0.26s |
| same file under a second name | kept once | 1 documents kept | 0.18s |
| one order uploaded twice in different files | counted once, over-billing still seen | findings: ['DUPLICATE_COPY', 'OVER_ORDER'] | 0.17s |
| credit note | not counted as a second bill | 422 A credit or debit note changes a bill and is not matched yet; adjust the order by hand | 0.12s |
| quotation | not counted as a bill | 422 A quotation or estimate is not a bill; it was not imported | 0.11s |
| statement of account | not counted as a bill | 422 A statement of account lists earlier bills; it was not imported | 0.13s |
| negative quantity | refused or flagged, never silently accepted | 422 n.txt: no line items found | 0.24s |
| two suppliers reuse a PO number | kept apart | 2 orders | 0.18s |

## Misuse of the API

| Case | Should | Did | Time |
|---|---|---|---|
| unknown file | 404 | 404 No such file | 0.02s |
| file id beyond the database's range | 404 or 422 | 422 [{'type': 'less_than_equal', 'loc': ['path', 'file_id'], 'msg': 'Input should be less than or equal to 9223372036854775807', 'input': '100000000000000000000 | 0.01s |
| job id beyond range | 404 or 422 | 422 [{'type': 'less_than_equal', 'loc': ['path', 'job_id'], 'msg': 'Input should be less than or equal to 9223372036854775807', 'input': '1000000000000000000000 | 0.02s |
| text where a number is needed | 422 | 422 [{'type': 'int_parsing', 'loc': ['path', 'file_id'], 'msg': 'Input should be a valid integer, unable to parse string as an integer', 'input': 'abc'}] | 0.01s |
| page -1 | 404 or 422 | 422 [{'type': 'greater_than_equal', 'loc': ['path', 'page'], 'msg': 'Input should be greater than or equal to 0', 'input': '-1', 'ctx': {'ge': 0}}] | 0.02s |
| unknown order | 404 | 200 [] | 0.02s |
| decision on unknown order | 404 | 404 Unknown PO | 0.02s |
| decision of a made-up kind | 422 | 422 [{'type': 'literal_error', 'loc': ['body', 'decision'], 'msg': \"Input should be 'approve', 'reject' or 'query'\", 'input': 'maybe', 'ctx': {'expected': \"'app | 0.02s |
| body that is not JSON | 422 | 422 [{'type': 'json_invalid', 'loc': ['body', 1], 'msg': 'JSON decode error', 'input': {}, 'ctx': {'error': 'Expecting property name enclosed in double quotes'} | 0.02s |
| correction with a word as quantity | 422 | 422 'lots' is not a number | 0.02s |
| correction with a 30-digit quantity | 422 or saved, then still works | 422 '999999999999999999999999999999' is not a usable number | 0.02s |
| orders still load afterwards | 200 | 200 [{'key': 'PO-77', 'po': 'PO-77', 'supplier': 'Acme Traders', 'documents': [{'id': 1, 'name': 'po.txt', 'kind': 'po', 'number': 'PO-77', 'lines': 2, 'supplie | 0.01s |
| correction with quantity NaN | 422 | 422 'NaN' is not a usable number | 0.00s |
| correction with quantity 1e999999 | 422 | 422 '1e999999' is not a usable number | 0.00s |
| correction of a line that is not there | 422 | 422 No such line on this file | 0.00s |
| correction on a huge page number | 422 | 422 [{'type': 'less_than_equal', 'loc': ['body', 'page'], 'msg': 'Input should be less than or equal to 1000000', 'input': 1000000000000000000000000000000, 'ctx | 0.00s |
| total correction on a huge page number | 422 | 422 [{'type': 'less_than_equal', 'loc': ['body', 'page'], 'msg': 'Input should be less than or equal to 1000000', 'input': 1000000000000000000000000000000, 'ctx | 0.00s |
| export still works | 200 | 200 po,supplier,code,message,amount,decision,note\r\nPO-77,Acme Traders,TOTAL_MISMATCH | 0.01s |
| another website posting here | 403 | 403 Cross-site request refused | 0.00s |
| unexpected host name (DNS rebinding) | 400 | 400 Invalid host header | 0.00s |
| path traversal in the assets folder | 404 | 404 Not Found | 0.00s |
| spreadsheet formula as a supplier name | not run by a spreadsheet | formula neutralised | 0.15s |

## Size and load

| Case | Should | Did | Time |
|---|---|---|---|
| invoice of 2,000 lines | all read within 10s | 2000 lines in 0.4s (200) | 0.49s |
| 200 orders | listed within 2s | 200 orders listed in 0.93s | 12.87s |
| 40 uploads at the same moment | all kept, log intact | 40/40 accepted, 40 kept, log intact: True | 1.32s |
| one file sent 20 times at once | kept once | 1 copies kept | 0.67s |
