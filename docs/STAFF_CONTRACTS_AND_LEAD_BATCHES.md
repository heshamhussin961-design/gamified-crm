# Owner-authorized staff drafts and lead work queues

Saeb opts in using `STAFF_CONTRACTS_ENABLED=1` and `LEAD_BATCHES_ENABLED=1`, scoped to its `DEFAULT_ORG_ID`. Other installations keep legacy assignment behaviour. No AI/provider request is needed for either action.

Internal batches use their own `LEAD_BATCHES_PAUSED=1` pause. The existing global `agent_mode=observe` stays unchanged: enabling internal allocation must not enable unrelated outbound messaging or other legacy agent operations.

## Contracts

An owner can ask any internal company chat to create staff contracts, or use **Employee contracts**. The server opens a selector for existing active staff and freelance/part-time terms. Submitting creates one bilingual unsigned PDF per selected person, attached privately to their employee profile. The authenticated document download policy remains in force. No signatures, sends, account creation or password changes occur.

Settled terms: 50% of transaction commission actually collected before expenses; no fixed salary; no licence-number field. Legal company name/signatory, dates, duration, termination and settlement terms remain explicitly pending rather than invented. This template is not a work permit and does not waive mandatory rights. Prior drafts remain untouched. Exact action receipts survive repeated HTTP requests and current owner permissions are rechecked before creation.

The Noto Sans Arabic font is bundled under the included SIL Open Font License. fpdf2 with HarfBuzz shapes mixed Arabic/English text; no external document-generation service receives employee names.

## Fifty-lead batches

A batch contains at most fifty active unworked leads. New advertising/campaign records are selected first, newest first, followed by older unworked records. Existing ownership is preserved; another rep's leads cannot be claimed. Previously processed, terminal and rejected leads are not automatically recycled.

Completion requires a recorded contact outcome for all fifty. Status history after joining the batch, or a recorded call result with a supported outcome, is evidence. Opening a record, sending a WhatsApp message, pre-batch history and `new` are not evidence. At 49/50 no next batch opens. At 50/50 the queue completes and exactly one next batch is created under an organization transaction lock. A partial queue waits for additional inventory. Reassigned/deactivated entries stay in the audit and are replaced rather than counted as contacted.

The lead record, its status, ownership, messages and follow-up dates remain intact. Completed batches leave **Current batch**; nonterminal clients remain under **Previous batch follow-ups**, plus the existing full history/status views. Sales reps default to the current batch. Owners see progress in Leads and Distribution. `deploy/lead-batches.timer` polls every thirty seconds independently of the AI worker; delayed/stopped processing is visible after two minutes. Ingestion and legacy distribution routes share the same allocator when enabled. Manual owner transfers remain explicit operations.

## Verification and release

Unit and real PostgreSQL tests cover PDF terms and pages, tenant/role scope, repeat creation, 49/50 vs 50/50, six concurrent rollover attempts, advertising priority, old-history/message rejection, partial inventory and reassignment. Synthetic identities only in tests. Production smoke checks must not send documents/customer messages or fabricate live lead outcomes.

Apply the two dated migrations additively using the standard checksum ledger. Keep a scoped pre-release lead/employee/document/action backup and previous app image/UI index. Enable the two flags only on the intended Saeb installation after code and schema are healthy. Disabling the batch flag restores legacy behaviour; batch history is retained. Rollback must preserve data created after activation.
