-- A NULL task budget represents the explicit unlimited organization policy.
ALTER TABLE company_agent_workflows ALTER COLUMN budget_usd DROP NOT NULL;
