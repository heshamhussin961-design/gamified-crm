# Company agent CRM reads

All eleven internal company specialists receive the same bounded CRM read
tools. Every call uses the server-bound requester and organization, reloads
the active role and account lock, and fails closed if identity or data cannot
be verified. Delegating work retains the workflow creator's permissions.

`search_company_crm` and `get_company_crm_record` cover leads (including notes,
status history and follow-up dates), listings and map coordinates, owners,
developers, external sales, property archive metadata and transactions.
The existing catalogue and market tools cover imported/manual projects,
project sections and saved DARI/DXB observations. No new write, export,
customer-message or document-download authority is granted.

Private-team leads remain hidden from non-owners. Contact masking follows the
existing server setting. Accountants can read transactions, not CRM leads or
the property catalogue; existing specialist restrictions remain. Archive reads
exclude employee/customer personal documents and return no raw download URLs.
The customer WhatsApp channel retains its separate public-project toolset.

CRM read receipts record scoped IDs, counts and links rather than copying
customer notes into telemetry. Provider conversation context containing CRM
reads is cleared after the chat turn so a future turn re-reads under current
permissions. Ordinary chat history and existing billing receipts are retained.

Validation: `tests/test_company_crm_tools.py` exercises the provider adapter and
customer-channel separation. `tests/test_company_crm_postgres.py` runs real SQL
in rollback-only isolated schemas when `COMPANY_CRM_TEST_DSN` is supplied.
