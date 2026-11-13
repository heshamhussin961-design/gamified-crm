ALTER TABLE company_chat_actions DROP CONSTRAINT IF EXISTS company_chat_actions_kind_check;
ALTER TABLE company_chat_actions ADD CONSTRAINT company_chat_actions_kind_check
 CHECK(kind IN ('employee_create','employee_contract_drafts'));
