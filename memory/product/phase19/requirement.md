# Phase 19: CRM Data Entry CSV import with template
Version: phase-19

Goal: a client can add many CRM contacts at once by downloading a Fieldwork CSV template, filling it in (Excel, Google Sheets or Numbers), and uploading it, in addition to the existing paste-and-extract and manual entry.

## Functional requirements
- REQ-900 [always] The CRM Data Entry page shall show an "Import from CSV" option next to the existing ways to add records, and in the CRM connection area.
- REQ-901 [always] "Download template" shall give a CSV whose headers exactly match the CRM record fields the tool stores (e.g. first name, last name, email, phone, company, job title, notes, plus any other existing record fields), with one clearly marked example row (interpreted).
- REQ-902 [always] Short instructions shall explain: fill one contact per row, keep the header row, delete the example row, save as CSV (Excel: File, Save As, CSV UTF-8; Google Sheets: File, Download, CSV).
- REQ-903 [event] When a CSV is uploaded, the system shall show a preview with a column-mapping dropdown per column (auto-matched for the template and common header names) before anything is saved.
- REQ-904 [always] Each row shall be validated: needs an email or a phone; email format checked; the template example row is skipped automatically. Invalid rows are listed with the reason and are not imported.
- REQ-905 [always] Rows matching an existing record for that client by email (or phone if no email) shall be shown as "Already exists" and skipped by default, with an option "Update existing records with new details" (only fills empty fields, never blanks out existing values) (interpreted).
- REQ-906 [event] When the client confirms, the system shall import the valid rows as CRM records with source "CSV import" and show a summary: imported, updated, skipped, invalid.
- REQ-907 [optional] Where HubSpot or Pipedrive is connected, the confirm step shall offer "Also send these to my CRM"; pushes run in the background, respect the provider's rate limits, and each record shows "Sent to CRM" or "Not sent to CRM" with the reason.
- REQ-908 [state] While on trial, imports shall count toward the 10-record trial cap; rows past the cap are listed as "Over trial limit" and not imported.
- REQ-909 [unwanted] If the file is not a CSV, is over 2 MB, or has more than 1,000 rows, then the system shall reject it with a clear message saying which limit was hit (interpreted).
- REQ-910 [always] The import shall handle UTF-8 with or without BOM, comma or semicolon separators, quoted fields, and blank trailing rows.
- REQ-911 [always] The FAQ CRM Data Entry answer and "Can I import from a spreadsheet?" answer shall mention the template import.
- REQ-912 [always] American English, no em/en dashes, works at 390px, client isolation, Prod data impact none (new records only; existing records only ever get empty fields filled when the client chooses that option).

# Journeys
- JRN-270: Client opens CRM Data Entry and clicks Download template. expected: CSV with the record headers and one example row.
- JRN-271: Upload the filled template with 3 valid contacts and the example row left in. expected: preview auto-maps all columns; example row skipped; confirm imports 3 records with source "CSV import".
- JRN-272: Upload a CSV from another tool with different header names. expected: mapping dropdowns let the client match columns; import works.
- JRN-273: File with a row missing both email and phone and a row with a bad email. expected: both listed as invalid with reasons; others imported.
- JRN-274: Row with an email that already exists. expected: shown "Already exists" and skipped; with "Update existing records" on, only empty fields are filled.
- JRN-275: CRM connected, "Also send these to my CRM" on (mock CRM ok). expected: each record shows Sent to CRM or Not sent to CRM with reason.
- JRN-276: Trial client imports 15 rows with 8 records already used. expected: 2 imported, 13 "Over trial limit".
- JRN-277: Upload a .xlsx, a 3 MB file, or 1,200 rows. expected: clear rejection message for each.
- JRN-278: Client B cannot see Client A's imported records. expected: 403/404.
- JRN-279: CRM page at 390px. expected: template, preview and summary usable, no sideways scroll.
