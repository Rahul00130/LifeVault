# Field extraction and validation

Explicit labels drive extraction of invoice and product details, tax components, utility accounts, warranty and policy terms, and certificate metadata. Each returned field carries its original value, normalized value, provenance page, source line, heuristic confidence and validation code. Scanned fields include the Tesseract line bounding box when available, measured as left, top, right and bottom pixels of the processed page. Native PDF text provides page and text evidence. General table extraction and coordinate mapping to the original preview remain pending.

Money uses Decimal with INR, rupee symbol and properly grouped Indian or international amounts. GSTIN checks cover structure and checksum. Date parsing supports DD/MM/YYYY, DD-MM-YYYY, textual month and ISO forms. Dates that can mean different day/month order are flagged for review. Total and tax reconciliation uses a two-paise tolerance. Conflicting candidates, invalid quantities, reversed policy dates, and some missing fields produce explicit warnings. Missing values are omitted and expiry dates are never invented. Invoice row reconstruction, warranty-date calculation from approved fields, and expanded Hindi label rules are pending.


## Phase 06.5 Hindi and tables

Common Hindi document labels are recognized, including invoice numbers, issue and due dates, amounts, products, quantities, policy and consumer identifiers, and warranty dates. Devanagari digits normalize for dates, quantities and money while source evidence preserves the original script.

Simple aligned invoice tables require description, quantity, unit price and total headers. Explicit tax and discount columns are optional. Native positional layout and scan word positions provide row groupings. Decimal arithmetic flags discrepancies. Missing cells and multi-line or complex layouts may require manual review. Editable rows remain part of the encrypted OCR review record.
